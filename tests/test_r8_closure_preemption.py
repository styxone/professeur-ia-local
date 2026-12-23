"""R8C-NEW-18 / R8C-NEW-19: the learner's P0 turn never waits for background GPU work.

Before the fix a P0 question waited 15.7 s on the real GTX 1070 behind a P1/P2
generation holding the single GPU lane (the lane only ordered its queue), and every
P0 turn after P2 work paid a 2-4 s Ollama model reload because P2 used a different
num_thread. These tests reproduce both mechanisms without a GPU.
"""
from __future__ import annotations

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import model, resource_manager as rm_mod
from app.resource_manager import (GpuDevice, HardwareSnapshot, Priority, ResourceManager, ResourceRequest,
                                  WorkloadType)


def _snap():
    gpu = GpuDevice(0, "NVIDIA GeForce GTX 1070", 8192, 1600, 6592, 5.0, 50.0, 35.0, "6.1")
    return HardwareSnapshot(timestamp=time.monotonic(), os_name="Windows", cpu_physical_cores=6,
                            cpu_logical_cores=12, cpu_util_pct=15.0, ram_total_mb=32680.0, ram_used_mb=13680.0,
                            ram_avail_mb=19000.0, ram_load_pct=42, gpus=(gpu,), resident_models=())


INSTALLED = ["llama3.2:3b"]


def _request(task_id, priority, *, preemptible=False, timeout_s=10.0):
    return ResourceRequest(task_id, "pedagogy", priority, WorkloadType.LLM_CHAT, requested_model="llama3.2:3b",
                           timeout_s=timeout_s, preemptible=preemptible)


def test_p0_preempts_a_preemptible_background_task_and_gets_the_lane():
    mgr = ResourceManager(hardware_provider=_snap)
    seen = []
    rm_mod.register_preempt_hook(seen.append)
    try:
        background = mgr.acquire(_request("bg-p2", Priority.P2_BACKGROUND, preemptible=True),
                                 installed_models=INSTALLED)
        granted = {}

        def learner():
            started = time.monotonic()
            with mgr.acquire(_request("p0", Priority.P0_INTERACTIVE), installed_models=INSTALLED) as lease:
                granted["wait_s"] = time.monotonic() - started
                granted["task"] = lease.allocation.task_id

        worker = threading.Thread(target=learner)
        worker.start()
        assert background.allocation.cancel_event.wait(2.0), "the background task was not told to stop"
        assert background.allocation.cancel_event.preempted is True
        assert "bg-p2" in seen
        time.sleep(0.05)
        background.release()            # the inference layer aborts and releases at once
        worker.join(3.0)
        assert granted["task"] == "p0"
        assert granted["wait_s"] < 1.0
        assert mgr._gpu_lane.stats()["preemptions"] == 1
    finally:
        rm_mod._PREEMPT_HOOKS.remove(seen.append)


def test_non_preemptible_and_p0_tasks_are_never_interrupted():
    mgr = ResourceManager(hardware_provider=_snap)
    for priority, preemptible in ((Priority.P1_PREPARATION, False), (Priority.P0_INTERACTIVE, True)):
        holder = mgr.acquire(_request(f"hold-{priority.name}", priority, preemptible=preemptible),
                             installed_models=INSTALLED)
        waiter = threading.Thread(target=lambda: mgr.acquire(
            _request(f"p0-{priority.name}", Priority.P0_INTERACTIVE, timeout_s=0.3),
            installed_models=INSTALLED).release())
        waiter.start()
        time.sleep(0.15)
        assert not holder.allocation.cancel_event.is_set(), priority
        holder.release()
        waiter.join(2.0)
    assert mgr._gpu_lane.stats()["preemptions"] == 0


def test_gpu_resident_model_keeps_one_thread_count_at_every_priority():
    mgr = ResourceManager(hardware_provider=_snap)
    threads = {priority: mgr.plan_allocation(_request("t", priority), installed_models=INSTALLED)
               .ollama_options["num_thread"] for priority in Priority}
    # A different num_thread makes Ollama reload its runner (2-4 s) between P2 and P0 work.
    assert len(set(threads.values())) == 1, threads


class _SlowStream(BaseHTTPRequestHandler):
    """First request: a long token stream (background generation). Later ones: short."""
    calls = []
    disconnected = None

    def do_POST(self):  # noqa: N802
        payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        type(self).calls.append(payload.get("options", {}))
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        pieces = 200 if len(type(self).calls) == 1 else 3
        try:
            for index in range(pieces):
                self.wfile.write((json.dumps({"response": f"m{index} ", "done": False}) + "\n").encode())
                self.wfile.flush()
                time.sleep(0.03)
            self.wfile.write((json.dumps({"response": "", "done": True, "eval_count": pieces}) + "\n").encode())
        except OSError:
            type(self).disconnected.set()

    def log_message(self, *args):
        pass


