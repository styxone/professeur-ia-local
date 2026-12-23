"""R8-L1-CLOSURE — RC-D: Edge cancellation closes the stream, hedge result is atomic,
one voice per lesson session, bounded keeper thread (CL-R8-02/12/13/14)."""
import asyncio
import dis
import statistics
import sys
import threading
import time
import types

import pytest

from app import library, media, remote_tts


class _FakeComm:
    """Stands in for edge_tts.Communicate: an async-with session wrapping a chunk stream."""
    log: list = []
    mode = "stall"          # "stall" (no chunk ever) or "slow" (one chunk then wait)
    chunk_delay = 0.05

    def __init__(self, *args, **kwargs):
        pass

    async def stream(self):
        type(self).log.append("open")
        try:
            async with _Session(type(self).log):
                if type(self).mode == "slow":
                    yield {"type": "audio", "data": b"\x00" * 10}
                    await asyncio.sleep(type(self).chunk_delay)
                    yield {"type": "audio", "data": b"\x00" * 10}
                await asyncio.sleep(3600)
        finally:
            type(self).log.append("generator-exit")


class _Session:
    def __init__(self, log):
        self.log = log

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        self.log.append("close")
        return False


@pytest.fixture()
def fake_edge(monkeypatch):
    module = types.SimpleNamespace(Communicate=_FakeComm)
    monkeypatch.setitem(sys.modules, "edge_tts", module)
    monkeypatch.setattr(remote_tts, "EDGE_WARM_TTL_S", -1.0)       # no warm-up path in these tests
    monkeypatch.setattr(remote_tts, "EDGE_SYNTH_TIMEOUT_S", 5.0)
    _FakeComm.log = []
    yield _FakeComm
    remote_tts.stop_edge_keeper()


def _cancel_after(event, delay):
    timer = threading.Timer(delay, event.set)
    timer.start()
    return timer


def _measure_cancel(delay=0.15):
    cancel = threading.Event()
    _cancel_after(cancel, delay)
    with remote_tts.synthesis_scope(cancel):
        try:
            remote_tts.edge_read_aloud("Bonjour tout le monde.", "", 1.0, "fr")
        except remote_tts.EdgeCancelled:
            pass
        else:
            raise AssertionError("expected EdgeCancelled")
    return time.perf_counter()


def test_stalled_stream_cancel_is_observed_within_200ms(fake_edge):
    fake_edge.mode = "stall"
    cancel = threading.Event()
    set_at = {}

    def fire():
        set_at["t"] = time.perf_counter()
        cancel.set()

    threading.Timer(0.15, fire).start()
    with remote_tts.synthesis_scope(cancel), pytest.raises(remote_tts.EdgeCancelled):
        remote_tts.edge_read_aloud("Bonjour.", "", 1.0, "fr")
    elapsed_ms = (time.perf_counter() - set_at["t"]) * 1000
    assert elapsed_ms <= 200, elapsed_ms                     # was ~920 ms (budget expiry) before
    assert fake_edge.log[-2:] == ["close", "generator-exit"] or "close" in fake_edge.log


def test_midstream_cancel_closes_the_session(fake_edge):
    fake_edge.mode = "slow"
    _measure_cancel(0.12)
    assert "open" in fake_edge.log and "close" in fake_edge.log    # was ['open'] only before


def test_twenty_warm_cancellations_all_within_500ms_and_closed(fake_edge):
    latencies = []
    for index in range(20):
        fake_edge.log = []
        fake_edge.mode = "slow" if index % 2 else "stall"
        cancel = threading.Event()
        set_at = {}

        def fire():
            set_at["t"] = time.perf_counter()
            cancel.set()

        threading.Timer(0.08, fire).start()
        with remote_tts.synthesis_scope(cancel), pytest.raises(remote_tts.EdgeCancelled):
            remote_tts.edge_read_aloud("Phrase de test.", "", 1.0, "fr")
        latencies.append((time.perf_counter() - set_at["t"]) * 1000)
        assert "close" in fake_edge.log, (index, fake_edge.log)
    assert max(latencies) <= 500, latencies
    assert statistics.median(latencies) <= 120, latencies


def test_timeout_still_closes_the_session(fake_edge, monkeypatch):
    fake_edge.mode = "stall"
    monkeypatch.setattr(remote_tts, "EDGE_SYNTH_TIMEOUT_S", 0.2)
    with pytest.raises(Exception) as caught:
        remote_tts.edge_read_aloud("Bonjour.", "", 1.0, "fr")
    assert getattr(caught.value, "status_code", None) == 504
    assert "close" in fake_edge.log


def test_hedge_slots_are_returned_quickly_after_the_loser_is_cancelled(fake_edge, monkeypatch):
    fake_edge.mode = "stall"
    monkeypatch.setattr(library.voice_fallback, "edge_allowed", lambda language="": (True, ""))
    monkeypatch.setattr(media, "synthesize", lambda *a, **k: b"RIFF" + b"\x00" * 100)
    slots = library._EDGE_HEDGE_SLOTS
    outcome = library._hedged_edge_speech(library.Speech(text="Bonjour.", language="fr", engine="edge"))
    assert outcome["engine"] == "local" and outcome["audio"]
    deadline = time.perf_counter() + 0.25
    while slots._value < library.EDGE_HEDGE_MAX_WORKERS and time.perf_counter() < deadline:
        time.sleep(0.01)
    assert slots._value == library.EDGE_HEDGE_MAX_WORKERS
    time.sleep(0.05)
    assert library.hedged_edge_workers() == 0 and "close" in fake_edge.log


