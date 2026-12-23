"""Stage H3 regressions: DeepSeek identifiers, bounded retries, genuine SSE streaming.

All network access is mocked; no DeepSeek API credit is consumed.
"""
import json
import types

import pytest
from fastapi import HTTPException

from app import budget, course_preparation, model


class _FakeSSEResponse:
    def __init__(self, lines):
        self._lines = [line.encode("utf-8") for line in lines]
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True
        return False

    def __iter__(self):
        return iter(self._lines)


SSE_LINES = [
    'data: {"choices": [{"delta": {"content": "Hel"}}]}',
    '',
    'data: {"choices": [{"delta": {"content": "lo"}}]}',
    'data: {"choices": [{"delta": {"content": ""}}], "usage": {"prompt_tokens": 3, "completion_tokens": 2}}',
    'data: [DONE]',
]


class _FakeOpener:
    def __init__(self, lines):
        self.lines = lines
        self.requests = []

    def open(self, request, timeout=0):
        self.requests.append((request, timeout))
        return _FakeSSEResponse(self.lines)


def _no_sleep(monkeypatch):
    monkeypatch.setattr(model.time, "sleep", lambda *_args, **_kw: None)


def _billed_deepseek(monkeypatch):
    """Consent + routing + billing stubs for the billed streaming path."""
    monkeypatch.setattr(budget, "resolve_provider_for_agent", lambda role: "deepseek")
    reserved, released = [], []
    monkeypatch.setattr(budget, "reserve_budget",
                        lambda uid, provider, upper, limit: (reserved.append((uid, upper, limit)) or (True, 0, "")))
    monkeypatch.setattr(budget, "release_and_record_spend",
                        lambda uid, **kw: released.append((uid, kw)))
    return reserved, released


def test_deepseek_default_model_and_thinking_disabled(monkeypatch):
    assert model.CHAT_PROVIDERS["deepseek"][3] == "deepseek-flash"
    payload = model._cloud_chat_payload("deepseek", "deepseek-flash", "Hi", None)
    assert payload["thinking"] == {"type": "disabled"}
    assert "stream" not in payload
    streaming = model._cloud_chat_payload("deepseek", "deepseek-flash", "Hi", None, stream=True)
    assert streaming["stream"] is True and streaming["thinking"] == {"type": "disabled"}
    monkeypatch.setenv("PROFESSEUR_DEEPSEEK_THINKING", "1")
    enabled = model._cloud_chat_payload("deepseek", "deepseek-flash", "Hi", None)
    assert "thinking" not in enabled
    # Other providers are untouched by the DeepSeek thinking switch.
    assert "thinking" not in model._cloud_chat_payload("mistral", "mistral-small-latest", "Hi", None)


def test_call_retries_on_429_then_succeeds(monkeypatch):
    attempts = []

    def fake_call(url, payload, token=None, timeout=120, *, google_key=None):
        attempts.append(payload)
        if len(attempts) < 3:
            raise HTTPException(429, "rate limited", headers={"Retry-After": "0"})
        return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setattr(model, "call", fake_call)
    _no_sleep(monkeypatch)
    result = model._call_with_retries("https://example.test", {"model": "deepseek-flash", "max_tokens": 10}, "k")
    assert len(attempts) == 3
    assert result["choices"][0]["message"]["content"] == "ok"


def test_call_does_not_retry_client_errors(monkeypatch):
    attempts = []

    def fake_call(url, payload, token=None, timeout=120, *, google_key=None):
        attempts.append(1)
        raise HTTPException(400, "Requête invalide")

    monkeypatch.setattr(model, "call", fake_call)
    _no_sleep(monkeypatch)
    with pytest.raises(HTTPException):
        model._call_with_retries("https://example.test", {"model": "m", "max_tokens": 10}, "k")
    assert len(attempts) == 1


def test_retry_delay_honors_retry_after_with_cap():
    exc = HTTPException(429, "x", headers={"Retry-After": "120"})
    assert model._cloud_retry_delay(exc, 0) == 30.0
    jittered = model._cloud_retry_delay(HTTPException(503, "x"), 1)
    assert 2.0 <= jittered <= 6.0  # 4s backoff +/- 50% jitter


