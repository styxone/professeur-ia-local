"""Tests for studio PCM audio cleaner."""
import io
import math
import struct
import wave

from app import audio_clean


def _make_wav(samples_f32, sr=22050):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        pcm = b"".join(struct.pack("<h", max(-32767, min(32767, int(s * 32767)))) for s in samples_f32)
        wf.writeframes(pcm)
    return buf.getvalue()


def test_clean_wav_removes_dc_and_preserves_valid_header():
    sr = 22050
    # 0.25s sine wave with DC offset + loud peak
    samples = [0.18 + 0.95 * math.sin(2 * math.pi * 440 * i / sr) for i in range(sr // 4)]
    raw = _make_wav(samples, sr)
    cleaned = audio_clean.clean_wav_bytes(raw, neural_local=True)
    assert cleaned[:4] == b"RIFF"
    with wave.open(io.BytesIO(cleaned), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == sr
        assert wf.getnframes() == len(samples)
        frames = wf.readframes(wf.getnframes())
    vals = struct.unpack(f"<{len(samples)}h", frames)
    # Start & end faded smoothly to ~0 (zero pop/click)
    assert abs(vals[0]) < 10
    assert abs(vals[-1]) < 10
    # No hard clipping at +/-32767
    assert max(abs(v) for v in vals) < 32600
