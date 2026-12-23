"""Remote neural TTS providers: Microsoft Edge Neural (100% free), OpenAI TTS, and ElevenLabs TTS."""
import asyncio
import io
import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import wave

from fastapi import HTTPException

from . import audio_clean, diagnostics, pronunciation

# Last successful Edge synthesis per language/voice: drives the warm-up policy.
_EDGE_WARM_LOCK = threading.Lock()
_EDGE_LAST_SUCCESS: dict[str, float] = {}
_EDGE_WARM_INFLIGHT: dict[str, threading.Event] = {}
EDGE_WARM_TTL_S = float(os.getenv("PROFESSEUR_EDGE_WARM_TTL", "15"))
EDGE_WARM_WAIT_S = float(os.getenv("PROFESSEUR_EDGE_WARM_WAIT", "6"))
EDGE_SYNTH_TIMEOUT_S = float(os.getenv("PROFESSEUR_EDGE_TIMEOUT", "1.0"))
# Round 8 Loop 1: the English Edge voice answered in 0.45 s when healthy but often
# needed 2-5.5 s; the local English Piper voice is ready in ~0.2-0.6 s, so the
# English Edge attempt gets a short budget before the authorized local fallback.
EDGE_SYNTH_TIMEOUT_EN_S = float(os.getenv("PROFESSEUR_EDGE_TIMEOUT_EN", "0.8"))


def _synth_timeout(language: str) -> float:
    return EDGE_SYNTH_TIMEOUT_EN_S if str(language or "").lower().startswith("en") else EDGE_SYNTH_TIMEOUT_S
EDGE_WARM_TIMEOUT_S = float(os.getenv("PROFESSEUR_EDGE_WARM_TIMEOUT", "8"))
EDGE_WARM_TEXT = os.getenv("PROFESSEUR_EDGE_WARM_TEXT", "ok")

# Round 8 AUD-R8-01: a superseded Edge synthesis (the local voice already spoke)
# must stop instead of running to its own timeout. Callers open a synthesis scope
# carrying a threading.Event; edge_read_aloud observes it at every await point.
_CANCEL_LOCAL = threading.local()


class EdgeCancelled(Exception):
    """The caller cancelled this synthesis because another voice already answered."""


class synthesis_scope:
    """Bind a cancellation event to the Edge synthesis started inside this block."""

    def __init__(self, cancel=None):
        self.cancel = cancel
        self.previous = None

    def __enter__(self):
        self.previous = getattr(_CANCEL_LOCAL, "event", None)
        _CANCEL_LOCAL.event = self.cancel
        return self

    def __exit__(self, *exc_info):
        _CANCEL_LOCAL.event = self.previous
        return False


def synthesis_cancelled() -> bool:
    event = getattr(_CANCEL_LOCAL, "event", None)
    return bool(event is not None and event.is_set())


def _cancel_event():
    return getattr(_CANCEL_LOCAL, "event", None)


# CL-R8-02: cancellation is observed every CANCEL_POLL_S even when the stream is
# stalled (no chunk arrives), and the streaming task is cancelled INSIDE the running
# loop with a bounded grace, so the edge-tts/aiohttp session is really closed.
CANCEL_POLL_S = 0.02
CLOSE_GRACE_S = 2.0


async def _collect_stream(comm):
    buf = bytearray()
    boundaries: list[dict] = []
    async for chunk in comm.stream():
        ctype = chunk.get("type")
        if ctype == "audio" and chunk.get("data"):
            buf.extend(chunk["data"])
        elif ctype == "WordBoundary":
            boundaries.append(chunk)
    return bytes(buf), boundaries


async def _run_cancellable(make_comm, budget_s: float):
    """Run one Edge stream; raise EdgeCancelled within ~CANCEL_POLL_S of cancel,
    asyncio.TimeoutError at the budget, and always close the stream before returning."""
    loop = asyncio.get_running_loop()
    task = loop.create_task(_collect_stream(make_comm()))
    deadline = loop.time() + max(0.0, float(budget_s))
    try:
        while not task.done():
            if synthesis_cancelled():
                raise EdgeCancelled()
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise asyncio.TimeoutError()
            await asyncio.wait({task}, timeout=min(CANCEL_POLL_S, remaining))
        if synthesis_cancelled():
            raise EdgeCancelled()
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            # Let the generator's `async with` session exit run here, in this loop.
            await asyncio.wait({task}, timeout=CLOSE_GRACE_S)
        if task.done() and not task.cancelled():
            task.exception()  # mark retrieved: no "exception was never retrieved" noise


