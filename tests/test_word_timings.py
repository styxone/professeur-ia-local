"""Tests for exact Edge Neural TTS WordBoundary alignment and technical word weighting."""
import re

from app import media, remote_tts


def test_align_edge_word_boundaries_md102_sentence():
    text = (
        "Dans le cours MD-102 (Microsoft 365 Endpoint), l'administrateur configure "
        "Microsoft Intune, Windows Autopilot et BitLocker : 3 étapes clés !"
    )
    # Real WordBoundary events captured from Microsoft Edge fr-FR-VivienneMultilingualNeural
    boundaries = [
        {"offset": 1060000, "duration": 2500000, "text": "Dans"},
        {"offset": 3690000, "duration": 1250000, "text": "le"},
        {"offset": 5080000, "duration": 2640000, "text": "cours"},
        {"offset": 7860000, "duration": 11530000, "text": "MD-102"},
        {"offset": 23000000, "duration": 8060000, "text": "Microsoft"},
        {"offset": 31190000, "duration": 10560000, "text": "365 "},
        {"offset": 41890000, "duration": 4860000, "text": "Endpoint"},
        {"offset": 50360000, "duration": 9860000, "text": "l'administrateur"},
        {"offset": 60360000, "duration": 5560000, "text": "configure"},
        {"offset": 66060000, "duration": 6800000, "text": "Microsoft"},
        {"offset": 73000000, "duration": 5280000, "text": "Intune"},
        {"offset": 82440000, "duration": 5140000, "text": "Windows"},
        {"offset": 87720000, "duration": 6250000, "text": "Autopilot"},
        {"offset": 94110000, "duration": 830000, "text": "et"},
        {"offset": 95080000, "duration": 8060000, "text": "BitLocker"},
        {"offset": 106190000, "duration": 6530000, "text": "3 étapes"},
        {"offset": 112860000, "duration": 3890000, "text": "clés"},
    ]
    words = re.findall(r"\S+", text)
    aligned = remote_tts.align_edge_word_boundaries(text, boundaries, wav_duration=12.648)

    assert len(aligned) == len(words)
    # Strictly monotonic start times
    for i in range(1, len(aligned)):
        assert aligned[i][0] >= aligned[i - 1][0], f"Non-monotonic at {i}: {aligned[i-1]} vs {aligned[i]}"
        assert aligned[i][1] > aligned[i][0]

    # Exact neural timestamps preserved on key words
    idx_md102 = words.index("MD-102")
    idx_configure = words.index("configure")
    idx_3 = words.index("3")
    idx_etapes = words.index("étapes")
    idx_cles = words.index("clés")

    assert aligned[idx_md102] == [0.786, 1.939]
    assert aligned[idx_configure] == [6.036, 6.592]
    assert aligned[idx_3][0] == 10.619
    assert aligned[idx_etapes][1] == 11.272
    assert aligned[idx_3][1] <= aligned[idx_etapes][0] + 0.002
    assert aligned[idx_cles] == [11.286, 11.675]


def test_align_edge_split_atoms_and_hyphen_weights():
    # Case where Edge splits an apostrophe or hyphen into two separate WordBoundary events
    text = "L'administrateur vérifie MD-102."
    boundaries = [
        {"offset": 1000000, "duration": 1000000, "text": "L"},
        {"offset": 2000000, "duration": 6000000, "text": "administrateur"},
        {"offset": 8200000, "duration": 4000000, "text": "vérifie"},
        {"offset": 12500000, "duration": 3000000, "text": "MD"},
        {"offset": 15600000, "duration": 5000000, "text": "102"},
    ]
    aligned = remote_tts.align_edge_word_boundaries(text, boundaries, wav_duration=2.5)
    assert aligned == [[0.1, 0.8], [0.82, 1.22], [1.25, 2.06]]

    # Technical hyphenated/slashed tokens get realistic multi-part weights in fallback engine
    assert media._fallback_word_weight("MD-102") > media._fallback_word_weight("cours") * 2.5
    assert media._fallback_word_weight("TCP/IP") > media._fallback_word_weight("dans") * 3.0
