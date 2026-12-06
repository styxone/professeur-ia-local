"""Gemini Live audio transport with an explicit per-session opt-in."""
import asyncio
import base64
import io
import json
import os
import re
import time
import wave

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from . import diagnostics, model

ENDPOINT = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
)


def pcm_audio(data):
    import av

    samples = bytearray()
    with av.open(io.BytesIO(data)) as source:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in source.decode(audio=0):
            for part in resampler.resample(frame):
                samples.extend(bytes(part.planes[0])[:part.samples * 2])
            if len(samples) > 32 * 16000 * 2:
                raise ValueError("Audio longer than 32 seconds")
        for part in resampler.resample(None):
            samples.extend(bytes(part.planes[0])[:part.samples * 2])
    if not samples:
        raise ValueError("Empty audio")
    return samples


def validate(key, consent, *, audio_input=True):
    if not consent:
        sent = "de l’audio" if audio_input else "du texte à lire"
        raise HTTPException(403, f"L’envoi {sent} à Google exige votre accord explicite.")
    if not key:
        raise HTTPException(503, "Clé Gemini non configurée sur le serveur.")


async def open_session(key, instruction):
    from websockets.asyncio.client import connect

    socket = await connect(ENDPOINT, additional_headers={"x-goog-api-key": key},
                           open_timeout=12, close_timeout=2, max_size=2_000_000, proxy=None)
    try:
        name = os.getenv("PROFESSEUR_GEMINI_LIVE_MODEL", "gemini-3.1-flash-live-preview")
        await socket.send(json.dumps({"setup": {
            "model": "models/" + name.removeprefix("models/"),
            "generationConfig": {"responseModalities": ["AUDIO"]},
            "systemInstruction": {"parts": [{"text": instruction}]},
            "realtimeInputConfig": {"automaticActivityDetection": {"disabled": True}},
            "inputAudioTranscription": {}, "outputAudioTranscription": {},
        }}))
        if "setupComplete" not in json.loads(await asyncio.wait_for(socket.recv(), 12)):
            raise ValueError("Gemini Live setup failed")
        return socket
    except BaseException:
        await socket.close()
        raise


def event(kind, value=None):
    return json.dumps({"type": kind, "value": value}, ensure_ascii=False) + "\n"


async def exchange(key, instruction, data, persist):
    socket = None
    try:
        pcm = await run_in_threadpool(pcm_audio, data)
        socket = await open_session(key, instruction)

        async def send_audio():
            await socket.send(json.dumps({"realtimeInput": {"activityStart": {}}}))
            for offset in range(0, len(pcm), 3200):
                chunk = base64.b64encode(pcm[offset:offset + 3200]).decode("ascii")
                await socket.send(json.dumps({"realtimeInput": {
                    "audio": {"data": chunk, "mimeType": "audio/pcm;rate=16000"}
                }}))
            await socket.send(json.dumps({"realtimeInput": {"activityEnd": {}}}))

        question, answer = [], []
        await send_audio()
        async with asyncio.timeout(50):
            while True:
                content = json.loads(await socket.recv()).get("serverContent", {})
                for field, kind, collected in (("inputTranscription", "question", question),
                                               ("outputTranscription", "answer", answer)):
                    fragment = content.get(field, {}).get("text")
                    if fragment:
                        collected.append(fragment)
                        yield event(kind, fragment)
                for part in content.get("modelTurn", {}).get("parts", []):
                    audio = part.get("inlineData", {})
                    if audio.get("mimeType", "").startswith("audio/pcm") and audio.get("data"):
                        yield event("audio", audio["data"])
                if content.get("turnComplete"):
                    break
        session = await run_in_threadpool(persist, "".join(question).strip(), "".join(answer).strip())
        yield event("complete", session)
    except Exception as error:
        status = getattr(getattr(error, "response", None), "status_code", None)
        code = getattr(getattr(error, "rcvd", None), "code", None)
        if status == 429 or code == 1013:
            message = "Quota Gemini Live atteint ou service temporairement saturé."
        else:
            message = "Gemini Live n’a pas terminé la réponse. Vérifiez la clé, le modèle, le quota et la connexion."
        yield event("error", message)
    finally:
        if socket is not None:
            await socket.close()



_TTS_COOLDOWN: dict[str, float] = {}
_LAST_TTS_MODEL: str = "Gemini"


def last_tts_voice_label() -> str:
    return _LAST_TTS_MODEL


def _decode_audio_part(data_b64: str, mime: str) -> bytes:
    audio = base64.b64decode(data_b64, validate=True)
    if audio.startswith(b"RIFF") and audio[8:12] == b"WAVE":
        return audio
    if audio and len(audio) % 2 == 0 and mime.startswith(("audio/pcm", "audio/L16")):
        rate_match = re.search(r"(?:^|;)\s*rate=(\d+)", mime)
        sample_rate = int(rate_match[1]) if rate_match else 24000
        if 8000 <= sample_rate <= 48000:
            wav = io.BytesIO()
            with wave.open(wav, "wb") as writer:
                writer.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
                writer.writeframes(audio)
            return wav.getvalue()
    raise ValueError("Unsupported Gemini audio format")