def _edge_voice_key(language, voice_id, chosen):
    return f"{language}:{chosen}"


EDGE_KEEPER_IDLE_S = float(os.getenv("PROFESSEUR_EDGE_KEEPER_IDLE", "120"))
_EDGE_KEEPER: dict = {"thread": None, "stop": None, "lock": threading.Lock(), "voices": {}}


def _consent_still_granted(profile_key):
    """Re-check the per-profile Edge voice consent before any keep-alive synthesis."""
    try:
        from . import study_store, voice_consent
        token = study_store.profile.set(profile_key)
        try:
            return voice_consent.is_authorized("edge")
        finally:
            study_store.profile.reset(token)
    except Exception:  # noqa: BLE001
        return False


def _keeper_loop(stop: threading.Event):
    """Keep recently used Edge voices warm; exits when no voice was used recently (CL-R8-14).

    The voice table is only read or changed under the keeper lock, and the thread
    stops as soon as the table is empty or `stop_edge_keeper()` is called, instead
    of polling for the whole process lifetime.
    """
    interval = max(1.0, min(EDGE_WARM_TTL_S * 0.5, 6.0))
    lock = _EDGE_KEEPER["lock"]
    while not stop.wait(interval):
        now = time.monotonic()
        with lock:
            for key, info in list(_EDGE_KEEPER["voices"].items()):
                if now - info["used"] > EDGE_KEEPER_IDLE_S:
                    _EDGE_KEEPER["voices"].pop(key, None)
            pending = [(key, dict(info)) for key, info in _EDGE_KEEPER["voices"].items()
                       if now - _EDGE_LAST_SUCCESS.get(key, 0.0) > EDGE_WARM_TTL_S * 0.5]
            if not _EDGE_KEEPER["voices"]:
                if _EDGE_KEEPER["thread"] is threading.current_thread():
                    _EDGE_KEEPER["thread"] = None
                return
        for key, info in pending:
            if stop.is_set():
                break
            if not _consent_still_granted(info.get("profile")):
                with lock:
                    _EDGE_KEEPER["voices"].pop(key, None)
                continue
            try:
                edge_read_aloud(EDGE_WARM_TEXT, info.get("voice", ""), 1.0, info["language"], _warm=True)
            except Exception:  # noqa: BLE001
                pass
    with lock:
        if _EDGE_KEEPER["thread"] is threading.current_thread():
            _EDGE_KEEPER["thread"] = None


def _remember_voice(key, language, voice_id, profile_key):
    if EDGE_WARM_TTL_S < 0:
        return
    with _EDGE_KEEPER["lock"]:
        _EDGE_KEEPER["voices"][key] = {"language": language, "voice": voice_id or "",
                                       "profile": profile_key, "used": time.monotonic()}
        if _EDGE_KEEPER["thread"] is None:
            stop = threading.Event()
            thread = threading.Thread(target=_keeper_loop, args=(stop,), name="edge-warm-keeper", daemon=True)
            _EDGE_KEEPER["thread"], _EDGE_KEEPER["stop"] = thread, stop
            thread.start()


def stop_edge_keeper(timeout: float = 2.0) -> bool:
    """Stop the keeper thread (shutdown/tests). Returns True when no keeper is running."""
    with _EDGE_KEEPER["lock"]:
        thread, stop = _EDGE_KEEPER.get("thread"), _EDGE_KEEPER.get("stop")
        _EDGE_KEEPER["voices"].clear()
    if stop is not None:
        stop.set()
    if thread is not None:
        thread.join(timeout)
    return thread is None or not thread.is_alive()


