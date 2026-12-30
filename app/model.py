"""Ollama transport. Local requests bypass proxies and redirects."""
import http.client
import json
import math
import os
import random
import re
import select
import socket
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from contextvars import ContextVar
from urllib.parse import urlsplit

from fastapi import HTTPException

from . import credentials, diagnostics, resource_manager

resource_priority = ContextVar("resource_priority", default=None)
model_choice = ContextVar("model_choice", default="")
remote_consent = ContextVar("remote_consent", default=False)
remote_consent_state = ContextVar("remote_consent_state", default=None)
remote_provider = ContextVar("remote_provider", default="ollama")
fast_mode = ContextVar("fast_mode", default=False)
# Round 8 Loop 1: a live learner turn (question or lesson start) is an immediate P0
# interaction: every provider call on its critical path (generation AND documentary
# verification) must answer without hidden reasoning time. Background/preparing work
# keeps the configured thinking policy.
immediate_turn = ContextVar("immediate_turn", default=False)
max_tokens = ContextVar("max_tokens", default=0)
# Explicit hard output bound honoured by cloud providers too (R8C-NEW-14). max_tokens is a
# local (Ollama num_predict) budget; cloud payloads keep their own ceilings unless a caller
# sets this bound for a deliberately short answer, such as the opening of a lesson.
output_cap = ContextVar("output_cap", default=0)
# Round 10 forensic (A8): a repair with the same seed and a near-identical prompt returned
# the exact rejected reply. Repairs set a different seed for their own generation.
generation_seed = ContextVar("generation_seed", default=0)
documentary_context = ContextVar("documentary_context", default=None)
generation_limited = ContextVar("generation_limited", default=False)
request_cancelled = ContextVar("request_cancelled", default=None)
request_id = ContextVar("request_id", default="")
resolved_provider = ContextVar("resolved_provider", default="")
resolved_model = ContextVar("resolved_model", default="")
fallback_used = ContextVar("fallback_used", default=False)
fallback_reason = ContextVar("fallback_reason", default="")
provider_trace = ContextVar("provider_trace", default=None)


def _note_provider(provider: str, model_name: str, *, fallback: bool = False) -> None:
    resolved_provider.set(provider)
    resolved_model.set(model_name)
    trace = provider_trace.get()
    if trace is not None:
        trace.append({"provider": provider, "model": model_name, "fallback": bool(fallback)})


def _cloud_model_name(provider: str) -> str:
    try:
        from . import course_preparation
        if course_preparation.agent_model.get():
            return course_preparation.agent_model.get()
    except Exception:
        pass
    if provider in CHAT_PROVIDERS:
        _url, _key, setting, default = CHAT_PROVIDERS[provider]
        return os.getenv(setting) or default
    return provider


class RemoteSlotBusy(HTTPException):
    """Internal admission refusal: no remote slot free (CL-R8-08).

    Deliberately NOT an HTTP 429: it is never retried, never slept on, and always
    allows the free local fallback, because nothing was sent to a provider.
    """

    def __init__(self, detail: str = "Aucun créneau distant libre : réponse locale."):
        super().__init__(503, detail)
        self.no_retry = True
        self.remote_slot_busy = True


# P0 (the learner is waiting) may wait this long for a remote slot before answering
# locally; P1/P2 preparation queues behind P0 for up to the background window.
REMOTE_P0_ADMISSION_S = 0.15
REMOTE_BACKGROUND_ADMISSION_S = 60.0


class _RemoteSlot:
    def __init__(self, lane, task_id):
        self.lane, self.task_id, self._released = lane, task_id, False

    def release(self):
        if not self._released and self.lane is not None:
            self._released = True
            self.lane.release(self.task_id)


def _acquire_remote_slot():
    """Admit one paid remote call through ResourceManager's remote lane (CL-R8-11)."""
    if not _rm_enabled():
        return _RemoteSlot(None, "")
    from uuid import uuid4
    _role, prio = _active_agent_role_and_priority()
    lane = resource_manager.get_resource_manager().remote_lane
    task_id = "remote-" + uuid4().hex
    window = REMOTE_P0_ADMISSION_S if prio == resource_manager.Priority.P0_INTERACTIVE else REMOTE_BACKGROUND_ADMISSION_S
    try:
        lane.acquire(task_id, prio, window)
    except resource_manager.RemoteSlotTimeout as exc:
        diagnostics.log_event("REMOTE_ADMISSION", "Remote slot busy", level="INFO",
                              priority=prio.name, window_s=window)
        raise RemoteSlotBusy() from exc
    return _RemoteSlot(lane, task_id)


def _budget_refusal(reason):
    """Map a budget refusal to the right exception: slot busy is not a 429 (CL-R8-08)."""
    from . import budget
    if reason == budget.SLOT_BUSY_REASON:
        return RemoteSlotBusy()
    error = HTTPException(429, reason)
    error.no_retry = True           # a spending-limit denial is final; retrying cannot change it
    error.budget_denied = True
    return error


def _local_fallback_allowed(exc: Exception) -> bool:
    if getattr(exc, "remote_slot_busy", False):
        return True                 # nothing was sent; the free local answer is always safe
    if getattr(exc, "no_fallback", False):
        return False
    if isinstance(exc, HTTPException) and exc.status_code in {400, 403, 422}:
        return False
    if isinstance(exc, HTTPException) and exc.status_code == 429:
        detail = str(getattr(exc, "detail", "")).lower()
        if "plafond" in detail or "budget" in detail:
            return False
    try:
        from . import budget
        cfg = budget.load_config()
    except Exception:
        return False
    if cfg.get("mode") == "local" or not cfg.get("remote_authorized"):
        return False
    return bool(cfg.get("fallback_to_local_on_limit", False))


class GenerationCancelled(RuntimeError):
    """Raised when the active learner request is cancelled/superseded."""


class _ActiveInference:
    """One in-flight local/cloud inference that can be aborted from another thread."""

    def __init__(self, key: str = ""):
        self.key = key
        self.request_key = ""
        self.task_id = ""
        self.connection = None
        self.response = None
        self.sock = None
        self.aborted = False
        self.lock = threading.Lock()

    def attach(self, *, connection=None, response=None, task_id: str = ""):
        with self.lock:
            if connection is not None:
                self.connection = connection
                try:
                    if connection.sock is not None:
                        self.sock = connection.sock
                except Exception:
                    pass
            if response is not None:
                self.response = response
                try:
                    raw = getattr(getattr(response, "fp", None), "raw", None)
                    sock = getattr(raw, "_sock", None)
                    if sock is not None:
                        self.sock = sock
                except Exception:
                    pass
            if task_id:
                self.task_id = task_id
            should_abort = self.aborted
        if task_id and not should_abort and _task_preempted(task_id):
            should_abort = True
        if should_abort:
            self.abort()

    def attach_socket(self, sock):
        """Record the socket as soon as it is connected (before any response).

        Ollama sends its response headers only when the first token is ready, so
        a request cancelled during prompt evaluation has no response object yet:
        without the socket here, abort() could not interrupt it and the GPU kept
        working until the first token (R8C-NEW-16).
        """
        with self.lock:
            self.sock = sock
            should_abort = self.aborted
        if should_abort:
            self.abort()

    def abort(self):
        with self.lock:
            self.aborted = True
            sock, response, connection = self.sock, self.response, self.connection
            if sock is None and connection is not None:
                sock = getattr(connection, "sock", None)
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        for obj in (response, connection):
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass

    def close(self):
        with self.lock:
            self.sock = None
            self.response = None
            self.connection = None


_INFERENCE_LOCK = threading.Lock()
_ACTIVE_INFERENCE: dict[str, set[_ActiveInference]] = {}
_CANCELLED_REQUESTS: set[str] = set()
_MAX_CANCELLED = 512


PREEMPT_RETRIES = 3
_PREEMPTED_TASKS: set[str] = set()


def _abort_task_inference(task_id: str) -> None:
    """ResourceManager preemption hook: close the model connection of a preempted task.

    The task id is remembered first, so a task preempted just before its request is
    registered is aborted as soon as it attaches (R8C-NEW-18).
    """
    if not task_id:
        return
    with _INFERENCE_LOCK:
        _PREEMPTED_TASKS.add(task_id)
        if len(_PREEMPTED_TASKS) > _MAX_CANCELLED:
            for old in list(_PREEMPTED_TASKS)[: len(_PREEMPTED_TASKS) - _MAX_CANCELLED]:
                _PREEMPTED_TASKS.discard(old)
        streams = [stream for bucket in _ACTIVE_INFERENCE.values() for stream in bucket
                   if stream.task_id == task_id]
    for stream in streams:
        stream.abort()


resource_manager.register_preempt_hook(_abort_task_inference)


def _task_preempted(task_id: str) -> bool:
    if not task_id:
        return False
    with _INFERENCE_LOCK:
        return task_id in _PREEMPTED_TASKS


def _register_active_inference(active: _ActiveInference) -> str:
    key = (request_id.get() or "").strip() or f"anon-{id(active)}"
    active.request_key = key
    with _INFERENCE_LOCK:
        _ACTIVE_INFERENCE.setdefault(key, set()).add(active)
    return key


def _unregister_active_inference(active: _ActiveInference) -> None:
    with _INFERENCE_LOCK:
        bucket = _ACTIVE_INFERENCE.get(active.request_key)
        if bucket is not None:
            bucket.discard(active)
            if not bucket:
                _ACTIVE_INFERENCE.pop(active.request_key, None)


def reset_request_cancel(rid: str) -> None:
    if not rid:
        return
    with _INFERENCE_LOCK:
        _CANCELLED_REQUESTS.discard(rid)


