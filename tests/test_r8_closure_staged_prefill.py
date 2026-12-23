"""R8C-NEW-20: GPU cancellation stays bounded during the evaluation of a long uncached prompt.

Ollama's llama-server engine only honours a client disconnect once the whole prompt has
been evaluated: on the GTX 1070 a cancel 50 ms into an uncached 1 500-token prompt left the
GPU busy 1.46 s. The app now evaluates the uncached part of a long prompt in growing
prefixes (1-token calls); a cancel waits for at most one step. A fake Ollama records the
calls so the mechanism is checked without a GPU.
"""
from __future__ import annotations

import contextvars
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import model, resource_manager as rm_mod
from app.resource_manager import GpuDevice, HardwareSnapshot, Priority, ResourceManager

INSTALLED = ["llama3.2:3b"]
LONG = " ".join(f"politique{index} de conformité des appareils mobiles" for index in range(120))  # ~6 000 chars


def _snap():
    gpu = GpuDevice(0, "NVIDIA GeForce GTX 1070", 8192, 1600, 6592, 5.0, 50.0, 35.0, "6.1")
    return HardwareSnapshot(timestamp=time.monotonic(), os_name="Windows", cpu_physical_cores=6,
                            cpu_logical_cores=12, cpu_util_pct=15.0, ram_total_mb=32680.0, ram_used_mb=13680.0,
                            ram_avail_mb=19000.0, ram_load_pct=42, gpus=(gpu,), resident_models=())


class _FakeOllama(BaseHTTPRequestHandler):
    calls: list = []
    step_delay = 0.0

    def do_POST(self):  # noqa: N802
        payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        type(self).calls.append(payload)
        chat = self.path.endswith("/chat")
        staged = payload.get("options", {}).get("num_predict") == 1
        if staged and type(self).step_delay:
            time.sleep(type(self).step_delay)        # "prompt evaluation" of one step
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        piece = "x" if staged else "Réponse complète."
        packet = {"message": {"role": "assistant", "content": piece}} if chat else {"response": piece}
        try:
            self.wfile.write((json.dumps({**packet, "done": False}) + "\n").encode())
            self.wfile.write((json.dumps({**({"message": {"content": ""}} if chat else {"response": ""}),
                                          "done": True, "eval_count": 1}) + "\n").encode())
        except OSError:
            pass

    def log_message(self, *args):
        pass


@pytest.fixture
def ollama(monkeypatch):
    _FakeOllama.calls = []
    _FakeOllama.step_delay = 0.0
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    rm_mod.reset_resource_manager_for_tests(ResourceManager(hardware_provider=_snap))
    monkeypatch.setenv("PROFESSEUR_RESOURCE_MANAGER", "1")
    monkeypatch.setenv("PROFESSEUR_STAGED_PREFILL", "1")
    monkeypatch.setattr(model, "_resolve_ollama", lambda: (base + "/api/generate", "llama3.2:3b", None))
    monkeypatch.setattr(model, "endpoint", lambda path: f"{base}/api/{path}")
    monkeypatch.setattr(model, "tags", lambda force=False: INSTALLED)
    monkeypatch.setattr(model, "_PREFILL_KEYS", [])
    try:
        yield _FakeOllama
    finally:
        server.shutdown()
        server.server_close()
        rm_mod.reset_resource_manager_for_tests(None)


def _isolated(function, *args):
    """Run in a copied context: the model layer records the provider in context variables."""
    return contextvars.copy_context().run(function, *args)


def _generate(prompt):
    return _isolated(model.generate, prompt)


def _staged(calls):
    return [call for call in calls if call.get("options", {}).get("num_predict") == 1]


def test_long_uncached_prompt_is_evaluated_in_bounded_growing_steps(ollama):
    answer = _generate(LONG)
    assert answer == "Réponse complète."
    steps = _staged(ollama.calls)
    assert len(steps) >= 6
    lengths = [len(call["prompt"]) for call in steps]
    assert lengths == sorted(lengths) and all(LONG.startswith(call["prompt"]) for call in steps)
    increments = [b - a for a, b in zip([0] + lengths, lengths)]
    assert max(increments) <= model.STAGED_PREFILL_CHARS + 1
    final = ollama.calls[-1]
    assert final["prompt"] == LONG and final["options"]["num_predict"] != 1
    # Same runner options on every call, apart from num_predict: no Ollama reload (R8C-NEW-19).
    strip = lambda options: {k: v for k, v in options.items() if k != "num_predict"}  # noqa: E731
    assert all(strip(call["options"]) == strip(final["options"]) for call in steps)


def test_cached_prompt_is_sent_in_one_call(ollama):
    _generate(LONG)
    before = len(ollama.calls)
    _generate(LONG)
    assert len(ollama.calls) == before + 1          # warm prompt: no staging overhead
    _generate(LONG + " Question finale courte ?")
    assert len(ollama.calls) == before + 2          # only a short uncached tail


