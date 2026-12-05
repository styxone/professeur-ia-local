"""Remote neural TTS providers: Microsoft Edge Neural (100% free), OpenAI TTS, and ElevenLabs TTS."""
import asyncio
import io
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import wave

from fastapi import HTTPException

from . import diagnostics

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
    return wav_buf.getvalue()


def edge_read_aloud(text: str, voice_id: str = "", rate: float = 1.0, language: str = "fr") -> tuple[bytes, str]:
    try:
        import edge_tts
    except ImportError:
        raise HTTPException(503, "Module edge-tts non installé.") from None
    default_voice = "fr-FR-VivienneMultilingualNeural" if language == "fr" else "en-US-EmmaMultilingualNeural"
    chosen = voice_id if voice_id in _EDGE_LABELS else default_voice
    pct = max(-30, min(40, int(round((float(rate or 1.0) - 1.0) * 100))))
    rate_str = f"{pct:+d}%"

    async def _fetch() -> bytes:
        comm = edge_tts.Communicate(text[:3800], chosen, rate=rate_str)
        buf = bytearray()
        async for chunk in comm.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                buf.extend(chunk["data"])
        return bytes(buf)

    try:
        mp3_data = asyncio.run(_fetch())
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
    label = edge_voice_label(chosen)
    diagnostics.log_event("SPEECH", "Edge Neural TTS succeeded", voice=chosen, label=label, bytes=len(wav_data))
    return wav_data, label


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
