from fastapi.testclient import TestClient

from app import media, pocket_voice, supertonic_voice
from app.main import app


def test_optional_estelle_voice(monkeypatch):
    monkeypatch.setattr(supertonic_voice, "runtime", lambda: None)
    monkeypatch.setattr(media, "piper_voices", lambda: [])
    monkeypatch.setattr(media, "windows_speech", lambda *args: [])
    monkeypatch.setattr(pocket_voice, "runtime", lambda: None)
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/settings").json()["voices"] == []
        payload = {"voice": pocket_voice.ESTELLE, "text": "Bonjour."}
        assert client.post("/speech", json=payload).status_code == 503

        monkeypatch.setattr(pocket_voice, "runtime", lambda: ("python", "cache"))
        assert client.get("/settings").json()["voices"] == [
            {"name": pocket_voice.ESTELLE, "language": "fr-FR"}
        ]
        assert client.post("/speech", json={**payload, "language": "en"}).status_code == 503

        def render(language, text):
            assert (language, text) == ("fr", "Bonjour.")
            return b"test audio"

        monkeypatch.setattr(pocket_voice, "speak", render)
        result = client.post("/speech", json=payload)
        assert result.headers["content-type"] == "audio/wav"
        assert result.content == b"test audio"



def test_supertonic_two_voices_in_both_languages(monkeypatch, tmp_path):
    styles = tmp_path / "voice_styles"
    styles.mkdir()
    for voice in ("M2", "M4"):
        (styles / f"{voice}.json").touch()
    monkeypatch.setattr(supertonic_voice, "runtime", lambda: (None, None, tmp_path))

    with TestClient(app, base_url="http://localhost") as client:
        voices = client.get("/settings").json()["voices"]
        actual = {(row["name"], row["language"]) for row in voices if row["name"].startswith("Supertonic")}
        assert actual == {(f"Supertonic {v}", lang) for v in ("M2", "M4") for lang in ("fr-FR", "en-US")}

        calls = []
        def render(language, text, voice, rate):
            calls.append((language, text, voice, rate))
            return b"test audio"

        monkeypatch.setattr(supertonic_voice, "speak", render)
        for language in ("fr", "en"):
            for voice in ("Supertonic M2", "Supertonic M4"):
                response = client.post("/speech", json={"voice": voice, "language": language,
                                                        "text": "Test.", "rate": 0.9})
                assert response.status_code == 200
                assert response.content == b"test audio"
                assert calls[-1] == (language, "Test.", voice, 0.9)


def test_piper_french_it_lexicon_and_pace():
    spoken = media.prepare_french_tts(
        "Dans le cours MD-102, Microsoft Intune protège les Endpoints Windows dans le Cloud avec Autopilot, Defender et PowerShell."
    )
    assert "Inntioune" in spoken
    assert "Claoude" in spoken
    assert "Ouine-doze" in spoken
    assert "Autopaïlote" in spoken
    assert "Défènndeur" in spoken
    assert "Paoueur-chèle" in spoken
    assert "Ènne-poïntes" in spoken
    assert "M D 102" in spoken
    assert media.PIPER_PACE["Piper Siwis"] >= 1.15