def cancel_request(rid: str) -> int:
    """Abort active local/cloud inference sockets and ResourceManager tasks for a request."""
    if not rid:
        return 0
    with _INFERENCE_LOCK:
        _CANCELLED_REQUESTS.add(rid)
        if len(_CANCELLED_REQUESTS) > _MAX_CANCELLED:
            for old in list(_CANCELLED_REQUESTS)[: len(_CANCELLED_REQUESTS) - _MAX_CANCELLED]:
                _CANCELLED_REQUESTS.discard(old)
        streams = list(_ACTIVE_INFERENCE.get(rid, ()))
    task_ids = []
    for stream in streams:
        if stream.task_id:
            task_ids.append(stream.task_id)
        stream.abort()
    if task_ids:
        try:
            manager = resource_manager.get_resource_manager()
            for task_id in task_ids:
                manager.cancel(task_id)
        except Exception:
            pass
    return len(streams)


def active_inference_count(rid: str = "") -> int:
    with _INFERENCE_LOCK:
        if rid:
            return len(_ACTIVE_INFERENCE.get(rid, ()))
        return sum(len(items) for items in _ACTIVE_INFERENCE.values())


def _check_cancelled() -> None:
    rid = (request_id.get() or "").strip()
    if rid:
        with _INFERENCE_LOCK:
            if rid in _CANCELLED_REQUESTS:
                raise GenerationCancelled("Requête annulée ou remplacée.")
    callback = request_cancelled.get()
    if callback is not None:
        try:
            if callback():
                raise GenerationCancelled("Requête annulée ou remplacée.")
        except GenerationCancelled:
            raise
        except Exception:
            pass


HEADER_POLL_S = 0.05


def _wait_for_response(connection, active, timeout=120.0):
    """Wait for the model's response headers without blocking inside recv (R8C-NEW-22).

    Ollama answers with its headers only after the prompt has been evaluated. A cancel
    that closed the socket while the request thread was entering a blocking recv() was
    occasionally not seen on Windows (5 of 58 real cancels hung until the model answered).
    The wait now polls the socket for readability and the abort/cancel flags every 50 ms,
    so a cancel during prompt evaluation always ends the request.
    """
    deadline = time.monotonic() + timeout
    while True:
        if active.aborted:
            raise GenerationCancelled("Requête annulée ou remplacée.")
        _check_cancelled()
        sock = connection.sock
        if sock is None:
            raise GenerationCancelled("Requête annulée ou remplacée.")
        try:
            readable, _, failed = select.select([sock], [], [sock], HEADER_POLL_S)
        except (OSError, ValueError) as exc:
            if active.aborted:
                raise GenerationCancelled("Requête annulée ou remplacée.") from exc
            raise
        if readable or failed:
            return
        if time.monotonic() > deadline:
            raise socket.timeout("model response timeout")


def _abortable_http_stream(url, payload, token=None, timeout=120, *, task_id=""):
    """POST JSON and yield decoded Ollama NDJSON packets over an abortable connection."""
    active = _ActiveInference()
    parsed = urlsplit(url)
    connection = None
    try:
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.")
        connection_cls = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
        connection = connection_cls(parsed.hostname, parsed.port, timeout=timeout)
        # Never reconnect silently: an abort that closes the connection between connect()
        # and request() made http.client open a NEW, untracked socket, so the request ran
        # on uncancellable until the model answered (R8C-NEW-22, 1 in 20 real cancels).
        connection.auto_open = 0
        headers = {"Content-Type": "application/json", "Accept": "application/x-ndjson",
                   "User-Agent": "ProfesseurIA-local/1.0"}
        if token:
            headers["Authorization"] = "Bearer " + token
        body = json.dumps(payload, allow_nan=False).encode("utf-8")
        path = parsed.path or "/api/generate"
        if parsed.query:
            path += "?" + parsed.query
        _register_active_inference(active)
        active.attach(connection=connection, task_id=task_id)
        _check_cancelled()
        connection.connect()
        active.attach_socket(connection.sock)
        if active.aborted or connection.sock is None:
            raise GenerationCancelled("Requête annulée ou remplacée.")
        connection.request("POST", path, body=body, headers=headers)
        _wait_for_response(connection, active)
        response = connection.getresponse()
        active.attach(connection=connection, response=response, task_id=task_id)
        if response.status >= 400:
            status = response.status
            if status == 429:
                retry_after = response.getheader("Retry-After")
                raise HTTPException(429, "Quota ou limite du service atteint. Réessayez plus tard ou utilisez Ollama.",
                                    headers={"Retry-After": retry_after} if retry_after else None)
            if status in (401, 403):
                error = HTTPException(503, "Accès refusé par le service IA. Vérifiez la configuration et les droits de la clé API.")
                error.no_retry = True
                raise error
            if 400 <= status < 500:
                error = HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.")
                error.no_retry = True
                raise error
            error = HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.")
            error.ambiguous = True
            raise error
        while True:
            _check_cancelled()
            if active.aborted:
                raise GenerationCancelled("Requête annulée ou remplacée.")
            raw = response.readline()
            if not raw:
                break
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            try:
                packet = json.loads(line)
            except ValueError:
                if active.aborted:
                    raise GenerationCancelled("Requête annulée ou remplacée.")
                raise HTTPException(503, "Réponse du fournisseur invalide.")
            yield packet
            if packet.get("done"):
                break
    except GenerationCancelled:
        active.abort()
        raise
    except HTTPException:
        raise
    except (OSError, ValueError, http.client.HTTPException) as exc:
        if active.aborted:
            raise GenerationCancelled("Requête annulée ou remplacée.") from exc
        try:
            _check_cancelled()
        except GenerationCancelled:
            raise
        error = HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.")
        error.transient = isinstance(exc, OSError) and not isinstance(exc, socket.timeout)
        raise error from exc
    except Exception as exc:  # noqa: BLE001
        # abort() closes the socket/response from another thread; http.client then
        # fails inside its own state (e.g. AttributeError in _close_conn). A cancelled
        # request is a cancellation, not an internal error (R8C-NEW-09).
        if active.aborted:
            raise GenerationCancelled("Requête annulée ou remplacée.") from exc
        raise
    finally:
        active.close()
        _unregister_active_inference(active)
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass


def _ollama_stream_complete(url, payload, token=None, timeout=120, *, task_id=""):
    """Collect an Ollama stream=True response while keeping the socket abortable."""
    payload = {**payload, "stream": True}
    pieces = []
    final_packet = {}
    for packet in _abortable_http_stream(url, payload, token, timeout=timeout, task_id=task_id):
        piece = packet.get("response", "")
        if isinstance(piece, str) and piece:
            pieces.append(piece)
        if packet.get("done"):
            final_packet = dict(packet)
            break
    if not final_packet:
        final_packet = {"response": "".join(pieces)}
    if pieces:
        final_packet["response"] = "".join(pieces)
    return final_packet


# R8C-NEW-20: bounded GPU cancellation during prompt evaluation.
# Ollama's llama-server engine notices a closed client connection only after the whole
# prompt has been evaluated (measured on the GTX 1070: a cancel 50 ms into an uncached
# 1 500-token prompt left the GPU busy 1.46 s, whatever num_batch). The app therefore
# evaluates a long *uncached* prompt in growing prefixes (1-token calls on the same
# options, so the runner is not reloaded and its prompt cache keeps each prefix); a cancel
# or a P0 pre-emption then waits for at most one prefix step (about 230 tokens, ~250 ms).
# Already-cached prefixes are tracked here, so a warm (cached) prompt is sent in one call.
STAGED_PREFILL_CHARS = 500          # one step: ~160-180 tokens (~0.15 s on a GTX 1070)
STAGED_PREFILL_MIN_CHARS = 500      # uncached text up to one step is evaluated in one call
_PREFILL_KEYS: list[str] = []
_PREFILL_KEYS_MAX = 8
_PREFILL_LOCK = threading.Lock()


def _staged_prefill_enabled() -> bool:
    return os.getenv("PROFESSEUR_STAGED_PREFILL", "1").strip() != "0"


def _prefill_key(kind: str, payload: dict) -> tuple[str, str]:
    """(key, growing text): the key renders everything before and including the growing text."""
    if kind == "chat":
        messages = payload.get("messages") or []
        head = "\x1e".join(f"{m.get('role', '')}:{m.get('content', '')}" for m in messages[:-1])
        last = messages[-1] if messages else {}
        text = str(last.get("content") or "")
        return f"chat|{payload.get('model', '')}|{head}\x1e{last.get('role', '')}:" + text, text
    text = str(payload.get("prompt") or "")
    return f"gen|{payload.get('model', '')}|{payload.get('system') or ''}\x1e" + text, text


def _cached_prefix_chars(key: str) -> int:
    """Characters of `key` the model server still holds in its prompt cache.

    The server's prompt cache cannot be observed from here: only the prompt evaluated
    last is certain to be held (older prompts may be kept in host RAM or evicted). The
    shared prefix is therefore measured against the most recent key alone. Trusting an
    older key could overestimate the cache and send a first step of ~1 350 uncached
    characters, which kept the GPU busy 502 ms after a cancel (R8C-NEW-24). Under-
    estimating only re-sends cached text, which the server skips in a few ms.
    """
    with _PREFILL_LOCK:
        if not _PREFILL_KEYS:
            return 0
        known = _PREFILL_KEYS[-1]
        limit = min(len(known), len(key))
        index = 0
        while index < limit and known[index] == key[index]:
            index += 1
        return index


def _remember_prefill(key: str) -> None:
    with _PREFILL_LOCK:
        if key in _PREFILL_KEYS:
            _PREFILL_KEYS.remove(key)
        _PREFILL_KEYS.append(key)
        del _PREFILL_KEYS[:-_PREFILL_KEYS_MAX]