def test_online_chat_stream_yields_deltas_with_deepseek_payload(monkeypatch):
    monkeypatch.setattr(model.credentials, "load_named_provider_key", lambda provider: "test-key")
    fake_opener = _FakeOpener(SSE_LINES)
    monkeypatch.setattr(model, "opener", fake_opener)
    _billed_deepseek(monkeypatch)
    role_token = course_preparation.active_role.set("quality")
    consent_token = model.remote_consent.set(True)
    provider_token = model.remote_provider.set("deepseek")
    try:
        chunks = list(model.online_chat_stream("deepseek", "Bonjour"))
    finally:
        course_preparation.active_role.reset(role_token)
        model.remote_consent.reset(consent_token)
        model.remote_provider.reset(provider_token)
    assert chunks == ["Hel", "lo"]
    request, timeout = fake_opener.requests[0]
    assert request.full_url == model.CHAT_PROVIDERS["deepseek"][0]
    assert request.headers["Authorization"] == "Bearer test-key"
    assert request.headers["Accept"] == "text/event-stream"
    payload = json.loads(request.data.decode("utf-8"))
    assert payload["stream"] is True
    assert payload["thinking"] == {"type": "disabled"}
    assert payload["model"] == "deepseek-flash"


def test_online_chat_stream_billing_records_actual_usage(monkeypatch):
    monkeypatch.setattr(model.credentials, "load_named_provider_key", lambda provider: "test-key")
    monkeypatch.setattr(model, "opener", _FakeOpener(SSE_LINES))
    reserved, released = _billed_deepseek(monkeypatch)
    role_token = course_preparation.active_role.set("quality")
    consent_token = model.remote_consent.set(True)
    provider_token = model.remote_provider.set("deepseek")
    try:
        chunks = list(model.online_chat_stream("deepseek", "Bonjour"))
        assert "".join(chunks) == "Hello"
        assert len(reserved) == 1
        assert len(released) == 1
        _, spend = released[0]
        assert spend["failed"] is False
        assert spend["input_tokens"] == 3 and spend["output_tokens"] == 2
        assert spend["provider"] == "deepseek" and spend["agent_role"] == "quality"
    finally:
        course_preparation.active_role.reset(role_token)
        model.remote_consent.reset(consent_token)
        model.remote_provider.reset(provider_token)


def test_online_chat_stream_abort_bills_conservatively(monkeypatch):
    monkeypatch.setattr(model.credentials, "load_named_provider_key", lambda provider: "test-key")
    fake_opener = _FakeOpener(SSE_LINES)
    monkeypatch.setattr(model, "opener", fake_opener)
    reserved, released = _billed_deepseek(monkeypatch)
    role_token = course_preparation.active_role.set("quality")
    consent_token = model.remote_consent.set(True)
    provider_token = model.remote_provider.set("deepseek")
    try:
        stream = model.online_chat_stream("deepseek", "Bonjour")
        assert next(stream) == "Hel"
        stream.close()  # client cancellation / disconnect
        assert len(reserved) == 1 and len(released) == 1
        assert released[0][1]["failed"] is True and released[0][1]["estimated"] is True
        assert fake_opener.requests  # connection was opened then closed by the generator
    finally:
        course_preparation.active_role.reset(role_token)
        model.remote_consent.reset(consent_token)
        model.remote_provider.reset(provider_token)


def test_online_chat_stream_budget_refusal_skips_network(monkeypatch):
    monkeypatch.setattr(model.credentials, "load_named_provider_key", lambda provider: "test-key")
    monkeypatch.setattr(model, "opener", types.SimpleNamespace(
        open=lambda *args, **kwargs: pytest.fail("network must not be called when the budget is exhausted")))
    monkeypatch.setattr(budget, "resolve_provider_for_agent", lambda role: "deepseek")
    monkeypatch.setattr(budget, "reserve_budget", lambda uid, provider, upper, limit: (False, 0, "Budget mensuel atteint"))
    role_token = course_preparation.active_role.set("quality")
    consent_token = model.remote_consent.set(True)
    provider_token = model.remote_provider.set("deepseek")
    try:
        with pytest.raises(HTTPException) as err:
            list(model.online_chat_stream("deepseek", "Bonjour"))
        assert err.value.status_code == 429
    finally:
        course_preparation.active_role.reset(role_token)
        model.remote_consent.reset(consent_token)
        model.remote_provider.reset(provider_token)


