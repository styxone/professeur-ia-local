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
        # 3. Gentle high-frequency vocoder de-buzz (smooths metallic VITS/ONNX grain > ~8 kHz)
        # Lightweight 3-tap FIR [0.14, 0.72, 0.14] — preserves speech clarity while taming hiss
        if x.size > 4:
            x = 0.72 * x + 0.14 * np.roll(x, 1) + 0.14 * np.roll(x, -1)
            x[0] = 0.0
            x[-1] = 0.0

        # 4. Smooth silence noise-gate (eliminates faint background buzz in pauses between words)
        win_rms = max(32, int(sr * 0.020))  # 20 ms RMS envelope
        if x.size > win_rms * 2:
            sq = x * x
            csum = np.cumsum(np.insert(sq, 0, 0.0))
            rms = np.sqrt(np.maximum(0.0, (csum[win_rms:] - csum[:-win_rms]) / float(win_rms)))
            # Pad back to original length
            pad_l = win_rms // 2
            pad_r = x.size - rms.size - pad_l
            env = np.pad(rms, (pad_l, max(0, pad_r)), mode="edge")[: x.size]
            # Smooth gate curve: -48 dB (0.004) -> quiet floor, -36 dB (0.016) -> full pass
            gate = np.clip((env - 0.004) / (0.016 - 0.004), 0.08, 1.0)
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

    # 6. 12 ms smooth cosine fade-in & fade-out (zero start/stop pops)
    fade_n = min(int(sr * 0.012), x.size // 4)
    if fade_n > 2:
        t = np.linspace(0.0, math.pi, fade_n, dtype=np.float32)
        fade = 0.5 * (1.0 - np.cos(t))
        x[:fade_n] *= fade
        x[-fade_n:] *= fade[::-1]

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