def _prefill_cuts(text: str, start: int) -> list[int]:
    """Word-boundary cut points after `start`, one per step, leaving a final step <= one step."""
    cuts, position = [], max(0, start)
    while len(text) - position > STAGED_PREFILL_CHARS:
        cut = text.rfind(" ", position + 1, position + STAGED_PREFILL_CHARS + 1)
        if cut <= position:
            cut = text.find(" ", position + STAGED_PREFILL_CHARS)
            if cut < 0:
                break
        cuts.append(cut)
        position = cut
    return cuts


def _staged_prefill(url, payload, token, *, kind: str, task_id: str = "", cancel_event=None) -> int:
    """Evaluate the uncached part of a long prompt in steps. Returns the number of steps sent."""
    key, text = _prefill_key(kind, payload)
    if not _staged_prefill_enabled() or not text:
        return 0
    offset = len(key) - len(text)
    cached = _cached_prefix_chars(key)
    start = max(0, cached - offset)
    if len(text) - start <= STAGED_PREFILL_MIN_CHARS:
        _remember_prefill(key)
        return 0
    steps = 0
    for cut in _prefill_cuts(text, start):
        _check_cancelled()
        if cancel_event is not None and cancel_event.is_set():
            raise GenerationCancelled("Requête annulée ou remplacée.")
        partial = json.loads(json.dumps(payload))
        partial.pop("format", None)
        partial["stream"] = True
        partial["options"] = {**(payload.get("options") or {}), "num_predict": 1}
        if kind == "chat":
            partial["messages"][-1]["content"] = text[:cut]
        else:
            partial["prompt"] = text[:cut]
        for packet in _abortable_http_stream(url, partial, token, task_id=task_id):
            if packet.get("done"):
                break
        steps += 1
        _remember_prefill(key[:offset + cut])
    _remember_prefill(key)
    return steps


def _rm_enabled() -> bool:
    return os.getenv("PROFESSEUR_RESOURCE_MANAGER", "1").strip() != "0"


def _active_agent_role_and_priority() -> tuple[str, resource_manager.Priority]:
    try:
        from . import course_preparation
        role = (course_preparation.active_role.get() or "").strip().lower()
    except Exception:
        role = ""
    if resource_priority.get() is not None:
        return role or "pedagogy", resource_priority.get()
    if role in {"document", "translation"}:
        return role, resource_manager.Priority.P2_BACKGROUND
    if role in {"evaluation", "illustration", "layout", "composition", "quality"}:
        return role, resource_manager.Priority.P1_PREPARATION
    return role or "pedagogy", resource_manager.Priority.P0_INTERACTIVE
CHAT_PROVIDERS = {
    # Defaults verified against official provider docs on 2026-12-14.
    # The legacy "deepseek-chat" identifier was retired by DeepSeek; the current
    # chat models are deepseek-flash (thinking ON by default, disable for P0) and
    # deepseek-v4-pro. See https://api-docs.deepseek.com/quick_start/pricing
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
               "GEMINI_API_KEY", "PROFESSEUR_GEMINI_MODEL", "gemini-3.1-flash-lite"),
    "groq": ("https://api.groq.com/openai/v1/chat/completions",
             "GROQ_API_KEY", "PROFESSEUR_GROQ_MODEL", "openai/gpt-oss-20b"),
    "mistral": ("https://api.mistral.ai/v1/chat/completions",
                "MISTRAL_API_KEY", "PROFESSEUR_MISTRAL_MODEL", "mistral-small-latest"),
    "deepseek": ("https://api.deepseek.com/v1/chat/completions",
                 "DEEPSEEK_API_KEY", "PROFESSEUR_DEEPSEEK_MODEL", "deepseek-flash"),
    "qwen": ("https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions",
             "QWEN_API_KEY", "PROFESSEUR_QWEN_MODEL", "qwen-plus"),
}

MODEL_PATTERN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_./:-]{0,99}")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_SOCKET_SINK: ContextVar = ContextVar("inference_socket_sink", default=None)


def _publish_socket(sock):
    active = _SOCKET_SINK.get()
    if active is not None and sock is not None:
        active.attach_socket(sock)


class _CapturingHTTPConnection(http.client.HTTPConnection):
    def connect(self):
        super().connect()
        _publish_socket(self.sock)


class _CapturingHTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        super().connect()
        _publish_socket(self.sock)


class _CapturingHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_CapturingHTTPConnection, req)


class _CapturingHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        kwargs = {"context": getattr(self, "_context", None)}
        if hasattr(self, "_check_hostname"):
            kwargs["check_hostname"] = self._check_hostname
        return self.do_open(_CapturingHTTPSConnection, req, **kwargs)


# Every model request goes through connections that hand their socket to the active
# inference the moment they connect, so a cancellation can interrupt the request
# while the server is still evaluating the prompt (R8C-NEW-16).
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect(),
                                     _CapturingHTTPHandler(), _CapturingHTTPSHandler())


class _socket_sink:
    """Route sockets opened in this block to `active` (same thread/context)."""

    def __init__(self, active):
        self.active = active
        self.token = None

    def __enter__(self):
        self.token = _SOCKET_SINK.set(self.active)
        return self.active

    def __exit__(self, *exc):
        _SOCKET_SINK.reset(self.token)
        return False


def local_model(name):
    return bool(MODEL_PATTERN.fullmatch(name) and "cloud" not in name.lower())


def endpoint(path):
    base = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/generate")
    url = urlsplit(base)
    if url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost", "::1"} or url.username or url.password:
        raise HTTPException(503, "OLLAMA_URL doit désigner un serveur Ollama local")
    return f"{url.scheme}://{url.netloc}/api/{path}"


def call(url, payload=None, token=None, timeout=120, *, google_key=None):
    if isinstance(payload, dict) and payload.get("stream") is True:
        # Wrapped/instrumented transports (or explicit callers) requesting a
        # stream must still use the abortable NDJSON transport, never a blocking
        # json.loads(response.read()) that keeps the GPU busy after cancellation.
        return _ollama_stream_complete(url, payload, token, timeout=timeout)
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "ProfesseurIA-local/1.0",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    if google_key:
        headers["x-goog-api-key"] = google_key
    data = None if payload is None else json.dumps(payload, allow_nan=False).encode()
    # Non-streamed calls (JSON planning, verification) are abortable as well: a
    # cancelled request must not leave the GPU busy until they finish (R8C-NEW-16).
    active = _ActiveInference()
    _register_active_inference(active)
    try:
        _check_cancelled()
        request = urllib.request.Request(url, data, headers)
        with _socket_sink(active), opener.open(request, timeout=timeout) as response:
            active.attach(response=response)
            return json.loads(response.read(12_000_000))
    except GenerationCancelled:
        raise
    except urllib.error.HTTPError as exc:
        if active.aborted:
            raise GenerationCancelled("Requête annulée ou remplacée.") from exc
        if exc.code == 429:
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            raise HTTPException(429, "Quota ou limite du service atteint. Réessayez plus tard ou utilisez Ollama.",
                                headers={"Retry-After": retry_after} if retry_after else None) from exc
        if exc.code in (401, 403):
            error = HTTPException(503, "Accès refusé par le service IA. Vérifiez la configuration et les droits de la clé API.")
            error.no_retry = True  # authentication failures are final, never retried
            raise error from exc
        if 400 <= exc.code < 500:
            error = HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.")
            error.no_retry = True  # invalid request / unsupported model / insufficient balance
            raise error from exc
        error = HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.")
        error.ambiguous = True  # 5xx may have been processed: never retried (duplicate-billing guard)
        raise error from exc
    except (OSError, ValueError) as exc:
        if active.aborted:
            raise GenerationCancelled("Requête annulée ou remplacée.") from exc
        error = HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.")
        error.transient = True  # connection-level failure before any answer: safe to retry
        raise error from exc
    except Exception as exc:  # noqa: BLE001
        if active.aborted:
            raise GenerationCancelled("Requête annulée ou remplacée.") from exc
        raise
    finally:
        active.close()
        _unregister_active_inference(active)


def _cloud_retryable(exc):
    """Retry only failures that are certainly pre-billing.

    429 = rejected before processing. Transient 503 = connection-level failure
    before any response was received. HTTP 5xx responses are ambiguous (the
    provider may have processed/billed the request) and are never retried, and
    4xx authentication/validation failures are final.
    """
    if not isinstance(exc, HTTPException):
        return False
    if getattr(exc, "no_retry", False):
        return False
    if exc.status_code == 429:
        return True
    return exc.status_code == 503 and bool(getattr(exc, "transient", False))


def _cloud_retry_delay(exc, attempt):
    retry_after = (getattr(exc, "headers", None) or {}).get("Retry-After")
    if retry_after:
        try:
            return min(float(retry_after), 30.0)
        except (TypeError, ValueError):
            pass
    # Exponential backoff with jitter to avoid thundering-herd retries.
    delay = min(2.0 * (2 ** attempt), 8.0)
    return delay * (0.5 + random.random())


def _cloud_max_attempts(provider):
    # Gemini keeps its own cooldown/fallback model chain in online_chat.
    if provider in {"deepseek", "qwen", "groq", "mistral"}:
        return int(os.getenv("PROFESSEUR_CLOUD_MAX_ATTEMPTS", "3"))
    return 1


def _call_with_retries(url, payload, key, timeout=40):
    attempts = max(1, int(os.getenv("PROFESSEUR_CLOUD_MAX_ATTEMPTS", "3")))
    for index in range(attempts):
        try:
            return call(url, payload, key, timeout=timeout)
        except HTTPException as exc:
            if _cloud_retryable(exc) and index < attempts - 1:
                diagnostics.log_event("CLOUD_RETRY", "Échec transitoire du fournisseur, nouvelle tentative",
                                      level="WARNING", provider=payload.get("model", ""),
                                      status=exc.status_code, attempt=index + 1)
                time.sleep(_cloud_retry_delay(exc, index))
                continue
            raise
    raise HTTPException(502, "Service IA indisponible.")


