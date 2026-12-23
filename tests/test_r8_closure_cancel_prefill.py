"""R8C-NEW-16: a cancellation during prompt evaluation interrupts the model request.

Ollama sends its response headers only when the first token is ready. Before
this fix the abortable streams learned their socket only from the response, so a
cancel that arrived during prompt evaluation waited for the first token (the GPU
kept working: 670 ms in the R8 closure GPU probe). The fake server below accepts
the request and holds its headers for several seconds, like a long prefill.
"""
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import model

HOLD_S = 6.0


class _SlowPrefill(BaseHTTPRequestHandler):
    disconnected = None

    def do_POST(self):  # noqa: N802
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        deadline = time.monotonic() + HOLD_S
        self.connection.settimeout(0.05)
        while time.monotonic() < deadline:
            try:
                if self.connection.recv(1, socket.MSG_PEEK) == b"":
                    type(self).disconnected.set()  # client went away: generation would stop here
                    return
            except socket.timeout:
                continue
            except OSError:
                type(self).disconnected.set()
                return
        self.connection.settimeout(None)
        body = (json.dumps({"response": "trop tard", "done": True}) + "\n").encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def slow_server():
    _SlowPrefill.disconnected = threading.Event()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _SlowPrefill)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", _SlowPrefill.disconnected
    finally:
        server.shutdown()
        server.server_close()


def _run_cancelled(rid, work):
    outcome = {}

    def target():
        token = model.request_id.set(rid)
        started = time.perf_counter()
        try:
            work()
            outcome["result"] = "completed"
        except model.GenerationCancelled:
            outcome["result"] = "cancelled"
        except Exception as error:  # noqa: BLE001
            outcome["result"] = f"{type(error).__name__}: {error}"
        finally:
            outcome["elapsed"] = time.perf_counter() - started
            model.request_id.reset(token)

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    deadline = time.monotonic() + 3
    while model.active_inference_count(rid) == 0 and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.3)  # the request is now waiting for its first byte (prefill)
    cancelled_at = time.perf_counter()
    aborted = model.cancel_request(rid)
    worker.join(HOLD_S + 2)
    model.reset_request_cancel(rid)
    return aborted, outcome, time.perf_counter() - cancelled_at


def test_http_client_stream_is_interrupted_during_prefill(slow_server):
    url, disconnected = slow_server
    aborted, outcome, after = _run_cancelled(
        "prefill-http", lambda: list(model._abortable_http_stream(url + "/api/generate", {"stream": True})))
    assert aborted == 1
    assert outcome["result"] == "cancelled"
    assert after < 1.0, f"cancel took {after:.2f}s (server held headers {HOLD_S}s)"
    assert disconnected.wait(1.0), "the model server never saw the disconnect"


def test_urllib_stream_is_interrupted_during_prefill(slow_server, monkeypatch):
    url, disconnected = slow_server
    monkeypatch.setattr(model, "_resolve_ollama", lambda: (url + "/api/generate", "llama3.2:3b", None))
    aborted, outcome, after = _run_cancelled("prefill-urllib", lambda: list(model.stream_generate("Bonjour")))
    assert aborted == 1
    assert outcome["result"] == "cancelled"
    assert after < 1.0, f"cancel took {after:.2f}s"
    assert disconnected.wait(1.0)


def test_non_streamed_call_is_interrupted_during_prefill(slow_server):
    url, disconnected = slow_server
    aborted, outcome, after = _run_cancelled(
        "prefill-call", lambda: model.call(url + "/api/generate", {"stream": False, "prompt": "x"}))
    assert aborted == 1
    assert outcome["result"] == "cancelled"
    assert after < 1.0, f"cancel took {after:.2f}s"
    assert disconnected.wait(1.0)


def test_cancel_before_connect_aborts_as_soon_as_the_socket_exists(slow_server):
    url, disconnected = slow_server
    active = model._ActiveInference()
    active.abort()  # cancelled before any connection
    with socket.create_connection(("127.0.0.1", int(url.rsplit(":", 1)[1]))) as sock:
        active.attach_socket(sock)
        with pytest.raises(OSError):
            sock.sendall(b"x" * 10)
            sock.recv(1)