def warm_edge_voice(language: str = "fr", voice_id: str = "", rate: float = 1.0) -> None:
    """Open the authorized online voice endpoint while the answer is generated.

    The warm-up audio is discarded: it is never returned, played or counted as an
    answer. A concurrent real synthesis waits for this warm-up (bounded) instead
    of starting a second, competing connection to the same endpoint.
    """
    if EDGE_WARM_TTL_S < 0:
        return
    default_voice = "fr-FR-VivienneMultilingualNeural" if language == "fr" else "en-US-EmmaMultilingualNeural"
    chosen = voice_id if voice_id in _EDGE_LABELS else default_voice
    key = _edge_voice_key(language, voice_id, chosen)
    with _EDGE_WARM_LOCK:
        if time.monotonic() - _EDGE_LAST_SUCCESS.get(key, 0.0) <= EDGE_WARM_TTL_S:
            return
        if key in _EDGE_WARM_INFLIGHT:
            return
        done = threading.Event()
        _EDGE_WARM_INFLIGHT[key] = done
    try:
        edge_read_aloud(EDGE_WARM_TEXT, voice_id, rate, language, _warm=True)
    except Exception:  # noqa: BLE001 - a failed warm-up must never block the answer
        pass
    finally:
        with _EDGE_WARM_LOCK:
            _EDGE_WARM_INFLIGHT.pop(key, None)
        done.set()

EDGE_VOICES = [
    ("fr-FR-VivienneMultilingualNeural", "Edge · Vivienne (FR Multilingue · Gratuit)"),
    ("fr-FR-RemyMultilingualNeural", "Edge · Rémy (FR Multilingue · Homme)"),
    ("fr-FR-DeniseNeural", "Edge · Denise (FR · Gratuit)"),
    ("fr-FR-HenriNeural", "Edge · Henri (FR · Homme)"),
    ("fr-CA-SylvieNeural", "Edge · Sylvie (FR Canada · Gratuit)"),
    ("fr-CA-AntoineNeural", "Edge · Antoine (FR Canada · Homme)"),
    ("en-US-EmmaMultilingualNeural", "Edge · Emma (EN · Free)"),
    ("en-US-AndrewMultilingualNeural", "Edge · Andrew (EN · Male)"),
]

OPENAI_VOICES = [
    ("coral", "OpenAI · Coral (chaleureuse)"),
    ("alloy", "OpenAI · Alloy (neutre)"),
    ("nova", "OpenAI · Nova (féminine claire)"),
    ("shimmer", "OpenAI · Shimmer (douce)"),
    ("onyx", "OpenAI · Onyx (masculine grave)"),
    ("echo", "OpenAI · Echo (masculine posée)"),
]

ELEVENLABS_VOICES = [
    ("XB0fDUnXU5powFXDhCwa", "ElevenLabs · Charlotte (FR fluide)"),
    ("21m00Tcm4TlvDq8ikWAM", "ElevenLabs · Rachel (claire)"),
    ("EXAVITQu4vr4xnSDxMaL", "ElevenLabs · Sarah (naturelle)"),
    ("pNInz6obpgDQGcFmaJgB", "ElevenLabs · Adam (masculine)"),
    ("ErXwobaYiN019PkySvjV", "ElevenLabs · Antoni (posée)"),
]

_EDGE_LABELS = dict(EDGE_VOICES)
_OPENAI_LABELS = dict(OPENAI_VOICES)
_ELEVEN_LABELS = dict(ELEVENLABS_VOICES)


def edge_available() -> bool:
    try:
        import edge_tts  # noqa: F401
        return True
    except Exception:
        return False


def edge_voice_label(voice_id: str) -> str:
    full = _EDGE_LABELS.get(voice_id, "")
    if full:
        return full.split("(")[0].strip()
    return "Edge · Vivienne"


def _mp3_bytes_to_wav(mp3_bytes: bytes) -> bytes:
    import av

    samples = bytearray()
    with av.open(io.BytesIO(mp3_bytes)) as container:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=24000)
        for frame in container.decode(audio=0):
            for part in resampler.resample(frame):
                samples.extend(bytes(part.planes[0])[:part.samples * 2])
        for part in resampler.resample(None):
            samples.extend(bytes(part.planes[0])[:part.samples * 2])
    if not samples:
        raise ValueError("Empty decoded MP3 audio")
    wav_buf = io.BytesIO()
    with wave.open(wav_buf, "wb") as writer:
        writer.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        writer.writeframes(samples)
    return audio_clean.clean_wav_bytes(wav_buf.getvalue(), neural_local=False)


def _norm_sync_token(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", str(text or ""))
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "", stripped.lower())