def test_short_prompt_is_not_staged(ollama):
    _generate("Explique la GAM en une phrase.")
    assert len(ollama.calls) == 1


def test_chat_path_stages_the_last_message(ollama):
    messages = [{"role": "system", "content": "Tu es un professeur."}, {"role": "user", "content": LONG}]
    text = _isolated(lambda: "".join(model.stream_chat(messages, LONG)))
    assert text == "Réponse complète."
    steps = _staged(ollama.calls)
    assert len(steps) >= 6
    assert all(call["messages"][0]["content"] == "Tu es un professeur." for call in steps)
    assert all(LONG.startswith(call["messages"][-1]["content"]) for call in steps)
    assert ollama.calls[-1]["messages"][-1]["content"] == LONG


def test_cancel_during_staged_evaluation_stops_within_one_step(ollama):
    ollama.step_delay = 0.25
    outcome = {}

    def learner():
        rid = model.request_id.set("staged-cancel")
        try:
            model.generate(LONG)
            outcome["result"] = "completed"
        except model.GenerationCancelled:
            outcome["result"] = "cancelled"
        finally:
            model.request_id.reset(rid)

    worker = threading.Thread(target=learner)
    worker.start()
    time.sleep(0.4)                                  # inside the second step
    cancelled = time.monotonic()
    model.cancel_request("staged-cancel")
    worker.join(5)
    elapsed = time.monotonic() - cancelled
    model.reset_request_cancel("staged-cancel")
    assert outcome["result"] == "cancelled"
    assert elapsed < 0.4
    assert len(ollama.calls) <= 3                    # no further step, never the full prompt
    assert all(call["options"]["num_predict"] == 1 for call in ollama.calls)


def test_kill_switch_restores_single_call(ollama, monkeypatch):
    monkeypatch.setenv("PROFESSEUR_STAGED_PREFILL", "0")
    _generate(LONG)
    assert len(ollama.calls) == 1


def test_preemption_during_staged_evaluation_aborts_the_background_task(ollama):
    ollama.step_delay = 0.25
    result = {}

    def background():
        token = model.resource_priority.set(Priority.P2_BACKGROUND)
        try:
            result["answer"] = model.generate(LONG)
        except Exception as error:  # noqa: BLE001
            result["error"] = repr(error)
        finally:
            model.resource_priority.reset(token)

    worker = threading.Thread(target=background)
    worker.start()
    time.sleep(0.4)
    manager = rm_mod.get_resource_manager()
    started = time.monotonic()
    request = rm_mod.ResourceRequest("learner", "pedagogy", Priority.P0_INTERACTIVE, rm_mod.WorkloadType.LLM_CHAT,
                                     requested_model="llama3.2:3b", timeout_s=10.0)
    with manager.acquire(request, installed_models=INSTALLED):
        waited = time.monotonic() - started
    worker.join(20)
    assert waited < 0.5, f"P0 waited {waited:.2f}s behind a staged background prompt"
    assert result.get("answer") == "Réponse complète."      # redone after the P0 turn


def test_abort_racing_connect_never_reopens_an_untracked_socket(ollama, monkeypatch):
    """R8C-NEW-22: an abort that closed the connection between connect() and request()
    let http.client silently reconnect on a new socket the cancel did not know about; the
    request then ran on until the model answered (seen once in 20 real cancels)."""
    ollama.step_delay = 2.0
    original = model._ActiveInference.attach_socket

    def cancel_lands_right_after_connect(self, sock):
        self.abort()                       # the cancel closes the just-connected socket
        original(self, None)

    monkeypatch.setattr(model._ActiveInference, "attach_socket", cancel_lands_right_after_connect)
    payload = {"model": "llama3.2:3b", "prompt": "x", "options": {"num_predict": 1}}
    started = time.monotonic()
    with pytest.raises(model.GenerationCancelled):
        list(model._abortable_http_stream(model._resolve_ollama()[0], payload))
    assert time.monotonic() - started < 0.5
    assert ollama.calls == []              # nothing was sent on a second, untracked socket


def test_only_the_last_prompt_counts_as_cached(monkeypatch):
    """R8C-NEW-24: an older remembered prompt may have left the server cache. Trusting it
    sent a first step of ~1 350 uncached characters (GPU busy 502 ms after a cancel)."""
    monkeypatch.setattr(model, "_PREFILL_KEYS", [])
    first, latest = "gen|m|\x1eSupport A " + "x" * 3000, "gen|m|\x1eSupport B " + "y" * 3000
    model._remember_prefill(first)
    model._remember_prefill(latest)
    assert model._cached_prefix_chars(first + " question") == len("gen|m|\x1eSupport ")
    assert model._cached_prefix_chars(latest + " question") == len(latest)