_ADAPTIVE_THINKING_HINTS = (
    "compare", "trade-off", "tradeoff", "architecture", "why", "prove", "design",
    "analyse", "analyze", "evaluate", "évalue", "compare", "pourquoi", "démontre",
    "conçois", "optimise", "diagnostic", "root cause", "cause racine",
)


def deepseek_thinking_decision(user_content: str, purpose: str = "") -> str:
    """Return 'enabled' or 'disabled' for deepseek-flash based on configured policy.

    PROFESSEUR_DEEPSEEK_THINKING:
      - default/0/disabled -> disabled for low-latency P0 interactions
      - 1/on/enabled      -> provider default (thinking enabled)
      - adaptive/auto     -> enabled only for long or complexity-heavy prompts
    """
    mode = os.getenv("PROFESSEUR_DEEPSEEK_THINKING", "").strip().lower()
    text = str(user_content or "")
    if immediate_turn.get():
        # Live learner turn: generation and documentary verification are answered
        # without hidden reasoning so the first useful sentence is not delayed.
        # Round 8 QWEN-R8-11: this guard is evaluated before any explicit enable
        # switch so an operator setting cannot silently push hidden reasoning
        # back onto the P0 path (the setting still governs P1/P2 work).
        return "disabled"
    if mode in {"1", "on", "enabled", "true", "yes"}:
        return "enabled"
    if mode in {"adaptive", "auto"}:
        compact = text.casefold()
        complex_prompt = len(text) > 1400 or any(hint in compact for hint in _ADAPTIVE_THINKING_HINTS)
        return "enabled" if complex_prompt else "disabled"
    tiered = os.getenv("PROFESSEUR_DEEPSEEK_THINKING_POLICY", "").strip().lower()
    if tiered in {"tiered", "p0p1p2", "role"}:
        tag = str(purpose or "").strip().upper()
        # P0 live student interaction stays low-latency; P1/P2 background work
        # may use deeper reasoning only when the prompt is genuinely complex.
        if tag.startswith(("P1", "P2")):
            compact = text.casefold()
            complex_prompt = len(text) > 1400 or any(hint in compact for hint in _ADAPTIVE_THINKING_HINTS)
            return "enabled" if complex_prompt else "disabled"
        return "disabled"
    return "disabled"


def _cloud_chat_payload(provider, model_name, user_content, schema, *, stream=False):
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": user_content}],
        "temperature": 0.15, "max_tokens": 1400 if schema else 900,
    }
    if stream:
        payload["stream"] = True
    if schema:
        payload["response_format"] = {"type": "json_object"}
    cap = int(output_cap.get() or 0)
    if cap > 0 and not schema:
        payload["max_tokens"] = min(payload["max_tokens"], cap)
    if provider == "deepseek":
        # Thinking is enabled by default on deepseek-flash and is incompatible
        # with low-latency P0 interactions; omit the parameter when enabled
        # (provider default) and explicitly disable when the policy says so.
        try:
            from . import course_preparation as _prep
            _role = str(_prep.active_role.get() or "")
        except Exception:
            _role = ""
        _purpose = {"pedagogy": "P0", "quality": "P1", "evaluation": "P1",
                    "translation": "P1", "illustration": "P2", "composition": "P2"}.get(_role, "P0")
        if deepseek_thinking_decision(user_content, purpose=_purpose) == "disabled":
            payload["thinking"] = {"type": "disabled"}
        else:
            # Thinking models spend completion tokens on hidden reasoning before
            # any user-visible content. A 900/1400-token cap was fully consumed
            # by reasoning (900 reasoning_tokens, empty content -> HTTP 502).
            payload["max_tokens"] = max(int(payload.get("max_tokens") or 0), 3072)
    return payload


_GEMINI_CHAT_FALLBACKS = (
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
)
_GEMINI_CHAT_COOLDOWN: dict[str, float] = {}
_GEMINI_PREFERRED_MODEL = ""


def reset_gemini_health():
    global _GEMINI_PREFERRED_MODEL
    _GEMINI_CHAT_COOLDOWN.clear()
    _GEMINI_PREFERRED_MODEL = ""


def active_gemini_chat_model() -> str:
    return _GEMINI_PREFERRED_MODEL or os.getenv("PROFESSEUR_GEMINI_MODEL") or CHAT_PROVIDERS["gemini"][3]


def probe_and_repair_gemini_chat(key: str) -> dict:
    """Clear cooldowns, test Gemini chat models in order, and lock the healthiest model."""
    global _GEMINI_PREFERRED_MODEL
    if not key:
        return {"ok": False, "model": "", "reason": "Aucune clé API Gemini enregistrée."}
    reset_gemini_health()
    url = CHAT_PROVIDERS["gemini"][0]
    primary = os.getenv("PROFESSEUR_GEMINI_MODEL") or CHAT_PROVIDERS["gemini"][3]
    ordered = list(dict.fromkeys([primary, *_GEMINI_CHAT_FALLBACKS]))
    last_reason = "Service Gemini indisponible."
    for candidate in ordered:
        payload = {
            "model": candidate,
            "messages": [{"role": "user", "content": "OK"}],
            "temperature": 0.0,
            "max_tokens": 8,
        }
        try:
            result = call(url, payload, key, timeout=14)
            content = result["choices"][0]["message"]["content"]
            if isinstance(content, str) and content.strip():
                _GEMINI_PREFERRED_MODEL = candidate
                diagnostics.log_event("GEMINI_REPAIR", "Gemini chat repaired", model=candidate)
                return {"ok": True, "model": candidate, "reason": ""}
        except HTTPException as exc:
            last_reason = exc.detail
            if exc.status_code in (429, 503):
                _GEMINI_CHAT_COOLDOWN[candidate] = time.monotonic() + (180 if exc.status_code == 429 else 90)
            diagnostics.log_event("GEMINI_REPAIR", "Gemini chat probe failed", level="WARNING", model=candidate, status=exc.status_code)
            continue
        except (KeyError, IndexError, TypeError):
            last_reason = "Réponse vide de Gemini."
            continue
    return {"ok": False, "model": "", "reason": last_reason}


def _authorize_cloud_call(provider, role):
    """Three-layer authorization for every paid call, including role-less helpers.

    Returns the ledger agent label ('interactive' when no agent role is active).
    """
    from . import budget
    if not remote_consent.get() or remote_provider.get() != provider:
        raise HTTPException(403, "Appel distant non autorisé pour cette étape")
    if role in budget.AGENT_ROLES:
        if budget.resolve_provider_for_agent(role) != provider:
            raise HTTPException(403, "Appel distant non autorisé pour cette étape")
        return role
    cfg = budget.load_config()
    if cfg.get("mode") == "local" or not cfg.get("remote_authorized"):
        raise HTTPException(403, "Appel distant non autorisé pour cette étape")
    if not (cfg.get("providers", {}).get(provider) or {}).get("enabled"):
        raise HTTPException(403, "Appel distant non autorisé pour cette étape")
    return "interactive"


