"""Remote neural TTS providers: Microsoft Edge Neural (100% free), OpenAI TTS, and ElevenLabs TTS."""
import asyncio
import io
import json
import os
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import wave

from fastapi import HTTPException

from . import audio_clean, diagnostics, pronunciation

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


def edge_read_aloud(text: str, voice_id: str = "", rate: float = 1.0, language: str = "fr") -> tuple[bytes, str, list[list[float]]]:
    try:
        import edge_tts
    except ImportError:
        raise HTTPException(503, "Module edge-tts non installé.") from None
    default_voice = "fr-FR-VivienneMultilingualNeural" if language == "fr" else "en-US-EmmaMultilingualNeural"
    chosen = voice_id if voice_id in _EDGE_LABELS else default_voice
    pct = max(-30, min(40, int(round((float(rate or 1.0) - 1.0) * 100))))
    rate_str = f"{pct:+d}%"
    clipped_text = text[:3800]
    spoken_text = pronunciation.prepare_speech_text(clipped_text, language, "edge")

    async def _fetch() -> tuple[bytes, list[dict]]:
        comm = edge_tts.Communicate(spoken_text, chosen, rate=rate_str, boundary="WordBoundary")
        buf = bytearray()
        boundaries: list[dict] = []
        async for chunk in comm.stream():
            ctype = chunk.get("type")
            if ctype == "audio" and chunk.get("data"):
                buf.extend(chunk["data"])
            elif ctype == "WordBoundary":
                boundaries.append(chunk)
        return bytes(buf), boundaries

    try:
        mp3_data, boundaries = asyncio.run(_fetch())
    except Exception as exc:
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
