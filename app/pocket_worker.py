"""Generate a mono WAV using the separately installed Pocket TTS runtime."""
import sys
import wave
from pathlib import Path

import torch
from pocket_tts import TTSModel


def main():
    torch.set_num_threads(2)
    text = Path(sys.argv[1]).read_text(encoding="utf-8")
    engine = TTSModel.load_model(language="french")
    voice = engine.get_state_for_audio_prompt("estelle")
    samples = engine.generate_audio(voice, text).cpu()
    peak = samples.abs().max().item()
    rms = samples.square().mean().sqrt().item()
    if not 0 < rms <= peak < float("inf"):
        raise ValueError("Pocket TTS produced invalid or silent audio")
    gain = min(0.11 / rms, 0.86 / peak)
    pcm = (samples * (gain * 32767)).round().short().numpy().astype("<i2")
    with wave.open(sys.argv[2], "wb") as output:
        output.setparams((1, 2, engine.sample_rate, 0, "NONE", "not compressed"))
        output.writeframes(pcm.tobytes())


if __name__ == "__main__":
    main()