def _agent_completion(provider, url, payload, key):
    from . import budget, course_preparation
    from uuid import uuid4
    raw_role = course_preparation.active_role.get()
    ledger_role = _authorize_cloud_call(provider, raw_role)

    def attempt():
        slot = _acquire_remote_slot()
        try:
            return attempt_admitted()
        finally:
            slot.release()

    def attempt_admitted():
        uid = uuid4().hex
        upper = len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) + 128
        limit = payload["max_tokens"]
        try:
            ok, _, reason = budget.reserve_budget(uid, provider, upper, limit,
                                                  purpose=str(raw_role or ledger_role))
        except TypeError:
            ok, _, reason = budget.reserve_budget(uid, provider, upper, limit)
        if not ok:
            raise _budget_refusal(reason)
        result = {}
        try:
            _check_cancelled()
            result = call(url, payload, key, timeout=40)
            return result
        finally:
            usage = result.get("usage") or {} if isinstance(result, dict) else {}
            def count(field, default):
                value = usage.get(field) if isinstance(usage, dict) else None
                return value if isinstance(value, int) and value >= 0 else default
            cached = (usage.get("prompt_cache_hit_tokens") if isinstance(usage, dict) else 0) or 0
            reasoning = (((usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
                          if isinstance(usage, dict) else 0) or 0)
            # Conservative accounting when a transport error leaves billing uncertain.
            try:
                budget.release_and_record_spend(uid, provider=provider, model_name=payload["model"],
                    agent_role=ledger_role, input_tokens=count("prompt_tokens", upper),
                    output_tokens=count("completion_tokens", limit), failed=not bool(result),
                    estimated=not isinstance(usage, dict) or not {"prompt_tokens","completion_tokens"} <= usage.keys(),
                    purpose=str(raw_role or ledger_role), cached_input_tokens=int(cached),
                    reasoning_tokens=int(reasoning))
            except TypeError:
                budget.release_and_record_spend(uid, provider=provider, model_name=payload["model"],
                    agent_role=ledger_role, input_tokens=count("prompt_tokens", upper),
                    output_tokens=count("completion_tokens", limit), failed=not bool(result),
                    estimated=not isinstance(usage, dict) or not {"prompt_tokens","completion_tokens"} <= usage.keys())

    attempts = _cloud_max_attempts(provider)
    for index in range(attempts):
        try:
            return attempt()
        except HTTPException as exc:
            if _cloud_retryable(exc) and index < attempts - 1:
                diagnostics.log_event("CLOUD_RETRY", "Échec transitoire du fournisseur, nouvelle tentative",
                                      level="WARNING", provider=provider, model=payload["model"],
                                      status=exc.status_code, attempt=index + 1)
                time.sleep(_cloud_retry_delay(exc, index))
                continue
            raise
    raise HTTPException(502, "Réponse vide ou invalide du fournisseur.")


def online_chat(provider, prompt, schema):
    global _GEMINI_PREFERRED_MODEL
    _check_cancelled()
    url, key_name, model_setting, default_model = CHAT_PROVIDERS[provider]
    key = (credentials.gemini_key() if provider == "gemini"
           else credentials.groq_key() if provider == "groq"
           else credentials.load_named_provider_key(provider) if provider in {"deepseek", "qwen"}
           else os.getenv(key_name, "").strip())
    if not key:
        error = HTTPException(503, "Clé API du fournisseur non configurée sur le serveur.")
        error.no_fallback = True
        raise error

    user_content = prompt
    if schema:
        user_content += (
            "\nRetourne uniquement un objet JSON respectant ce schéma : "
            + json.dumps(schema, ensure_ascii=False)
        )

    if provider == "gemini":
        primary = _GEMINI_PREFERRED_MODEL or os.getenv(model_setting) or default_model
        all_candidates = list(dict.fromkeys([primary, *_GEMINI_CHAT_FALLBACKS]))
        now = time.monotonic()
        candidates = [m for m in all_candidates if _GEMINI_CHAT_COOLDOWN.get(m, 0) <= now] or all_candidates
    else:
        candidates = [os.getenv(model_setting) or default_model]

    from . import course_preparation
    if course_preparation.agent_model.get():
        candidates = [course_preparation.agent_model.get()]
    last_exc = None
    for chosen_model in candidates:
        payload = _cloud_chat_payload(provider, chosen_model, user_content, schema)
        try:
            result = _agent_completion(provider, url, payload, key)
            answer = result["choices"][0]["message"]["content"]
            if isinstance(answer, str) and answer.strip():
                if provider == "gemini":
                    _GEMINI_PREFERRED_MODEL = chosen_model
                _note_provider(provider, chosen_model)
                return answer.strip()
            last_exc = HTTPException(502, "Réponse vide ou invalide du fournisseur.")
        except HTTPException as exc:
            last_exc = exc
            if provider == "gemini" and exc.status_code in (429, 502, 503):
                _GEMINI_CHAT_COOLDOWN[chosen_model] = time.monotonic() + (180 if exc.status_code == 429 else 90)
                diagnostics.log_event("GEMINI_FALLBACK", "Gemini chat model unavailable, trying next", level="WARNING", model=chosen_model, status=exc.status_code)
                continue
            raise
        except (KeyError, IndexError, TypeError):
            last_exc = HTTPException(502, "Réponse vide ou invalide du fournisseur.")
            if provider == "gemini":
                continue
            break

    if last_exc is not None:
        raise last_exc
    raise HTTPException(502, "Réponse vide ou invalide du fournisseur.")


def _online_generate(provider, prompt, schema):
    """Cancellable cloud generation for the interactive pipeline.

    OpenAI-compatible providers use genuine SSE streaming so a cancel closes the
    live HTTP connection (request cancellation is client-side; remote billing may
    still be controlled by the provider). Unit tests that monkeypatch ``call``
    keep the legacy single-call path.
    """
    _check_cancelled()
    if provider == "gemini" or call is not _default_call:
        return online_chat(provider, prompt, schema)
    user_content = prompt
    if schema:
        user_content += ("\nRetourne uniquement un objet JSON respectant ce schéma : "
                         + json.dumps(schema, ensure_ascii=False))
    pieces = []
    for piece in online_chat_stream(provider, user_content, schema=schema):
        pieces.append(piece)
    answer = "".join(pieces).strip()
    if not answer:
        raise HTTPException(502, "Réponse vide ou invalide du fournisseur.")
    _note_provider(provider, _cloud_model_name(provider))
    return answer


def online_chat_stream(provider, user_content, *, schema=None):
    """Genuine SSE streaming for OpenAI-compatible cloud chat providers.

    Yields content deltas as they arrive. Retries happen only before the first
    byte (a rejected request is not billed); once streaming has started, the
    loop never retries, so a retried request can never become a duplicate
    billable request. Closing the generator (client disconnect or
    cancellation) aborts the HTTP connection; when the final usage chunk does
    not arrive, spend accounting falls back to the conservative estimate.
    """
    from . import budget, course_preparation
    from uuid import uuid4
    if provider == "gemini":
        # Gemini keeps its existing single-block path with model fallback.
        reply = online_chat(provider, user_content, schema)
        yield reply
        return
    url, key_name, model_setting, default_model = CHAT_PROVIDERS[provider]
    key = (credentials.groq_key() if provider == "groq"
           else credentials.load_named_provider_key(provider) if provider in {"deepseek", "qwen"}
           else os.getenv(key_name, "").strip())
    if not key:
        error = HTTPException(503, "Clé API du fournisseur non configurée sur le serveur.")
        error.no_fallback = True
        raise error
    model_name = os.getenv(model_setting) or default_model
    if course_preparation.agent_model.get():
        model_name = course_preparation.agent_model.get()
    role = course_preparation.active_role.get()
    billed_role = _authorize_cloud_call(provider, role)
    payload = _cloud_chat_payload(provider, model_name, user_content, schema, stream=True)
    data = json.dumps(payload, allow_nan=False).encode()
    upper = len(data) + 128
    limit = payload["max_tokens"]
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream",
               "Authorization": "Bearer " + key}
    timeout = float(os.getenv("PROFESSEUR_CLOUD_TIMEOUT", "120"))
    attempts = 2 if _cloud_max_attempts(provider) > 1 else 1
    uid = None
    released = False

    def release(usage, failed, cancelled=False):
        nonlocal released
        if released:
            return
        released = True
        def count(field, default):
            value = usage.get(field) if isinstance(usage, dict) else None
            return value if isinstance(value, int) and value >= 0 else default
        cached = (usage.get("prompt_cache_hit_tokens") if isinstance(usage, dict) else 0) or 0
        reasoning = (((usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
                      if isinstance(usage, dict) else 0) or 0)
        try:
            budget.release_and_record_spend(uid, provider=provider, model_name=model_name,
                agent_role=billed_role, input_tokens=count("prompt_tokens", upper),
                output_tokens=count("completion_tokens", limit), failed=failed,
                estimated=not isinstance(usage, dict) or not {"prompt_tokens", "completion_tokens"} <= usage.keys(),
                purpose=str(role or billed_role), cached_input_tokens=int(cached),
                reasoning_tokens=int(reasoning), cancelled=bool(cancelled))
        except TypeError:
            budget.release_and_record_spend(uid, provider=provider, model_name=model_name,
                agent_role=billed_role, input_tokens=count("prompt_tokens", upper),
                output_tokens=count("completion_tokens", limit), failed=failed,
                estimated=not isinstance(usage, dict) or not {"prompt_tokens", "completion_tokens"} <= usage.keys())

    slot = _acquire_remote_slot()
    try:
        last_exc = None
        for index in range(attempts):
            usage = {}
            finished = False
            emitted = False
            last_exc = None
            uid = uuid4().hex
            released = False
            try:
                ok, _, reason = budget.reserve_budget(uid, provider, upper, limit, purpose=str(role or billed_role))
            except TypeError:
                ok, _, reason = budget.reserve_budget(uid, provider, upper, limit)
            if not ok:
                raise _budget_refusal(reason)
            active = _ActiveInference()
            _register_active_inference(active)
            try:
                _check_cancelled()
                request = urllib.request.Request(url, data, headers)
                with _socket_sink(active), opener.open(request, timeout=timeout) as response:
                    active.attach(response=response)
                    for raw in response:
                        if active.aborted:
                            raise GenerationCancelled("Requête annulée ou remplacée.")
                        _check_cancelled()
                        if not raw.strip():
                            continue
                        line = raw.decode("utf-8", "replace").strip()
                        if not line.startswith("data:"):
                            continue
                        chunk = line[5:].strip()
                        if chunk == "[DONE]":
                            finished = True
                            break
                        try:
                            packet = json.loads(chunk)
                        except ValueError:
                            last_exc = HTTPException(502, "Événement SSE invalide du fournisseur.")
                            break
                        if isinstance(packet, dict) and packet.get("usage"):
                            usage = packet["usage"]
                        piece = ((packet.get("choices") or [{}])[0].get("delta") or {}).get("content", "")
                        if piece:
                            emitted = True
                            yield piece
                if not finished and last_exc is None:
                    # Clean EOF without the [DONE] sentinel: a provider may close the
                    # stream normally. Treat it as a completed stream when content or
                    # usage arrived; an empty stream remains an explicit 502.
                    if emitted or usage:
                        finished = True
                    else:
                        last_exc = HTTPException(502, "Flux vide sans marqueur de fin.")
            except GeneratorExit:
                active.abort()
                raise
            except GenerationCancelled:
                active.abort()
                raise
            except urllib.error.HTTPError as exc:
                status = exc.code
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if status == 429:
                    last_exc = HTTPException(429, "Quota ou limite du service atteint. Réessayez plus tard ou utilisez Ollama.",
                                             headers={"Retry-After": retry_after} if retry_after else None)
                elif status in (401, 403):
                    last_exc = HTTPException(503, "Accès refusé par le service IA. Vérifiez la configuration et les droits de la clé API.")
                    last_exc.no_retry = True
                elif 400 <= status < 500:
                    last_exc = HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.")
                    last_exc.no_retry = True
                else:
                    last_exc = HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.")
                    last_exc.ambiguous = True
            except (OSError, ValueError) as exc:
                if active.aborted:
                    raise GenerationCancelled("Requête annulée ou remplacée.") from exc
                last_exc = HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.")
                last_exc.transient = True
            except Exception as exc:  # noqa: BLE001
                # abort() closes the socket/response from another thread; http.client then
                # fails inside its own state (e.g. AttributeError in _close_conn). A cancelled
                # request is a cancellation, not an internal error (R8C-NEW-09).
                if active.aborted:
                    raise GenerationCancelled("Requête annulée ou remplacée.") from exc
                raise
            finally:
                active.close()
                _unregister_active_inference(active)
                if not finished:
                    # Aborted or interrupted stream: no final usage chunk, bill conservatively.
                    release({}, failed=True, cancelled=True)
            if finished:
                release(usage, failed=False)
                return
            # Never retry once bytes were emitted: a retried request must not
            # become a duplicate billable request or duplicate narration.
            if _cloud_retryable(last_exc) and index < attempts - 1 and not emitted:
                diagnostics.log_event("CLOUD_STREAM_RETRY", "Stream interrompu avant le premier jeton, nouvelle tentative",
                                      level="WARNING", provider=provider, model=model_name,
                                      status=last_exc.status_code, attempt=index + 1)
                time.sleep(_cloud_retry_delay(last_exc, index))
                continue
            if last_exc is not None:
                raise last_exc
            raise HTTPException(502, "Réponse vide ou invalide du fournisseur.")
        raise HTTPException(502, "Réponse vide ou invalide du fournisseur.")
    finally:
        slot.release()


def _ollama_context(default):
    policy = os.getenv("PROFESSEUR_OLLAMA_FIXED_4096", "").strip().lower()
    if policy == "1":
        return 4096
    if policy == "auto" and _rm_enabled() and not remote_consent.get():
        gpu = resource_manager.get_resource_manager().snapshot_hardware().primary_gpu()
        if gpu and 0 < gpu.vram_total_mb <= 8192:
            return 4096
    if documentary_context.get() is not None:
        return documentary_context.get().context
    return default


def guard_documentary_prompt(payload):
    budget = documentary_context.get()
    if budget is None:
        return
    from .documentary_budget import Budget
    actual = Budget(payload["model"], payload["options"]["num_ctx"], payload["options"]["num_predict"])
    if not actual.fits(payload["prompt"]):
        raise HTTPException(422, "Le passage dépasse le contexte local disponible. Divisez l’explication.")


def _ollama_payload(name, prompt, schema=None, *, stream=False):
    fast = fast_mode.get()
    ctx = _ollama_context(4096 if (fast or len(prompt) < 10000) else 8192)
    predict = max_tokens.get() or (900 if schema else (360 if fast else 560))
    options = {
        "num_ctx": ctx,
        "num_predict": predict,
        "temperature": 0.45 if fast else 0.15,
        "repeat_penalty": 1.18 if fast else 1.08,
    }
    if not fast:
        options["seed"] = generation_seed.get() or 23
    payload = {
        "model": name,
        "prompt": prompt,
        "stream": stream,
        "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "20m"),
        "options": options,
    }
    if os.getenv("OLLAMA_THINK", "").strip() != "1":
        payload["think"] = False
    if schema:
        payload["format"] = schema
    return payload


def _default_local_model():
    """Deterministic local model identity; never performs network discovery.

    Mocked/unit paths must not depend on a running Ollama service. Real generation
    resolves/validates the installed model in _resolve_ollama().
    """
    configured = os.getenv("OLLAMA_MODEL", "").strip()
    if configured:
        return configured
    selected = (model_choice.get() or "").strip()
    if selected:
        return selected
    return "llama3.2:3b"


def _resolve_ollama():
    remote_url = os.getenv("PROFESSEUR_REMOTE_OLLAMA", "") if remote_consent.get() else ""
    if remote_consent.get() and not remote_url:
        raise HTTPException(503, "Service distant non configuré")
    if remote_url:
        url = urlsplit(remote_url)
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise HTTPException(503, "Le service distant exige une URL HTTPS administrée")
        name = os.getenv("PROFESSEUR_REMOTE_MODEL", "")
        if not name:
            raise HTTPException(503, "Modèle distant non configuré")
        return remote_url, name, os.getenv("PROFESSEUR_REMOTE_TOKEN")
    name = model_choice.get() or _default_local_model()
    if not local_model(name):
        raise HTTPException(422, "Choisissez un modèle Ollama local")
    if not installed(name):
        raise HTTPException(503, "Le modèle sélectionné doit être installé dans Ollama")
    return endpoint("generate"), name, None


def _report_context_limit(payload, result):
    context = payload["options"]["num_ctx"]
    evaluated = result.get("prompt_eval_count") or 0
    generated = result.get("eval_count") or 0
    if result.get("done_reason") == "length" or evaluated + generated >= context:
        generation_limited.set(True)
        diagnostics.log_event(
            "OLLAMA_CONTEXT", "Limite de contexte ou de génération atteinte",
            level="WARNING", model=payload["model"], context_tokens=context,
            prompt_tokens=evaluated, output_tokens=generated, done_reason=result.get("done_reason"),
        )


_default_call = call


def _record_local_call(name, prompt, schema, started, result=None):
    """Report one local generation, with Ollama's own counters, to the measured stage."""
    from . import course_preparation

    from . import budget
    role = course_preparation.active_role.get()
    if role in budget.AGENT_ROLES:
        try:
            budget.release_and_record_spend((request_id.get() or "").strip(), provider="ollama",
                model_name=name, agent_role=role,
                input_tokens=(result or {}).get("prompt_eval_count") or 0,
                output_tokens=(result or {}).get("eval_count") or 0, failed=result is None,
                estimated="eval_count" not in (result or {}), purpose=str(role),
                cancelled=result is None)
        except TypeError:
            budget.release_and_record_spend("", provider="ollama", model_name=name, agent_role=role,
                input_tokens=(result or {}).get("prompt_eval_count") or 0,
                output_tokens=(result or {}).get("eval_count") or 0, failed=result is None,
                estimated="eval_count" not in (result or {}))

    def milliseconds(key):
        value = (result or {}).get(key)
        return round(value / 1_000_000) if isinstance(value, (int, float)) else None

    course_preparation.record_model_call(
        model=name,
        prompt_chars=len(prompt),
        schema=bool(schema) or None,
        ms=round(1000 * (time.perf_counter() - started)),
        ollama_ms=milliseconds("total_duration"),
        load_ms=milliseconds("load_duration"),
        prompt_eval_ms=milliseconds("prompt_eval_duration"),
        eval_ms=milliseconds("eval_duration"),
        prompt_tokens=(result or {}).get("prompt_eval_count"),
        answer_tokens=(result or {}).get("eval_count"),
        failed=True if result is None else None,
    )


def generate(prompt, schema=None):
    _check_cancelled()
    provider = remote_provider.get()
    if remote_consent.get() and provider in CHAT_PROVIDERS:
        try:
            from . import budget as _budget_policy
            policy = _budget_policy.load_config()
        except Exception:
            policy = {}
        if policy and (policy.get("mode") == "local" or not policy.get("remote_authorized")):
            consent_token = remote_consent.set(False)
            provider_token = remote_provider.set("ollama")
            try:
                return generate(prompt, schema)
            finally:
                remote_provider.reset(provider_token)
                remote_consent.reset(consent_token)
        try:
            answer = _online_generate(provider, prompt, schema)
            _note_provider(provider, _cloud_model_name(provider))
            return answer
        except GenerationCancelled:
            raise
        except HTTPException as exc:
            if not _local_fallback_allowed(exc):
                raise
            fallback_used.set(True)
            fallback_reason.set(f"{provider}:{exc.status_code}:{str(exc.detail)[:120]}")
            diagnostics.log_event("PROVIDER_FALLBACK", "Cloud provider failed; local fallback authorized",
                                  level="WARNING", provider=provider, status=exc.status_code,
                                  reason=str(exc.detail)[:180])
            consent_token = remote_consent.set(False)
            provider_token = remote_provider.set("ollama")
            try:
                return generate(prompt, schema)
            finally:
                remote_provider.reset(provider_token)
                remote_consent.reset(consent_token)
    remote_url, name, token = _resolve_ollama()
    payload = _ollama_payload(name, prompt, schema, stream=False)
    started = time.perf_counter()
    _note_provider("ollama", name, fallback=bool(fallback_used.get()))

    if call is not _default_call:
        # Legacy/mock transport compatibility (unit tests monkeypatch model.call).
        # Keep local generation streaming even when an instrumentation wrapper
        # wraps model.call, so cancellation closes the real Ollama socket.
        payload["stream"] = True
        guard_documentary_prompt(payload)
        try:
            result = call(remote_url, payload, token)
        except GenerationCancelled:
            _record_local_call(name, prompt, schema, started)
            raise
        except HTTPException:
            _record_local_call(name, prompt, schema, started)
            raise
        _report_context_limit(payload, result)
        _record_local_call(name, prompt, schema, started, result)
        answer = result.get("response")
        if not isinstance(answer, str) or not answer.strip():
            raise HTTPException(502, "Réponse vide ou invalide du modèle")
        return answer.strip()

    if not _rm_enabled():
        guard_documentary_prompt(payload)
        try:
            result = _ollama_stream_complete(remote_url, payload, token)
        except GenerationCancelled:
            _record_local_call(name, prompt, schema, started)
            raise
        except HTTPException:
            _record_local_call(name, prompt, schema, started)
            raise
        _report_context_limit(payload, result)
        _record_local_call(name, prompt, schema, started, result)
        answer = result.get("response")
        if not isinstance(answer, str) or not answer.strip():
            raise HTTPException(502, "Réponse vide ou invalide du modèle")
        return answer.strip()

    from uuid import uuid4
    rm = resource_manager.get_resource_manager()
    role, prio = _active_agent_role_and_priority()
    try:
        installed_list = tags()
        discovery_ok = True
    except Exception:
        installed_list = [name]
        discovery_ok = False
    base_options = dict(payload["options"])
    interactive = prio == resource_manager.Priority.P0_INTERACTIVE
    for attempt in range(PREEMPT_RETRIES + 1):
        if not interactive:
            resource_manager.wait_for_interactive(_check_cancelled)
        if attempt:
            # Preempted by a P0 learner request (R8C-NEW-18): a user cancel still wins;
            # otherwise the same generation is redone once the P0 turn has the GPU.
            _check_cancelled()
            diagnostics.log_event("RM_PREEMPT_RETRY", "Génération de fond reprise après une demande P0",
                                  level="INFO", priority=prio.name, attempt=attempt)
        payload["options"] = dict(base_options)
        req = resource_manager.ResourceRequest(
            task_id=f"gen-{uuid4().hex[:10]}",
            agent_role=role,
            priority=prio,
            workload_type=resource_manager.WorkloadType.LLM_STRUCTURED if schema else resource_manager.WorkloadType.LLM_CHAT,
            requested_model=name,
            context_tokens=int(payload["options"].get("num_ctx", 4096)),
            max_output_tokens=int(payload["options"].get("num_predict", 560)),
            allow_fallback=True,
            # The last attempt is never preemptible, so background work always finishes.
            preemptible=prio != resource_manager.Priority.P0_INTERACTIVE and attempt < PREEMPT_RETRIES,
        )
        try:
            lease_cm = rm.acquire(req, installed_models=installed_list)
        except resource_manager.BackpressureError as exc:
            raise HTTPException(503, str(exc)) from exc
        except (resource_manager.TaskCancelledError, TimeoutError) as exc:
            raise HTTPException(503, str(exc)) from exc

        with _marked_lease(lease_cm, interactive) as lease:
            alloc = lease.allocation
            resolved_model.set(alloc.effective_model)
            trace = provider_trace.get()
            if trace:
                trace[-1]["model"] = alloc.effective_model
            if discovery_ok:
                payload["model"] = alloc.effective_model
                payload["keep_alive"] = alloc.keep_alive
                payload["options"]["num_ctx"] = alloc.ollama_options.get("num_ctx", payload["options"]["num_ctx"])
                payload["options"]["num_gpu"] = alloc.ollama_options.get("num_gpu", 999)
                if "num_thread" in alloc.ollama_options:
                    payload["options"]["num_thread"] = alloc.ollama_options["num_thread"]
            guard_documentary_prompt(payload)
            try:
                _staged_prefill(remote_url, payload, token, kind="gen", task_id=req.task_id,
                                cancel_event=alloc.cancel_event)
                result = _ollama_stream_complete(remote_url, payload, token, task_id=req.task_id)
            except GenerationCancelled:
                preempted = bool(getattr(alloc.cancel_event, "preempted", False))
                _record_local_call(alloc.effective_model, prompt, schema, started)
                rm.record_metrics(resource_manager.ExecutionMetrics(
                    task_id=req.task_id, agent_role=role, priority=int(prio),
                    workload_type=req.workload_type.value, model=alloc.effective_model,
                    device_mode=alloc.device_mode, queue_wait_ms=lease.queue_wait_ms,
                    load_ms=0.0, ttft_ms=None, total_ms=round((time.perf_counter() - started) * 1000, 1),
                    eval_tokens=0, tok_s=0.0, vram_peak_mb=None, ram_peak_mb=None,
                    fallback_applied=alloc.fallback_applied, cancelled=True,
                    error="preempted" if preempted else "cancelled",
                ))
                if not preempted:
                    raise
                continue
            except HTTPException as exc:
                _record_local_call(alloc.effective_model, prompt, schema, started)
                rm.record_metrics(resource_manager.ExecutionMetrics(
                    task_id=req.task_id, agent_role=role, priority=int(prio),
                    workload_type=req.workload_type.value, model=alloc.effective_model,
                    device_mode=alloc.device_mode, queue_wait_ms=lease.queue_wait_ms,
                    load_ms=0.0, ttft_ms=None, total_ms=round((time.perf_counter() - started) * 1000, 1),
                    eval_tokens=0, tok_s=0.0, vram_peak_mb=None, ram_peak_mb=None,
                    fallback_applied=alloc.fallback_applied, cancelled=alloc.cancel_event.is_set(),
                    error=str(exc.detail),
                ))
                raise
            _report_context_limit(payload, result)
            _record_local_call(alloc.effective_model, prompt, schema, started, result)
            eval_cnt = int(result.get("eval_count") or 0)
            eval_ns = float(result.get("eval_duration") or 0)
            load_ms = round(float(result.get("load_duration") or 0) / 1_000_000.0, 1)
            tok_s = round(eval_cnt / (eval_ns / 1e9), 2) if eval_ns > 0 else 0.0
            rm.record_metrics(resource_manager.ExecutionMetrics(
                task_id=req.task_id, agent_role=role, priority=int(prio),
                workload_type=req.workload_type.value, model=alloc.effective_model,
                device_mode=alloc.device_mode, queue_wait_ms=lease.queue_wait_ms,
                load_ms=load_ms, ttft_ms=None, total_ms=round((time.perf_counter() - started) * 1000, 1),
                eval_tokens=eval_cnt, tok_s=tok_s, vram_peak_mb=None, ram_peak_mb=None,
                fallback_applied=alloc.fallback_applied, cancelled=alloc.cancel_event.is_set(),
            ))
            answer = result.get("response")
            if not isinstance(answer, str) or not answer.strip():
                raise HTTPException(502, "Réponse vide ou invalide du modèle")
            return answer.strip()
    raise HTTPException(503, "Génération de fond interrompue.")


@contextmanager
def _marked_lease(lease_cm, interactive):
    """Enter a model lease; a learner (P0) call is marked busy until it is released."""
    if interactive:
        resource_manager.interactive_started(local_model=True)
    try:
        with lease_cm as lease:
            yield lease
    finally:
        if interactive:
            resource_manager.interactive_finished()


def stream_generate(prompt):
    provider = remote_provider.get()
    if remote_consent.get() and provider in CHAT_PROVIDERS:
        return online_chat_stream(provider, prompt)
    remote_url, name, token = _resolve_ollama()
    payload = _ollama_payload(name, prompt, None, stream=True)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(payload, allow_nan=False).encode()

    def _iterate():
        active = _ActiveInference()
        _register_active_inference(active)
        try:
            _check_cancelled()
            request = urllib.request.Request(remote_url, data, headers)
            emitted = False
            with _socket_sink(active), opener.open(request, timeout=120) as response:
                active.attach(response=response)
                for raw_line in response:
                    if active.aborted:
                        raise GenerationCancelled("Requête annulée ou remplacée.")
                    _check_cancelled()
                    if not raw_line.strip():
                        continue
                    packet = json.loads(raw_line)
                    piece = packet.get("response", "")
                    if piece:
                        emitted = True
                        yield piece
                    if packet.get("done"):
                        _report_context_limit(payload, packet)
                        break
            if not emitted:
                raise HTTPException(502, "Réponse vide ou invalide du modèle")
        except GenerationCancelled:
            active.abort()
            raise
        except GeneratorExit:
            active.abort()
            raise
        except HTTPException:
            raise
        except urllib.error.HTTPError as exc:
            if active.aborted:
                raise GenerationCancelled("Requête annulée ou remplacée.") from exc
            if exc.code == 429:
                raise HTTPException(429, "Quota ou limite du service atteint. Réessayez plus tard ou utilisez Ollama.") from exc
            if exc.code in (401, 403):
                raise HTTPException(503, "Accès refusé par le service IA. Vérifiez la configuration et les droits de la clé API.") from exc
            raise HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.") from exc
        except (OSError, ValueError) as exc:
            if active.aborted:
                raise GenerationCancelled("Requête annulée ou remplacée.") from exc
            raise HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.") from exc
        except Exception as exc:  # noqa: BLE001
            # abort() closes the socket/response from another thread; http.client then
            # fails inside its own state (e.g. AttributeError in _close_conn). A cancelled
            # request is a cancellation, not an internal error (R8C-NEW-09).
            if active.aborted:
                raise GenerationCancelled("Requête annulée ou remplacée.") from exc
            raise
        finally:
            active.close()
            _unregister_active_inference(active)

    return _iterate()


def stream_chat(messages, fallback_prompt=""):
    _check_cancelled()
    provider = remote_provider.get()
    if remote_consent.get() and provider in CHAT_PROVIDERS:
        try:
            from . import budget as _budget_policy
            policy = _budget_policy.load_config()
        except Exception:
            policy = {}
        if policy and (policy.get("mode") == "local" or not policy.get("remote_authorized")):
            consent_token = remote_consent.set(False)
            provider_token = remote_provider.set("ollama")
            try:
                return stream_chat(messages, fallback_prompt)
            finally:
                remote_provider.reset(provider_token)
                remote_consent.reset(consent_token)
        cloud = online_chat_stream(provider, fallback_prompt or messages[-1]["content"])

        def _cloud_with_fallback():
            emitted = False
            try:
                for piece in cloud:
                    if not emitted:
                        emitted = True
                        _note_provider(provider, _cloud_model_name(provider))
                    yield piece
            except GenerationCancelled:
                raise
            except HTTPException as exc:
                if emitted or not _local_fallback_allowed(exc):
                    raise
                fallback_used.set(True)
                fallback_reason.set(f"{provider}:{exc.status_code}:{str(exc.detail)[:120]}")
                diagnostics.log_event("PROVIDER_FALLBACK", "Cloud stream failed before first token; local fallback authorized",
                                      level="WARNING", provider=provider, status=exc.status_code)
                consent_token = remote_consent.set(False)
                provider_token = remote_provider.set("ollama")
                try:
                    for piece in stream_chat(messages, fallback_prompt):
                        yield piece
                finally:
                    remote_provider.reset(provider_token)
                    remote_consent.reset(consent_token)

        return _cloud_with_fallback()
    if remote_consent.get() and os.getenv("PROFESSEUR_REMOTE_OLLAMA", ""):
        return stream_generate(fallback_prompt or messages[-1]["content"])
    _, name, _ = _resolve_ollama()
    _note_provider("ollama", name, fallback=bool(fallback_used.get()))
    chat_url = endpoint("chat")
    fast = fast_mode.get()
    payload = {
        "model": name,
        "messages": messages,
        "stream": True,
        "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "20m"),
        "options": {
            "num_ctx": _ollama_context(4096),
            "num_predict": max_tokens.get() or (420 if fast else 1000),
            "temperature": 0.45 if fast else 0.15,
            "repeat_penalty": 1.15,
        },
    }
    if os.getenv("OLLAMA_THINK", "").strip() != "1":
        payload["think"] = False
    headers = {"Content-Type": "application/json"}
    data = json.dumps(payload, allow_nan=False).encode()

    def _iterate():
        lease_cm = None
        alloc = None
        started = time.perf_counter()
        ttft_ms = None
        eval_cnt = 0
        eval_ns = 0.0
        load_ms = 0.0
        if _rm_enabled():
            from uuid import uuid4
            rm = resource_manager.get_resource_manager()
            role, prio = _active_agent_role_and_priority()
            req_rm = resource_manager.ResourceRequest(
                task_id=f"chat-{uuid4().hex[:10]}",
                agent_role=role,
                priority=prio,
                workload_type=resource_manager.WorkloadType.LLM_CHAT,
                requested_model=name,
                context_tokens=int(payload["options"]["num_ctx"]),
                max_output_tokens=int(payload["options"]["num_predict"]),
                allow_fallback=True,
            )
            try:
                inst = tags()
                stream_discovery_ok = True
            except Exception:
                inst = [name]
                stream_discovery_ok = False
            try:
                lease_cm = rm.acquire(req_rm, installed_models=inst)
            except (resource_manager.BackpressureError, resource_manager.TaskCancelledError, TimeoutError) as exc:
                raise HTTPException(503, str(exc)) from exc
            alloc = lease_cm.allocation
            if stream_discovery_ok:
                payload["model"] = alloc.effective_model
                payload["keep_alive"] = alloc.keep_alive
                payload["options"]["num_ctx"] = alloc.ollama_options.get("num_ctx", payload["options"]["num_ctx"])
                payload["options"]["num_gpu"] = alloc.ollama_options.get("num_gpu", 999)
                if "num_thread" in alloc.ollama_options:
                    payload["options"]["num_thread"] = alloc.ollama_options["num_thread"]
        req_data = json.dumps(payload, allow_nan=False).encode()
        active = _ActiveInference()
        _register_active_inference(active)
        if alloc is not None:
            active.attach(task_id=alloc.task_id)
        try:
            _check_cancelled()
            if alloc is not None:
                _staged_prefill(chat_url, payload, None, kind="chat", task_id=alloc.task_id,
                                cancel_event=alloc.cancel_event)
                if alloc.cancel_event.is_set():
                    raise GenerationCancelled("Requête annulée ou remplacée.")
            request = urllib.request.Request(chat_url, req_data, headers)
            emitted = False
            with _socket_sink(active), opener.open(request, timeout=120) as response:
                active.attach(response=response)
                for raw_line in response:
                    if active.aborted or (alloc is not None and alloc.cancel_event.is_set()):
                        raise GenerationCancelled("Requête annulée ou remplacée.")
                    _check_cancelled()
                    if not raw_line.strip():
                        continue
                    packet = json.loads(raw_line)
                    piece = (packet.get("message") or {}).get("content", "")
                    if piece:
                        if ttft_ms is None:
                            ttft_ms = round((time.perf_counter() - started) * 1000.0, 1)
                        emitted = True
                        yield piece
                    if packet.get("done"):
                        _report_context_limit(payload, packet)
                        eval_cnt = int(packet.get("eval_count") or 0)
                        eval_ns = float(packet.get("eval_duration") or 0)
                        load_ms = round(float(packet.get("load_duration") or 0) / 1_000_000.0, 1)
                        break
            if not emitted and not (alloc is not None and alloc.cancel_event.is_set()):
                raise HTTPException(502, "Réponse vide ou invalide du modèle")
        except GenerationCancelled:
            active.abort()
            raise
        except GeneratorExit:
            active.abort()
            raise
        except HTTPException:
            raise
        except urllib.error.HTTPError as exc:
            if active.aborted:
                raise GenerationCancelled("Requête annulée ou remplacée.") from exc
            if exc.code == 429:
                raise HTTPException(429, "Quota ou limite du service atteint. Réessayez plus tard ou utilisez Ollama.") from exc
            if exc.code in (401, 403):
                raise HTTPException(503, "Accès refusé par le service IA. Vérifiez la configuration et les droits de la clé API.") from exc
            raise HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.") from exc
        except (OSError, ValueError) as exc:
            if active.aborted:
                raise GenerationCancelled("Requête annulée ou remplacée.") from exc
            raise HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.") from exc
        except Exception as exc:  # noqa: BLE001
            # abort() closes the socket/response from another thread; http.client then
            # fails inside its own state (e.g. AttributeError in _close_conn). A cancelled
            # request is a cancellation, not an internal error (R8C-NEW-09).
            if active.aborted:
                raise GenerationCancelled("Requête annulée ou remplacée.") from exc
            raise
        finally:
            active.close()
            _unregister_active_inference(active)
            if lease_cm is not None and alloc is not None:
                tok_s = round(eval_cnt / (eval_ns / 1e9), 2) if eval_ns > 0 else 0.0
                resource_manager.get_resource_manager().record_metrics(resource_manager.ExecutionMetrics(
                    task_id=alloc.task_id, agent_role="pedagogy", priority=0,
                    workload_type=resource_manager.WorkloadType.LLM_CHAT.value,
                    model=alloc.effective_model, device_mode=alloc.device_mode,
                    queue_wait_ms=lease_cm.queue_wait_ms, load_ms=load_ms, ttft_ms=ttft_ms,
                    total_ms=round((time.perf_counter() - started) * 1000.0, 1),
                    eval_tokens=eval_cnt, tok_s=tok_s, vram_peak_mb=None, ram_peak_mb=None,
                    fallback_applied=alloc.fallback_applied,
                    cancelled=bool(alloc.cancel_event.is_set() or active.aborted),
                ))
                lease_cm.release()

    return _iterate()


_TAGS_CACHE = {"url": "", "at": 0.0, "names": ()}
_TAGS_LOCK = threading.Lock()


def reset_tags_cache():
    """Clear the model-discovery cache (tests and explicit invalidation)."""
    with _TAGS_LOCK:
        _TAGS_CACHE.update({"url": "", "at": 0.0, "names": ()})


def _tags_ttl():
    try:
        return max(0.0, float(os.getenv("PROFESSEUR_OLLAMA_TAGS_TTL", "45")))
    except ValueError:
        return 45.0


def tags(force=False):
    """Installed Ollama models, cached for a short TTL (eliminates 12-29 calls/lesson)."""
    target = endpoint("tags")
    ttl = _tags_ttl()
    now = time.monotonic()
    with _TAGS_LOCK:
        if (not force and ttl > 0 and _TAGS_CACHE["url"] == target
                and _TAGS_CACHE["names"] and now - _TAGS_CACHE["at"] < ttl):
            return list(_TAGS_CACHE["names"])
    names = [row["name"] for row in call(target, timeout=5).get("models", [])
             if local_model(row["name"]) and not row.get("remote_host") and not row.get("remote_model")]
    with _TAGS_LOCK:
        _TAGS_CACHE.update({"url": target, "at": time.monotonic(), "names": tuple(names)})
    return names


def installed(name):
    final_component = name.rsplit("/", 1)[-1]
    tag = name if ":" in final_component else name + ":latest"
    return tag in tags()

def embed(inputs, name):
    if not local_model(name) or not installed(name):
        raise HTTPException(503, "Le modèle d’indexation doit être installé localement")
    if not _rm_enabled():
        vectors = call(endpoint("embed"), {"model": name, "input": inputs}).get("embeddings")
    else:
        from uuid import uuid4
        rm = resource_manager.get_resource_manager()
        req = resource_manager.ResourceRequest(
            task_id=f"emb-{uuid4().hex[:10]}",
            agent_role="document",
            priority=(resource_manager.Priority.P2_BACKGROUND if resource_priority.get() is None else resource_priority.get()),
            workload_type=resource_manager.WorkloadType.EMBEDDING,
            requested_model=name,
            context_tokens=2048,
            max_output_tokens=0,
        )
        started = time.perf_counter()
        with rm.acquire(req) as lease:
            alloc = lease.allocation
            payload = {
                "model": name,
                "input": inputs,
                "keep_alive": alloc.keep_alive,
                "options": alloc.ollama_options,
            }
            vectors = call(endpoint("embed"), payload).get("embeddings")
            rm.record_metrics(resource_manager.ExecutionMetrics(
                task_id=req.task_id, agent_role="document", priority=int(req.priority),
                workload_type=req.workload_type.value, model=name,
                device_mode=alloc.device_mode, queue_wait_ms=lease.queue_wait_ms,
                load_ms=0.0, ttft_ms=None, total_ms=round((time.perf_counter() - started) * 1000, 1),
                eval_tokens=len(inputs) if isinstance(inputs, list) else 1, tok_s=0.0,
                vram_peak_mb=0.0, ram_peak_mb=alloc.estimated_ram_mb,
                fallback_applied=alloc.fallback_applied, cancelled=alloc.cancel_event.is_set(),
            ))
    if not isinstance(vectors, list) or len(vectors) != len(inputs):
        raise HTTPException(502, "Index vectoriel invalide")
    normalized = []
    for vector in vectors:
        if not isinstance(vector, list) or not vector or any(not isinstance(n, (float, int)) for n in vector):
            raise HTTPException(502, "Index vectoriel invalide")
        norm = math.hypot(*vector)
        if not math.isfinite(norm) or not norm:
            raise HTTPException(502, "Index vectoriel invalide")
        normalized.append([n / norm for n in vector])
    return normalized

