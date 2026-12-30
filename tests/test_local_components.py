"""Opt-in integration against real Ollama, installed Windows voice and local Whisper."""
import io
import os
import re
import time
import unicodedata
import wave

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from app import evaluation_agent
from app.main import app

client = TestClient(app, base_url="http://127.0.0.1")


def study_pdf():
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for title, lines in [
        ("Le système solaire", [
            "Le Soleil est une étoile. La Terre tourne autour du Soleil.",
            "La Terre effectue une révolution en environ 365 jours.",
            "La Terre effectue une rotation en environ 24 heures.",
            "La Lune est le satellite naturel de la Terre.",
        ]),
        ("Les planètes rocheuses", [
            "Mercure est la planète la plus proche du Soleil.",
            "Vénus est la deuxième planète à partir du Soleil.",
            "Mars est surnommée la planète rouge.",
            "Mercure, Vénus, la Terre et Mars sont des planètes rocheuses.",
        ]),
        ("Les planètes géantes", [
            "Jupiter est la plus grande planète du système solaire.",
            "Saturne est connue pour ses anneaux.",
            "Uranus et Neptune sont des géantes de glace.",
            "Neptune est la planète la plus éloignée du Soleil.",
        ]),
    ]:
        pdf.drawString(50, 785, title)
        for index, line in enumerate(lines):
            pdf.drawString(50, 755 - index * 24, line)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def first_answer(row):
    """A valid first answer for each question type of the evaluation agent."""
    kind = row.get("type") or "single"
    if kind == "short":
        return "Je ne sais pas"
    if kind == "multi":
        return [0]
    if kind == "order":
        return list(range(len(row["items"])))
    if kind == "match":
        return [0] * len(row["left"])
    return 0


def request(method, path, **kwargs):
    start = time.monotonic()
    response = client.request(method, path, **kwargs)
    print(f"{method} {path} -> {response.status_code} ({time.monotonic() - start:.2f} s)")
    assert response.is_success, response.text
    return response


@pytest.mark.skipif(not os.getenv("TEST_REAL_OLLAMA"), reason="Ollama model not enabled for this run")
def test_real_ollama_study():
    doc = request("POST", "/upload", files={"file": ("systeme.pdf", study_pdf())}).json()["id"]
    context = {"document_id": doc, "language": "fr"}
    if os.getenv("OLLAMA_EMBED_MODEL"):
        assert request("POST", f"/study/{doc}/index", json={}).json()["chunks"] == 3
    reply = request("POST", "/study/tutor", json={**context, "mode": "lesson",
                    "question": "Explique la rotation et la révolution de la Terre, avec la durée de chacun des deux mouvements.",
                    "pages": [1]}).json()
    print("Leçon:", reply["answer"])
    assert reply["sources"] == [1]
    assert re.search(r"24\s*(?:h|heure)", reply["answer"], re.I) and "365" in reply["answer"]
    # R8C-NEW-17: the lesson ends with a pending comprehension question, so a follow-up
    # question goes through the adaptive dialogue. Page 1 does not say which planet is
    # closest to the Sun; the real model answered "Vénus" or "la Terre" (12/12) and the
    # reply was published. A follow-up may only state what the course supports: here the
    # right answer is Mercure (page 2) or a plain "the passage does not say".
    followup = request("POST", "/study/tutor", json={**context, "mode": "next", "session": reply["session"],
                       "question": "Quelle est la planète la plus proche du Soleil ?", "pages": [1]}).json()
    print("Suite:", followup["answer"])
    answer = followup["answer"].lower()
    assert followup["session"] == reply["session"]
    assert "mercure" in answer or "ne permet pas de répondre" in answer
    assert not re.search(r"(?:vénus|venus|la terre)[^.?!]*plus proche du soleil|plus proche du soleil[^.?!]*(?:vénus|venus|la terre)", answer)


