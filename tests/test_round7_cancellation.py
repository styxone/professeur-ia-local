"""Round 7 regressions: real abortable local streaming cancellation and propagation."""
import json
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from app import core, documentary_integration as bridge, model
from app.documentary import evidence_record


class _BaseHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    payloads: list = []
    first_chunk: threading.Event = threading.Event()
    stop: threading.Event = threading.Event()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            payload = {}
        type(self).payloads.append(payload)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        try:
            self.wfile.write((json.dumps({"response": "Bonjour ", "done": False}) + "\n").encode())
            self.wfile.flush()
            type(self).first_chunk.set()
            for index in range(400):
                if type(self).stop.is_set():
                    break
                time.sleep(0.03)
                self.wfile.write((json.dumps({"response": f"mot{index} ", "done": False}) + "\n").encode())
                self.wfile.flush()
            self.wfile.write((json.dumps({"response": "", "done": True, "done_reason": "stop",
                                          "eval_count": 10, "prompt_eval_count": 5,
                                          "eval_duration": 1_000_000, "load_duration": 0}) + "\n").encode())
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def log_message(self, *_args):
        pass


@contextmanager
def _fake_ollama():
    handler = type("Handler", (_BaseHandler,), {
        "payloads": [], "first_chunk": threading.Event(), "stop": threading.Event(),
    })
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield handler, f"http://127.0.0.1:{server.server_port}/api/generate"
    finally:
        handler.stop.set()
        server.shutdown()
        server.server_close()
        thread.join(3)


def test_local_generate_uses_stream_true_and_cancel_aborts_http_socket(monkeypatch):
    with _fake_ollama() as (handler, url):
        monkeypatch.setenv("OLLAMA_URL", url)
        monkeypatch.setenv("PROFESSEUR_RESOURCE_MANAGER", "0")
        monkeypatch.setattr(model, "tags", lambda: ["fake:latest"])
        chosen = model.model_choice.set("fake:latest")
        request_token = model.request_id.set("cancel-stream-1")
        model.reset_request_cancel("cancel-stream-1")
        outcome = {}

        def run():
            try:
                outcome["answer"] = model.generate("Écris un texte très long.")
            except Exception as exc:  # noqa: BLE001
                outcome["error"] = type(exc).__name__

        import contextvars
        ctx = contextvars.copy_context()
        worker = threading.Thread(target=ctx.run, args=(run,), daemon=True)
        worker.start()
        assert handler.first_chunk.wait(5), "stream did not start"
        start = time.perf_counter()
        aborted = model.cancel_request("cancel-stream-1")
        worker.join(3)
        elapsed = time.perf_counter() - start
        try:
            assert aborted >= 1
            assert not worker.is_alive()
            assert outcome.get("error") == "GenerationCancelled", outcome
            assert handler.payloads and handler.payloads[-1]["stream"] is True
            assert elapsed < 0.75, f"socket abort took {elapsed:.3f}s"
            assert model.active_inference_count("cancel-stream-1") == 0
        finally:
            model.request_id.reset(request_token)
            model.model_choice.reset(chosen)


def test_cancel_request_before_generation_prevents_network_call(monkeypatch):
    calls = []
    monkeypatch.setattr(model, "call", lambda *args, **kwargs: calls.append((args, kwargs)) or {"response": "x"})
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9/api/generate")
    monkeypatch.setenv("PROFESSEUR_RESOURCE_MANAGER", "0")
    token = model.request_id.set("cancel-before-token")
    model.cancel_request("cancel-before-token")
    try:
        with pytest.raises(model.GenerationCancelled):
            model.generate("Bonjour")
        assert calls == []
        assert model.active_inference_count("cancel-before-token") == 0
    finally:
        model.reset_request_cancel("cancel-before-token")
        model.request_id.reset(token)


def test_cancellation_propagates_from_verification_and_repair(monkeypatch):
    bridge.clear_documentary_caches()
    row = evidence_record("cancel-doc", "rev-cancel", 1,
                          "La GAM protège les données des applications sans inscription.")
    dossier = {"evidence": [row], "source_evidence": [row], "revision": "rev-cancel", "relations": []}
    q = SimpleNamespace(mode="lesson", language="fr", level="intermediate", chapter=None,
                        question="Explique la GAM.", request_id="cancel-verify")
    monkeypatch.setattr(core, "generate", lambda prompt: "La GAM protège les données des applications. [Page 1]")
    monkeypatch.setattr(core, "generate_json",
                        lambda prompt, schema: (_ for _ in ()).throw(model.GenerationCancelled("annulé")))
    with pytest.raises(model.GenerationCancelled):
        bridge.teach_with_budget(q, dossier, [])
    monkeypatch.setattr(core, "generate",
                        lambda prompt: (_ for _ in ()).throw(model.GenerationCancelled("annulé")))
    q.request_id = "cancel-teach"
    with pytest.raises(model.GenerationCancelled):
        bridge.teach_with_budget(q, dossier, [])
    bridge.clear_documentary_caches()


def test_tutor_cancel_endpoint_invokes_model_cancel(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    calls = []
    monkeypatch.setattr(model, "cancel_request", lambda rid: calls.append(rid) or 2)
    client = TestClient(main.app, base_url="http://127.0.0.1")
    response = client.post("/study/tutor/cancel", json={"request_id": "endpoint-cancel"})
    assert response.status_code == 200
    assert response.json()["cancelled"] is True
    assert response.json()["active_inference_aborted"] == 2
    assert calls == ["endpoint-cancel"]