def _subword_weight(tok: str) -> float:
    clean = re.sub(r"^[^\w]+|[^\w]+$", "", str(tok or ""), flags=re.UNICODE)
    if not clean:
        return 0.6
    parts = [p for p in re.split(r"[-/']", clean) if p]
    if len(parts) > 1:
        return sum(_subword_weight(p) for p in parts)
    if re.fullmatch(r"\d+([.,]\d+)*", clean):
        return max(1.2, len(re.sub(r"\D", "", clean)) * 1.15)
    if re.fullmatch(r"[A-Z]{2,6}\d*", clean):
        letters = len(re.findall(r"[A-Z]", clean))
        nums = len(re.findall(r"\d", clean))
        return max(1.8, letters * 1.15 + nums * 1.1)
    vowels = re.findall(r"[aeiouyàâäéèêëîïôöùûüœæ]+", clean.lower())
    return max(0.85, (len(vowels) or 1) + 0.35)


def align_edge_word_boundaries(text: str, boundaries: list[dict], wav_duration: float = 0.0) -> list[list[float]]:
    """Map exact Edge Neural TTS WordBoundary events 1-to-1 onto whitespace display tokens."""
    display_words = re.findall(r"\S+", str(text or ""))
    if not display_words or not boundaries or len(display_words) > 650:
        return []

    # 1. Expand any multi-word WordBoundary (e.g. "3 étapes") proportionally into single-word atoms
    atoms: list[tuple[float, float, str]] = []
    for ev in boundaries:
        raw_t = str(ev.get("text") or "").strip()
        if not raw_t:
            continue
        start_s = max(0.0, float(ev.get("offset") or 0) / 1e7)
        dur_s = max(0.02, float(ev.get("duration") or 0) / 1e7)
        end_s = start_s + dur_s
        subwords = re.findall(r"\S+", raw_t)
        if len(subwords) <= 1:
            norm = _norm_sync_token(raw_t)
            if norm:
                atoms.append((start_s, end_s, norm))
        else:
            weights = [_subword_weight(sw) for sw in subwords]
            total_w = sum(weights) or 1.0
            acc = 0.0
            for sw, wt in zip(subwords, weights):
                s0 = start_s + (acc / total_w) * dur_s
                acc += wt
                s1 = start_s + (acc / total_w) * dur_s
                norm = _norm_sync_token(sw)
                if norm:
                    atoms.append((s0, max(s0 + 0.02, s1), norm))

    if not atoms:
        return []

    # 2. Sequential alignment of display_words -> atoms (handles apostrophes, hyphens & standalone punctuation)
    n_disp = len(display_words)
    n_atoms = len(atoms)
    matched: list[tuple[float, float] | None] = [None] * n_disp
    j = 0

    for i, word in enumerate(display_words):
        wnorm = _norm_sync_token(word)
        if not wnorm:
            continue
        if j >= n_atoms:
            break

        # Direct or concatenated multi-atom match (e.g., "l'administrateur" -> ["l", "administrateur"] or "MD-102" -> ["md", "102"])
        found = None
        for look in range(j, min(n_atoms, j + 4)):
            a_start, a_end, a_norm = atoms[look]
            if a_norm == wnorm:
                found = (a_start, a_end, look + 1)
                break
            if wnorm.startswith(a_norm) and len(a_norm) < len(wnorm):
                combo = a_norm
                end_k = look
                while end_k + 1 < min(n_atoms, look + 5) and len(combo) < len(wnorm):
                    next_norm = atoms[end_k + 1][2]
                    if wnorm.startswith(combo + next_norm):
                        combo += next_norm
                        end_k += 1
                    else:
                        break
                if combo == wnorm:
                    found = (a_start, atoms[end_k][1], end_k + 1)
                    break
            # Edge occasionally merges a short punctuation/elision into one atom containing wnorm
            if a_norm.startswith(wnorm) or wnorm in a_norm:
                found = (a_start, a_end, look + 1)
                break

        if found is not None:
            matched[i] = (found[0], found[1])
            j = found[2]
        elif j < n_atoms:
            # Fallback: consume current atom if close in position (handles digits spoken as words like "102" -> "cent deux")
            a_start, a_end, _ = atoms[j]
            matched[i] = (a_start, a_end)
            j += 1

    # Require reasonable alignment coverage; otherwise fall back to PCM curve
    matched_count = sum(1 for m in matched if m is not None)
    alnum_count = sum(1 for w in display_words if _norm_sync_token(w))
    if alnum_count > 0 and matched_count < max(1, int(alnum_count * 0.55)):
        return []

    # 3. Fill standalone punctuation and any unmatched tokens monotonically between matched anchors
    max_dur = max(wav_duration or 0.0, atoms[-1][1])
    result: list[list[float]] = []
    for i in range(n_disp):
        if matched[i] is not None:
            s, e = matched[i]
        else:
            prev_end = result[-1][1] if result else atoms[0][0]
            # Look ahead to next matched anchor
            next_idx = next((k for k in range(i + 1, n_disp) if matched[k] is not None), None)
            if not _norm_sync_token(display_words[i]):
                # Standalone punctuation (:, !, ?, —): attach briefly right after previous word
                s = prev_end
                e = min(max_dur, s + 0.03)
            elif next_idx is not None:
                gap_span = max(0.03, matched[next_idx][0] - prev_end)
                missing_span = max(1, next_idx - i)
                step_d = gap_span / missing_span
                s = prev_end
                e = s + max(0.02, step_d)
            else:
                s = prev_end
                e = min(max_dur, max(s + 0.03, max_dur))
        s = round(max(0.0, min(max_dur, s)), 3)
        e = round(max(s + 0.02, min(max_dur + 0.05, e)), 3)
        if result and s < result[-1][0]:
            s = result[-1][0]
            e = max(s + 0.02, e)
        result.append([s, e])
    return result