def test_hedge_result_is_published_in_one_store():
    worker_code = [c for c in library._hedged_edge_speech.__code__.co_consts if isinstance(c, types.CodeType)
                   and c.co_name == "edge_worker"][0]
    stores = [i.argval for i in dis.get_instructions(worker_code) if i.opname == "LOAD_CONST"]
    assert "result" in stores and "timings" not in stores and "voice" not in stores


def test_hedge_never_raises_keyerror_under_stress(monkeypatch):
    monkeypatch.setattr(library.voice_fallback, "edge_allowed", lambda language="": (True, ""))
    monkeypatch.setattr(remote_tts, "edge_read_aloud", lambda *a, **k: (b"RIFFedge", "Edge · Vivienne", [[0, 1]]))
    monkeypatch.setattr(media, "synthesize", lambda *a, **k: b"RIFFlocal")
    for _ in range(150):
        outcome = library._hedged_edge_speech(library.Speech(text="x", language="fr", engine="edge"))
        assert outcome["engine"] in {"edge", "local"}
        if outcome["engine"] == "edge":
            assert outcome["voice"] and outcome["timings"] is not None


def test_lesson_voice_session_keeps_trying_edge_after_a_local_first_clip(monkeypatch):
    # Owner decision 2026-12-21 (supersedes CL-R8-13): Edge Vivienne is the main voice and
    # Piper the fallback. A slow first clip may be spoken by Piper, but the lesson is not
    # locked to Piper: the next clips, fetched during playback, wait longer for Edge.
    monkeypatch.setattr(library.voice_fallback, "edge_allowed", lambda language="": (True, ""))
    monkeypatch.setattr(library, "EDGE_FIRST_CLIP_WAIT_S", 0.2)
    monkeypatch.setattr(library, "EDGE_NEXT_CLIP_WAIT_S", 2.0)
    budgets = []

    def slow_edge(*a, **k):
        budgets.append(getattr(remote_tts._budget_override, "value", None))
        time.sleep(0.6)
        return b"RIFFedge", "Edge · Vivienne", []

    monkeypatch.setattr(remote_tts, "edge_read_aloud", slow_edge)
    monkeypatch.setattr(media, "synthesize", lambda *a, **k: b"RIFFlocal")
    first = library._hedged_edge_speech(library.Speech(text="a", language="fr", engine="edge", voice_session="lesson-1"))
    assert first["engine"] == "local" and budgets == [0.2]
    second = library._hedged_edge_speech(library.Speech(text="b", language="fr", engine="edge", voice_session="lesson-1"))
    assert second["engine"] == "edge" and budgets == [0.2, 2.0]


def test_lesson_voice_session_locked_on_edge_waits_for_edge(monkeypatch):
    monkeypatch.setattr(library.voice_fallback, "edge_allowed", lambda language="": (True, ""))
    library.lock_voice_session("lesson-edge", "fr", "edge")
    monkeypatch.setattr(remote_tts, "edge_read_aloud",
                        lambda *a, **k: (time.sleep(0.5), (b"RIFFedge", "Edge · Vivienne", []))[1])
    monkeypatch.setattr(media, "synthesize", lambda *a, **k: b"RIFFlocal")
    outcome = library._hedged_edge_speech(library.Speech(text="a", language="fr", engine="edge",
                                                         voice_session="lesson-edge"))
    assert outcome["engine"] == "edge"                      # 0.5 s > 0.30 s grace, but the lesson voice is Edge


def test_keeper_thread_exits_when_idle_and_on_stop(monkeypatch):
    monkeypatch.setattr(remote_tts, "EDGE_WARM_TTL_S", 2.0)
    monkeypatch.setattr(remote_tts, "EDGE_KEEPER_IDLE_S", 0.0)
    monkeypatch.setattr(remote_tts, "_consent_still_granted", lambda profile: False)
    remote_tts._remember_voice("fr:x", "fr", "", "")
    thread = remote_tts._EDGE_KEEPER["thread"]
    assert thread is not None and thread.is_alive()
    thread.join(3.0)                                        # idle -> exits by itself (interval 1 s)
    assert not thread.is_alive() and remote_tts._EDGE_KEEPER["thread"] is None
    remote_tts._remember_voice("fr:y", "fr", "", "")
    assert remote_tts.stop_edge_keeper(2.0) is True


class _DoneComm:
    def __init__(self, *args, **kwargs):
        pass

    async def stream(self):
        yield {"type": "audio", "data": b"\x00" * 40}


def test_a_warm_up_never_keeps_the_voice_warm_by_itself(monkeypatch):
    # Agent 8 (owner logs, 22 Dec): the keeper's own warm-ups refreshed "recently used",
    # so Edge was called every ~13 s for hours after the last lesson.
    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=_DoneComm))
    monkeypatch.setattr(remote_tts, "_mp3_bytes_to_wav", lambda data: b"\x00" * 4844)
    remembered = []
    monkeypatch.setattr(remote_tts, "_remember_voice", lambda *a: remembered.append(a))
    try:
        remote_tts.edge_read_aloud("Bonjour.", "", 1.0, "fr", _warm=True)
    except Exception:  # noqa: BLE001 - only the keeper bookkeeping matters here
        pass
    assert remembered == []
    try:
        remote_tts.edge_read_aloud("Bonjour.", "", 1.0, "fr")
    except Exception:  # noqa: BLE001
        pass
    assert len(remembered) == 1