@pytest.mark.skipif(not os.getenv("TEST_REAL_OLLAMA"), reason="Ollama model not enabled for this run")
def test_real_ollama_activities():
    doc = request("POST", "/upload", files={"file": ("systeme.pdf", study_pdf())}).json()["id"]
    context = {"document_id": doc, "language": "fr"}
    quiz = request("POST", "/study/quizzes", json={**context, "count": 4}).json()
    assert all("answer" not in row for row in quiz["questions"])
    # Agent 5 mixes question types (21 Dec 2026): each one takes its own kind of answer.
    given = [first_answer(row) for row in quiz["questions"]]
    correction = request("POST", f"/study/{doc}/quizzes/{quiz['id']}/submit", json={"answers": given}).json()
    print("Corrigé:", correction["details"])
    assert correction["total"] == 4
    course = " ".join(" ".join(page.extract_text().split()) for page in PdfReader(io.BytesIO(study_pdf())).pages).lower()
    for item in correction["details"]:
        kind = item.get("type") or "single"
        assert item["explanation"].strip(), item
        if kind == "single":
            answer = item["options"][item["answer"]].lower()
            assert answer in item["explanation"].lower()
        else:
            answer = str(item.get("expected_text") or "").lower()
            assert answer, item
            if kind == "order":
                assert sorted(item["answer"]) == list(range(len(item["items"])))
            elif kind == "match":
                assert len(item["answer"]) == len(item["left"])
            elif kind == "short":
                assert answer.rstrip(" .") in course, item
        if re.search(r"(combien|durée|période).*rotation", item["question"].lower()):
            assert "24" in answer
        # The key, given back in the type's own form, is graded right.
        assert evaluation_agent.grade(item, item["answer"])[0] is True, item
    exam = request("POST", "/study/quizzes", json={**context, "count": 8, "exam": True}).json()
    assert len(exam["questions"]) == 8
    cards = request("POST", "/study/cards", json={**context, "count": 4}).json()
    assert len(cards) == 4
    podcast = request("POST", "/study/podcasts", json=context).json()
    assert 100 < len(podcast["script"]) <= 4000
    print("Podcast:", podcast["script"][:420])


def video_with_audio(wav):
    import av

    buffer = io.BytesIO()
    with av.open(io.BytesIO(wav)) as clip, av.open(buffer, "w", format="mp4") as movie:
        audio = movie.add_stream("aac", rate=24000)
        audio.layout = "mono"
        resampler = av.AudioResampler(format="fltp", layout="mono", rate=24000)
        video = movie.add_stream("mpeg4", rate=1)
        video.width, video.height = 160, 120
        video.pix_fmt = "yuv420p"
        for frame in clip.decode(audio=0):
            for converted in resampler.resample(frame):
                movie.mux(audio.encode(converted))
        for converted in resampler.resample(None):
            movie.mux(audio.encode(converted))
        movie.mux(audio.encode(None))
        for _ in range(3):
            frame = av.VideoFrame(160, 120, "yuv420p")
            for plane in frame.planes:
                plane.update(bytes(plane.buffer_size))
            movie.mux(video.encode(frame))
        movie.mux(video.encode(None))
    return buffer.getvalue()

@pytest.mark.skipif(not os.getenv("TEST_REAL_VOICE"), reason="Windows voice and cached Whisper not enabled")
def test_real_french_wav_and_whisper():
    data = request("POST", "/speech", json={"text": "La Terre tourne autour du Soleil.", "language": "fr"}).content
    with wave.open(io.BytesIO(data)) as recording:
        assert recording.getnframes() > recording.getframerate()
    result = request("POST", "/transcribe", files={"file": ("sample.wav", data)},
                     data={"language": "fr"}).json()
    print("Transcription Whisper:", result["text"])
    text = unicodedata.normalize("NFC", result["text"].lower())
    assert "terre" in text and "soleil" in text
    doc = request("POST", "/upload", files={"file": ("sample.wav", data)},
                  data={"language": "fr"}).json()["id"]
    source = request("GET", f"/documents/{doc}/pages/1").json()
    assert "soleil" in source["text"].lower()
    movie = request("POST", "/upload", files={"file": ("video.mp4", video_with_audio(data))},
                    data={"language": "fr"}).json()
    video_text = request("GET", f"/documents/{movie['id']}/pages/1").json()["text"].lower()
    assert "soleil" in video_text
    english = request("POST", "/speech", json={"text": "The Earth orbits the Sun.", "language": "en"}).content
    transcription = request("POST", "/transcribe", files={"file": ("english.wav", english)},
                            data={"language": "en"}).json()["text"].lower()
    assert "earth" in transcription and "sun" in transcription


@pytest.mark.skipif(not os.getenv("TEST_REAL_OCR"), reason="Tesseract not enabled")
def test_real_ocr():
    from PIL import Image, ImageDraw, ImageFont
    from reportlab.lib.utils import ImageReader

    scan = Image.new("RGB", (1100, 260), "white")
    font = ImageFont.truetype("arial.ttf", 52)
    ImageDraw.Draw(scan).text((30, 70), "La Terre tourne autour du Soleil.", font=font, fill="black")
    result = io.BytesIO()
    pdf = canvas.Canvas(result)
    pdf.drawImage(ImageReader(scan), 35, 500, 520, 120)
    pdf.save()
    doc = request("POST", "/upload", files={"file": ("scan.pdf", result.getvalue())}).json()["id"]
    page = request("GET", f"/documents/{doc}/pages/1").json()["text"].lower()
    print("OCR:", page)
    assert "terre" in page and "soleil" in page