# Per-thread synthesis budget set by the hedge worker (owner decision 2026-12-21: the
# clips after the first one of a lesson may wait longer for Edge Vivienne).
_budget_override = threading.local()


def set_synthesis_budget(seconds: float | None) -> None:
    _budget_override.value = float(seconds) if seconds else None


def edge_read_aloud(text: str, voice_id: str = "", rate: float = 1.0, language: str = "fr",
                    *, _warm: bool = False) -> tuple[bytes, str, list[list[float]]]:
    try:
        import edge_tts
    except ImportError:
        raise HTTPException(503, "Module edge-tts non installé.") from None
    default_voice = "fr-FR-VivienneMultilingualNeural" if language == "fr" else "en-US-EmmaMultilingualNeural"
    chosen = voice_id if voice_id in _EDGE_LABELS else default_voice
    pct = max(-30, min(40, int(round((float(rate or 1.0) - 1.0) * 100))))
    rate_str = f"{pct:+d}%"
    # Round 8 Loop 1: the Edge neural endpoint charges a one-time handshake
    # (1.3-7 s measured, language dependent) when it has been idle, while a warm
    # synthesis completes in ~0.4-0.6 s. A single discarded warm-up opens the
    # endpoint before the real sentence, so the learner hears the answer instead
    # of paying that handshake on the sentence itself.
    key = _edge_voice_key(language, voice_id, chosen)
    if synthesis_cancelled():
        raise EdgeCancelled()
    if not _warm and EDGE_WARM_TTL_S >= 0:
        with _EDGE_WARM_LOCK:
            stale = time.monotonic() - _EDGE_LAST_SUCCESS.get(key, 0.0) > EDGE_WARM_TTL_S
            inflight = _EDGE_WARM_INFLIGHT.get(key)
        if stale and inflight is not None:
            deadline = time.monotonic() + EDGE_WARM_WAIT_S
            cancel_event = _cancel_event()
            while not inflight.is_set() and time.monotonic() < deadline:
                if synthesis_cancelled():
                    raise EdgeCancelled()
                step = min(0.05, max(0.0, deadline - time.monotonic()))
                # Wake on cancel immediately instead of finishing a blind sleep.
                if cancel_event is not None:
                    cancel_event.wait(step)
                else:
                    inflight.wait(step)
        # Otherwise the synthesis itself is bounded by EDGE_SYNTH_TIMEOUT_S: a cold
        # endpoint either answers inside the budget or the caller falls back to the
        # local voice, so the learner never waits on an unbounded handshake.
    if synthesis_cancelled():
        raise EdgeCancelled()
    clipped_text = text[:3800]
    spoken_text = pronunciation.prepare_speech_text(clipped_text, language, "edge")

    def _make_comm():
        return edge_tts.Communicate(spoken_text, chosen, rate=rate_str, boundary="WordBoundary")

    budget_s = getattr(_budget_override, "value", None) or _synth_timeout(language)

    async def _with_one_retry():
        # Owner video 13 (23 Dec): Piper took over when one Edge connection stalled
        # (3 of 47 clips). A stalled socket rarely recovers, while a fresh connection
        # usually answers in about a second: inside the same budget, the first try gets
        # part of it and a second connection gets the rest.
        if _warm or budget_s < 5.0:
            return await _run_cancellable(_make_comm, EDGE_WARM_TIMEOUT_S if _warm else budget_s)
        first = min(budget_s - 2.5, max(3.0, budget_s * 0.55))
        started = time.monotonic()
        try:
            return await _run_cancellable(_make_comm, first)
        except asyncio.TimeoutError:
            if synthesis_cancelled():
                raise
            left = budget_s - (time.monotonic() - started)
            if left < 2.0:
                raise
            diagnostics.log_event("SPEECH", "Edge Neural TTS stalled, retrying once", level="INFO",
                                  voice=chosen, first_s=round(first, 1), left_s=round(left, 1))
            return await _run_cancellable(_make_comm, left)

    try:
        mp3_data, boundaries = asyncio.run(_with_one_retry())
    except EdgeCancelled:
        diagnostics.log_event("SPEECH", "Edge Neural TTS cancelled after the local voice answered",
                              level="INFO", voice=chosen)
        raise
    except asyncio.TimeoutError:
        if synthesis_cancelled():
            raise EdgeCancelled() from None
        diagnostics.log_event("SPEECH", "Edge Neural TTS timeout", level="WARNING", voice=chosen,
                              timeout_s=budget_s)
        raise HTTPException(504, "Microsoft Edge Neural TTS a dépassé le délai imparti.") from None
    except Exception as exc:
        if synthesis_cancelled():
            raise EdgeCancelled() from None
        diagnostics.log_event("SPEECH", "Edge Neural TTS error", level="WARNING", voice=chosen, error=type(exc).__name__)
        raise HTTPException(502, "Impossible de joindre Microsoft Edge Neural TTS.") from None

    if not mp3_data:
        raise HTTPException(502, "Audio Edge Neural TTS vide.")
    try:
        wav_data = _mp3_bytes_to_wav(mp3_data)
    except Exception as exc:
        diagnostics.log_event("SPEECH", "Edge MP3->WAV decode error", level="WARNING", error=str(exc))
        raise HTTPException(502, "Décodage audio Edge Neural TTS impossible.") from None
    wav_duration = max(0.0, (len(wav_data) - 44) / (24000.0 * 2.0))
    with _EDGE_WARM_LOCK:
        _EDGE_LAST_SUCCESS[key] = time.monotonic()
    if not _warm:
        # Agent 8 (owner logs, 22 Dec): a warm-up counted as use, so the keeper's own
        # warm-ups kept the voice "recently used" for ever and called Edge every ~13 s for
        # hours after the last lesson (1 221 calls), wearing the free voice's quota. Only a
        # real reading keeps the voice warm now; the keeper stops after its idle time.
        try:
            from . import study_store
            _remember_voice(key, language, voice_id, study_store.profile.get())
        except Exception:  # noqa: BLE001
            pass
    word_timings = align_edge_word_boundaries(spoken_text, boundaries, wav_duration)
    label = edge_voice_label(chosen)
    diagnostics.log_event(
        "SPEECH", "Edge Neural TTS succeeded",
        voice=chosen, label=label, bytes=len(wav_data),
        word_boundaries=len(boundaries), aligned_words=len(word_timings),
    )
    return wav_data, label, word_timings