@pytest.fixture
def stream_server(monkeypatch):
    _SlowStream.calls = []
    _SlowStream.disconnected = threading.Event()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _SlowStream)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/api/generate"
    rm_mod.reset_resource_manager_for_tests(ResourceManager(hardware_provider=_snap))
    monkeypatch.setenv("PROFESSEUR_RESOURCE_MANAGER", "1")
    monkeypatch.setattr(model, "_resolve_ollama", lambda: (url, "llama3.2:3b", None))
    monkeypatch.setattr(model, "tags", lambda force=False: INSTALLED)
    try:
        yield _SlowStream
    finally:
        server.shutdown()
        server.server_close()
        rm_mod.reset_resource_manager_for_tests(None)


def test_preempted_background_generation_is_aborted_and_redone(stream_server):
    result = {}

    def background():
        token = model.resource_priority.set(Priority.P2_BACKGROUND)
        try:
            result["answer"] = model.generate("Long texte de fond")
        except Exception as error:  # noqa: BLE001
            result["error"] = repr(error)
        finally:
            model.resource_priority.reset(token)

    worker = threading.Thread(target=background)
    worker.start()
    deadline = time.monotonic() + 3
    while not stream_server.calls and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.2)                                   # background is streaming on the "GPU"
    manager = rm_mod.get_resource_manager()
    started = time.monotonic()
    with manager.acquire(_request("learner", Priority.P0_INTERACTIVE), installed_models=INSTALLED):
        p0_wait = time.monotonic() - started
    worker.join(10)
    assert p0_wait < 1.0, f"P0 waited {p0_wait:.2f}s behind background work"
    assert stream_server.disconnected.wait(2.0), "the background model request was not closed"
    assert result.get("answer", "").startswith("m0"), result   # redone after the P0 turn
    assert len(stream_server.calls) == 2
    assert manager._gpu_lane.stats()["preemptions"] == 1


def test_user_cancel_of_a_preempted_task_is_not_retried(stream_server):
    result = {}

    def background():
        token = model.resource_priority.set(Priority.P1_PREPARATION)
        rid = model.request_id.set("bg-cancelled")
        try:
            model.generate("Préparation")
        except model.GenerationCancelled:
            result["outcome"] = "cancelled"
        except Exception as error:  # noqa: BLE001
            result["outcome"] = repr(error)
        finally:
            model.request_id.reset(rid)
            model.resource_priority.reset(token)

    worker = threading.Thread(target=background)
    worker.start()
    deadline = time.monotonic() + 3
    while not stream_server.calls and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.2)
    model.cancel_request("bg-cancelled")
    worker.join(5)
    model.reset_request_cancel("bg-cancelled")
    assert result["outcome"] == "cancelled"
    assert len(stream_server.calls) == 1


def test_gpu_resident_model_keeps_one_context_size(monkeypatch):
    """R8C-NEW-21: a long prompt asked num_ctx 8192 while other calls asked 4096, and Ollama
    reloaded its runner (2-4 s) on every switch. A GPU-resident model now uses one size."""
    monkeypatch.delenv("PROFESSEUR_OLLAMA_FIXED_4096", raising=False)
    monkeypatch.delenv("PROFESSEUR_RESIDENT_CTX", raising=False)
    mgr = ResourceManager(hardware_provider=_snap)
    sizes = set()
    for context in (2048, 4096, 8192):
        for priority in Priority:
            request = ResourceRequest("t", "pedagogy", priority, WorkloadType.LLM_CHAT,
                                      requested_model="llama3.2:3b", context_tokens=context)
            sizes.add(mgr.plan_allocation(request, installed_models=INSTALLED).ollama_options["num_ctx"])
    assert sizes == {8192}
    monkeypatch.setenv("PROFESSEUR_OLLAMA_FIXED_4096", "1")       # explicit 4096 policy is honoured
    request = ResourceRequest("t", "pedagogy", Priority.P0_INTERACTIVE, WorkloadType.LLM_CHAT,
                              requested_model="llama3.2:3b", context_tokens=4096)
    assert mgr.plan_allocation(request, installed_models=INSTALLED).ollama_options["num_ctx"] == 4096
