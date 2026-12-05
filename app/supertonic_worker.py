"""Synthesize speech in the isolated Supertonic environment."""
import sys
import wave
from pathlib import Path

import numpy as np
from supertonic import TTS


def main():
    model, voice, language, speed, source, destination = sys.argv[1:]
    engine = TTS(model="supertonic-3", model_dir=model, auto_download=False,
                 intra_op_num_threads=2, inter_op_num_threads=1)
    audio, duration = engine.synthesize(
        Path(source).read_text(encoding="utf-8"), lang=language,
        voice_style=engine.get_voice_style(voice), speed=float(speed),
    )
    frames = round(float(np.asarray(duration).flat[0]) * engine.sample_rate)
    samples = np.asarray(audio, dtype=np.float32).reshape(-1)[:frames]
    peak = float(np.max(np.abs(samples)))
    rms = float(np.sqrt(np.mean(samples * samples)))
    if not 0 < rms <= peak < float("inf"):
        raise ValueError("Supertonic produced invalid or silent audio")
    gain = min(0.11 / rms, 0.86 / peak)
    pcm = np.round(samples * (gain * 32767)).astype("<i2")
    with wave.open(destination, "wb") as output:
        output.setparams((1, 2, engine.sample_rate, 0, "NONE", "not compressed"))
        output.writeframes(pcm.tobytes())


if __name__ == "__main__":
    main()