def test_agent_completion_retries_429_with_one_reservation_per_attempt(monkeypatch):
    reserved, released = _billed_deepseek(monkeypatch)
    role_token = course_preparation.active_role.set("quality")
    consent_token = model.remote_consent.set(True)
    provider_token = model.remote_provider.set("deepseek")
    calls = []

    def fake_call(url, payload, token=None, timeout=120, *, google_key=None):
        calls.append(1)
        if len(calls) == 1:
            raise HTTPException(429, "rate limited")
        return {"choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 7}}

    monkeypatch.setattr(model, "call", fake_call)
    _no_sleep(monkeypatch)
    try:
        result = model._agent_completion(
            "deepseek", "https://example.test", {"model": "deepseek-flash", "max_tokens": 10}, "k")
        assert result["choices"][0]["message"]["content"] == "ok"
        assert len(calls) == 2
        # Each attempt reserves and releases exactly once: no duplicate reservations,
        # no unaccounted retries, and the failed attempt is billed conservatively.
        assert len(reserved) == 2 and len(released) == 2
        assert released[0][1]["failed"] is True
        assert released[1][1]["failed"] is False
        assert released[1][1]["output_tokens"] == 7
    finally:
        course_preparation.active_role.reset(role_token)
        model.remote_consent.reset(consent_token)
        model.remote_provider.reset(provider_token)


def test_budget_rates_match_verified_deepseek_flash_pricing():
    rates = budget.DEFAULT_RATES_USD_PER_1M["deepseek"]
    assert rates["input"] == 0.15 and rates["output"] == 0.60


import urllib.error
from email.message import Message


class _ScriptedOpener:
    """Opener replaying a sequence of fake responses or HTTP errors."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []

    def open(self, request, timeout=0):
        self.requests.append(request)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _http_error(code, headers=None):
    message = Message()
    for key, value in (headers or {}).items():
        message[key] = value
    return urllib.error.HTTPError("https://api.deepseek.com/v1/chat/completions", code,
                                  "error", message, None)


def _stream_with_setup(monkeypatch, opener, *, role="quality", billing=True):
    monkeypatch.setattr(model.credentials, "load_named_provider_key", lambda provider: "test-key")
    monkeypatch.setattr(model, "opener", opener)
    reserved, released = _billed_deepseek(monkeypatch) if billing else ([], [])
    tokens = (course_preparation.active_role.set(role), model.remote_consent.set(True),
              model.remote_provider.set("deepseek"))
    return reserved, released, tokens


def _reset_stream_tokens(tokens):
    course_preparation.active_role.reset(tokens[0])
    model.remote_consent.reset(tokens[1])
    model.remote_provider.reset(tokens[2])


def test_online_chat_stream_clean_eof_without_done_completes(monkeypatch):
    lines = [
        'data: {"choices": [{"delta": {"content": "Bonjour"}}]}',
        'data: {"choices": [{"delta": {"content": ""}}], "usage": {"prompt_tokens": 5, "completion_tokens": 4}}',
    ]
    reserved, released, tokens = _stream_with_setup(monkeypatch, _FakeOpener(lines))
    try:
        chunks = list(model.online_chat_stream("deepseek", "Bonjour"))
    finally:
        _reset_stream_tokens(tokens)
    assert chunks == ["Bonjour"]
    assert len(reserved) == 1 and len(released) == 1
    assert released[0][1]["failed"] is False
    assert released[0][1]["input_tokens"] == 5 and released[0][1]["output_tokens"] == 4
    assert released[0][1]["estimated"] is False


def test_online_chat_stream_empty_clean_eof_raises_explicit_502(monkeypatch):
    lines = ['data: {"choices": [{"delta": {}}]}']
    reserved, released, tokens = _stream_with_setup(monkeypatch, _FakeOpener(lines))
    try:
        with pytest.raises(HTTPException) as err:
            list(model.online_chat_stream("deepseek", "Bonjour"))
    finally:
        _reset_stream_tokens(tokens)
    assert err.value.status_code == 502
    assert len(reserved) == 1 and len(released) == 1
    assert released[0][1]["failed"] is True


def test_online_chat_stream_malformed_event_is_explicit_and_not_retried(monkeypatch):
    opener = _ScriptedOpener([_FakeSSEResponse(['data: {not json', 'data: [DONE]'])])
    reserved, released, tokens = _stream_with_setup(monkeypatch, opener)
    try:
        with pytest.raises(HTTPException) as err:
            list(model.online_chat_stream("deepseek", "Bonjour"))
    finally:
        _reset_stream_tokens(tokens)
    assert err.value.status_code == 502
    assert len(opener.requests) == 1
    assert len(released) == 1 and released[0][1]["failed"] is True


def test_online_chat_stream_missing_usage_bills_estimated(monkeypatch):
    lines = ['data: {"choices": [{"delta": {"content": "Hi"}}]}', 'data: [DONE]']
    reserved, released, tokens = _stream_with_setup(monkeypatch, _FakeOpener(lines))
    try:
        chunks = list(model.online_chat_stream("deepseek", "Bonjour"))
    finally:
        _reset_stream_tokens(tokens)
    assert chunks == ["Hi"]
    assert released[0][1]["failed"] is False and released[0][1]["estimated"] is True


def test_online_chat_stream_retries_429_before_first_byte(monkeypatch):
    _no_sleep(monkeypatch)
    opener = _ScriptedOpener([_http_error(429, {"Retry-After": "0"}), _FakeSSEResponse(SSE_LINES)])
    reserved, released, tokens = _stream_with_setup(monkeypatch, opener)
    try:
        chunks = list(model.online_chat_stream("deepseek", "Bonjour"))
    finally:
        _reset_stream_tokens(tokens)
    assert chunks == ["Hel", "lo"]
    assert len(opener.requests) == 2
    assert len(reserved) == 2 and len(released) == 2
    assert released[0][1]["failed"] is True and released[1][1]["failed"] is False


def test_online_chat_stream_does_not_retry_ambiguous_5xx(monkeypatch):
    _no_sleep(monkeypatch)
    opener = _ScriptedOpener([_http_error(503), _FakeSSEResponse(SSE_LINES)])
    reserved, released, tokens = _stream_with_setup(monkeypatch, opener)
    try:
        with pytest.raises(HTTPException) as err:
            list(model.online_chat_stream("deepseek", "Bonjour"))
    finally:
        _reset_stream_tokens(tokens)
    assert err.value.status_code == 503
    assert len(opener.requests) == 1
    assert len(reserved) == 1 and len(released) == 1
    assert released[0][1]["failed"] is True


def test_online_chat_stream_auth_failure_is_not_retried(monkeypatch):
    _no_sleep(monkeypatch)
    opener = _ScriptedOpener([_http_error(401), _FakeSSEResponse(SSE_LINES)])
    reserved, released, tokens = _stream_with_setup(monkeypatch, opener)
    try:
        with pytest.raises(HTTPException) as err:
            list(model.online_chat_stream("deepseek", "Bonjour"))
    finally:
        _reset_stream_tokens(tokens)
    assert err.value.status_code == 503
    assert len(opener.requests) == 1
    assert len(released) == 1 and released[0][1]["failed"] is True


def test_cloud_retryable_only_pre_billing_failures():
    assert model._cloud_retryable(HTTPException(429, "rate limited"))
    transient = HTTPException(503, "connection reset")
    transient.transient = True
    assert model._cloud_retryable(transient)
    ambiguous = HTTPException(503, "bad gateway")
    ambiguous.ambiguous = True
    assert not model._cloud_retryable(ambiguous)
    refused = HTTPException(503, "forbidden")
    refused.no_retry = True
    assert not model._cloud_retryable(refused)
    assert not model._cloud_retryable(HTTPException(500, "server error"))


def test_call_with_retries_stops_on_ambiguous_5xx(monkeypatch):
    attempts = []

    def fake_call(url, payload, token=None, timeout=120, *, google_key=None):
        attempts.append(1)
        error = HTTPException(503, "bad gateway")
        error.ambiguous = True
        raise error

    monkeypatch.setattr(model, "call", fake_call)
    _no_sleep(monkeypatch)
    with pytest.raises(HTTPException) as err:
        model._call_with_retries("https://example.test", {"model": "deepseek-flash", "max_tokens": 10}, "k")
    assert err.value.status_code == 503
    assert len(attempts) == 1


def test_roleless_cloud_call_enforces_authorization_and_budget(monkeypatch):
    monkeypatch.setattr(model.credentials, "load_named_provider_key", lambda provider: "test-key")
    monkeypatch.setattr(model, "call", lambda *a, **k: pytest.fail("network must not be called"))
    consent = model.remote_consent.set(True)
    provider = model.remote_provider.set("deepseek")
    role = course_preparation.active_role.set("")
    try:
        budget.save_config({"mode": "local", "budget_usd": 5.0})
        with pytest.raises(HTTPException) as local_err:
            model.online_chat("deepseek", "Bonjour", None)
        assert local_err.value.status_code == 403
        budget.save_config({"mode": "hybrid", "remote_authorized": True, "budget_usd": 0.0,
                            "agent_routing": {"pedagogy": "deepseek"}})
        with pytest.raises(HTTPException) as budget_err:
            model.online_chat("deepseek", "Bonjour", None)
        assert budget_err.value.status_code == 429
    finally:
        course_preparation.active_role.reset(role)
        model.remote_consent.reset(consent)
        model.remote_provider.reset(provider)