def _call_interactions_tts(key: str, model_name: str, text: str, style: str) -> bytes:
    payload = {
        "model": model_name,
        "input": [{"type": "user_input", "content": [{
            "type": "text", "text": text,
            "annotations": [{"type": "speech_metadata", "style": style}],
        }]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": "Kore"}]},
        "store": False,
    }
    result = model.call("https://generativelanguage.googleapis.com/v1beta/interactions", payload,
                        timeout=25, google_key=key)
    outputs = [part for step in result["steps"] if step.get("type") == "model_output"
               for part in step.get("content", []) if part.get("type") == "audio"]
    output = outputs[-1]
    return _decode_audio_part(output["data"], output.get("mime_type", ""))


def _call_classic_tts(key: str, model_name: str, text: str, style: str) -> bytes:
    prompt = f"Read aloud the following text ({style}). Do not add extra words:\n\n{text}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Kore"}}},
        },
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    result = model.call(url, payload, timeout=25, google_key=key)
    parts = result["candidates"][0]["content"]["parts"]
    inline = next(p["inlineData"] for p in parts if "inlineData" in p and p["inlineData"].get("data"))
    return _decode_audio_part(inline["data"], inline.get("mimeType", "audio/L16;rate=24000"))


def reset_tts_cooldowns():
    _TTS_COOLDOWN.clear()


def probe_and_repair_tts(key: str, language: str = "fr") -> dict:
    """Clear Gemini TTS cooldowns and quickly test whether Google's TTS endpoint is reachable."""
    if not key:
        return {"ok": False, "voice": "", "reason": "Aucune clé API Gemini enregistrée."}
    reset_tts_cooldowns()
    sample = "Bonjour." if language == "fr" else "Hello."
    try:
        audio = read_aloud(key, sample, 1.0, language)
        if audio and len(audio) > 44:
            return {"ok": True, "voice": last_tts_voice_label() or "Gemini", "reason": ""}
    except HTTPException as exc:
        return {"ok": False, "voice": "", "reason": exc.detail}
    return {"ok": False, "voice": "", "reason": "Service vocal Gemini temporairement indisponible."}


def read_aloud(key, text, rate, language="fr"):
    global _LAST_TTS_MODEL
    lang_note = (
        "spoken strictly in native French (français de France) — never switch to an English accent or English reading"
        if language == "fr" else
        "spoken strictly in clear natural English"
    )
    style = f"clear, warm narration with natural pauses, {lang_note}"
    if rate < 1:
        style += ", slightly slower"
    elif rate > 1:
        style += ", a brisk pace"

    primary = os.getenv("PROFESSEUR_GEMINI_TTS_MODEL") or "gemini-3.8-flash-lite-tts"
    candidates = [
        (primary, "interactions", f"Gemini ({primary.replace('gemini-', '').replace('-tts', '')})"),
        ("gemini-3.8-flash-tts", "interactions", "Gemini 3.8 Flash"),
        ("gemini-2.5-flash-preview-tts", "classic", "Gemini 2.5 Flash"),
    ]
    seen = set()
    ordered = []
    for item in candidates:
        if item[0] not in seen:
            seen.add(item[0])
            ordered.append(item)

    now = time.monotonic()
    active_candidates = [c for c in ordered if _TTS_COOLDOWN.get(c[0], 0) <= now]
    if not active_candidates:
        raise HTTPException(503, "Gemini TTS est temporairement indisponible (bascule automatique vers Edge Neural).")
    last_exc = None
    for model_name, api_kind, label in active_candidates:
        try:
            if api_kind == "interactions":
                audio = _call_interactions_tts(key, model_name, text, style)
            else:
                audio = _call_classic_tts(key, model_name, text, style)
            _LAST_TTS_MODEL = label
            diagnostics.log_event("SPEECH", "Gemini TTS succeeded", model=model_name, label=label)
            return audio
        except HTTPException as exc:
            last_exc = exc
            if exc.status_code in (404, 429, 503):
                _TTS_COOLDOWN[model_name] = time.monotonic() + (600 if exc.status_code == 429 else 120)
                diagnostics.log_event("SPEECH", "Gemini TTS model rate-limited, trying fallback", level="WARNING", model=model_name, status=exc.status_code)
                continue
            raise
        except (IndexError, KeyError, StopIteration, TypeError, ValueError) as exc:
            last_exc = HTTPException(502, "Gemini n’a pas retourné un fichier audio valide.")
            diagnostics.log_event("SPEECH", "Gemini TTS invalid audio payload", level="WARNING", model=model_name, error=str(exc))
            continue

    if last_exc is not None:
        raise last_exc
    raise HTTPException(502, "Gemini n’a pas retourné un fichier audio valide.")