def openai_voice_label(voice_id: str) -> str:
    return _OPENAI_LABELS.get(voice_id, f"OpenAI · {voice_id or 'Coral'}")


def elevenlabs_voice_label(voice_id: str) -> str:
    return _ELEVEN_LABELS.get(voice_id, "ElevenLabs")


def validate_openai_key(key: str) -> None:
    req = urllib.request.Request(
        "https://api.openai.com/v1/models",
        headers={"Authorization": f"Bearer {key}", "User-Agent": "ProfesseurIA/1.0"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            if resp.status >= 400:
                raise HTTPException(401, "Clé API OpenAI refusée.")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise HTTPException(401, "Clé API OpenAI invalide ou refusée.") from None
        raise HTTPException(502, f"OpenAI a répondu avec le code {exc.code}.") from None
    except Exception:
        raise HTTPException(502, "Impossible de joindre l’API OpenAI.") from None


def validate_elevenlabs_key(key: str) -> None:
    req = urllib.request.Request(
        "https://api.elevenlabs.io/v1/user",
        headers={"xi-api-key": key, "User-Agent": "ProfesseurIA/1.0"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            if resp.status >= 400:
                raise HTTPException(401, "Clé API ElevenLabs refusée.")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise HTTPException(401, "Clé API ElevenLabs invalide ou refusée.") from None
        raise HTTPException(502, f"ElevenLabs a répondu avec le code {exc.code}.") from None
    except Exception:
        raise HTTPException(502, "Impossible de joindre l’API ElevenLabs.") from None


def openai_read_aloud(key: str, text: str, voice: str = "coral", rate: float = 1.0, language: str = "fr") -> tuple[bytes, str]:
    if not key:
        raise HTTPException(503, "Clé API OpenAI non configurée.")
    chosen = voice if voice in _OPENAI_LABELS else "coral"
    model_name = os.getenv("PROFESSEUR_OPENAI_TTS_MODEL") or "gpt-4o-mini-tts"
    speed = max(0.75, min(1.5, float(rate or 1.0)))
    payload = {
        "model": model_name,
        "voice": chosen,
        "input": text[:4000],
        "response_format": "wav",
        "speed": speed,
    }
    if model_name == "gpt-4o-mini-tts":
        payload["instructions"] = (
            "Parle en français naturel, chaleureux et pédagogique comme un professeur."
            if language == "fr" else
            "Speak in clear, warm, natural English like a helpful teacher."
        )
    req = urllib.request.Request(
        "https://api.openai.com/v1/audio/speech",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "ProfesseurIA/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            audio = resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise HTTPException(429, "Quota OpenAI TTS atteint.") from None
        if exc.code in (401, 403):
            raise HTTPException(401, "Clé API OpenAI invalide ou sans crédit.") from None
        raise HTTPException(502, f"Erreur OpenAI TTS (HTTP {exc.code}).") from None
    except Exception as exc:
        diagnostics.log_event("SPEECH", "OpenAI TTS network error", level="WARNING", error=type(exc).__name__)
        raise HTTPException(502, "Impossible de joindre OpenAI TTS.") from None
    if not audio.startswith(b"RIFF"):
        raise HTTPException(502, "Format audio OpenAI inattendu.")
    label = openai_voice_label(chosen)
    diagnostics.log_event("SPEECH", "OpenAI TTS succeeded", model=model_name, voice=chosen, bytes=len(audio))
    return audio, label


def elevenlabs_read_aloud(key: str, text: str, voice_id: str = "", language: str = "fr") -> tuple[bytes, str]:
    if not key:
        raise HTTPException(503, "Clé API ElevenLabs non configurée.")
    chosen = voice_id if voice_id in _ELEVEN_LABELS else ELEVENLABS_VOICES[0][0]
    model_id = os.getenv("PROFESSEUR_ELEVENLABS_MODEL") or "eleven_multilingual_v2"
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{urllib.parse.quote(chosen)}?output_format=pcm_24000"
    payload = {
        "text": text[:3500],
        "model_id": model_id,
        "voice_settings": {"stability": 0.48, "similarity_boost": 0.78},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "xi-api-key": key,
            "Content-Type": "application/json",
            "User-Agent": "ProfesseurIA/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            pcm = resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise HTTPException(429, "Quota ElevenLabs atteint.") from None
        if exc.code in (401, 403):
            raise HTTPException(401, "Clé API ElevenLabs invalide ou sans crédit.") from None
        raise HTTPException(502, f"Erreur ElevenLabs TTS (HTTP {exc.code}).") from None
    except Exception as exc:
        diagnostics.log_event("SPEECH", "ElevenLabs TTS network error", level="WARNING", error=type(exc).__name__)
        raise HTTPException(502, "Impossible de joindre ElevenLabs TTS.") from None
    if not pcm or len(pcm) % 2 != 0:
        raise HTTPException(502, "Audio PCM ElevenLabs invalide.")
    wav_buf = io.BytesIO()
    with wave.open(wav_buf, "wb") as writer:
        writer.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        writer.writeframes(pcm)
    label = elevenlabs_voice_label(chosen)
    diagnostics.log_event("SPEECH", "ElevenLabs TTS succeeded", model=model_id, voice=chosen, bytes=wav_buf.tell())
    return wav_buf.getvalue(), label
