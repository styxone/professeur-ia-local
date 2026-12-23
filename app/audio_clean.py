"""Fast, studio-grade PCM audio cleanup for local and cloud TTS voices.

Removes DC offset, neural vocoder background hiss/buzz (Piper/Kokoro), digital
clipping, and chunk-boundary clicks while preserving full vocal clarity.
Runs in < 5 ms per clip using pure numpy + stdlib wave.
"""
from __future__ import annotations

import io
import math
import wave


def clean_pcm_float32(samples, sample_rate: int, *, neural_local: bool = False):
    """Clean a mono float32 array in [-1, 1] and return int16 PCM bytes."""
    import numpy as np

    x = np.asarray(samples, dtype=np.float32)
    if x.size == 0:
        return b""
    sr = max(8000, int(sample_rate or 24000))

    # 1. Remove DC offset (prevents clicks and low-frequency thump)
    x = x - float(np.mean(x))

    # 2. Gentle 1-pole high-pass at ~70 Hz (cuts rumble/hum)
    rc_hp = 1.0 / (2.0 * math.pi * 70.0)
    dt = 1.0 / sr
    alpha_hp = rc_hp / (rc_hp + dt)
    # Vectorized approximation via short moving-average subtraction (~14 ms window)
    win_hp = max(16, int(sr / 70))
    if x.size > win_hp * 2:
        kernel = np.ones(win_hp, dtype=np.float32) / float(win_hp)
        low = np.convolve(x, kernel, mode="same")
        x = x - low * (1.0 - alpha_hp * 0.25)

    if neural_local:
        # 3. Preserve full vocal brilliance (> 4 kHz) — avoid destructive low-pass muffling.
        # Gentle silence noise-gate only in deep pauses to eliminate faint vocoder floor buzz.
        win_rms = max(32, int(sr * 0.020))  # 20 ms RMS envelope
        if x.size > win_rms * 2:
            sq = x * x
            csum = np.cumsum(np.insert(sq, 0, 0.0))
            rms = np.sqrt(np.maximum(0.0, (csum[win_rms:] - csum[:-win_rms]) / float(win_rms)))
            pad_l = win_rms // 2
            pad_r = x.size - rms.size - pad_l
            env = np.pad(rms, (pad_l, max(0, pad_r)), mode="edge")[: x.size]
            gate = np.clip((env - 0.0025) / (0.010 - 0.0025), 0.15, 1.0)
            x = x * gate

    # 5. Anti-clipping soft limiter + clean headroom normalization (target peak 0.88)
    peak = float(np.max(np.abs(x)))
    if peak > 1e-4:
        gain = min(2.2, 0.88 / peak)
        x = x * gain
        # Soft-knee limiter above 0.85 prevents any harsh digital crackle
        over = np.abs(x) > 0.85
        if np.any(over):
            x = np.where(over, np.sign(x) * (0.85 + 0.13 * np.tanh((np.abs(x) - 0.85) / 0.15)), x)

    # 6. Smooth 15 ms cosine fade-in & 28 ms cosine fade-out + 12 ms zero-muted tail
    # Preserves exact frame count while eliminating Piper/VITS trailing glottal "hic"
    fade_in = min(int(sr * 0.015), x.size // 4)
    if fade_in > 2:
        t_in = np.linspace(0.0, math.pi, fade_in, dtype=np.float32)
        x[:fade_in] *= 0.5 * (1.0 - np.cos(t_in))
    tail_mute = min(int(sr * 0.012), x.size // 8)
    fade_out = min(int(sr * 0.028), (x.size - tail_mute) // 3)
    if fade_out > 2:
        t_out = np.linspace(0.0, math.pi, fade_out, dtype=np.float32)
        end_idx = x.size - tail_mute
        x[end_idx - fade_out:end_idx] *= 0.5 * (1.0 + np.cos(t_out))
    if tail_mute > 0:
        x[-tail_mute:] = 0.0

    pcm16 = (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2")
    return pcm16.tobytes()


def clean_wav_bytes(wav_bytes: bytes, *, neural_local: bool = False) -> bytes:
    """Clean a mono 16-bit PCM WAV byte buffer and return polished WAV bytes."""
    if not wav_bytes or len(wav_bytes) <= 44:
        return wav_bytes
    try:
        import numpy as np

        with wave.open(io.BytesIO(wav_bytes), "rb") as reader:
            nch = reader.getnchannels()
            sw = reader.getsampwidth()
            sr = reader.getframerate()
            frames = reader.readframes(reader.getnframes())
        if nch != 1 or sw != 2 or not frames:
            return wav_bytes
        samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
        cleaned = clean_pcm_float32(samples, sr, neural_local=neural_local)
        if not cleaned:
            return wav_bytes
        out = io.BytesIO()
        with wave.open(out, "wb") as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(sr)
            writer.writeframes(cleaned)
        return out.getvalue()
    except Exception:
        return wav_bytes
