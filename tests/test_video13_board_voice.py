"""Owner video 13 (23 Dec 2026): a stalled Edge connection is retried once before Piper."""
import asyncio
import sys
import types

from app import remote_tts


def test_stalled_edge_connection_is_retried_once(monkeypatch):
    calls = []

    async def fake_run(make_comm, budget_s):
        calls.append(budget_s)
        if len(calls) == 1:
            raise asyncio.TimeoutError()
        return b"mp3", []

    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=lambda *a, **k: None))
    monkeypatch.setattr(remote_tts, "_run_cancellable", fake_run)
    monkeypatch.setattr(remote_tts, "EDGE_WARM_TTL_S", -1)
    monkeypatch.setattr(remote_tts, "_mp3_bytes_to_wav", lambda data: b"RIFFwav")
    remote_tts.set_synthesis_budget(9.0)
    try:
        try:
            remote_tts.edge_read_aloud("Bonjour à tous.", "", 1.0, "fr")
        except Exception:  # noqa: BLE001 - later decoding steps are not under test
            pass
    finally:
        remote_tts.set_synthesis_budget(None)
    assert len(calls) == 2
    assert calls[0] < 9.0 and calls[1] <= 9.0  # the retry only gets what is left of the budget
