"""Regression checks for chapter preparation and the whiteboard quiz."""
import io
import os
import socket
import threading
import time

import pytest
import uvicorn

from app import main
from reportlab.pdfgen import canvas


@pytest.mark.skipif(os.getenv("PROFESSEUR_REAL_CHAPTER_TEST") != "1", reason="Requires local Ollama and Edge")
def test_real_chapter_prepares_quiz_and_grades_it_on_board():
    from playwright.sync_api import expect, sync_playwright

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(main.app, log_level="error", proxy_headers=False))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            with sync_playwright() as driver:
                browser = driver.chromium.launch(channel="msedge")
                page = browser.new_page(base_url=origin)
                page.add_init_script("localStorage.setItem('professeur::readingEngine', 'local')")
                page.goto("/")
                headers = {"X-Study-Profile": page.evaluate("() => selection()")}
                source = io.BytesIO()
                pdf = canvas.Canvas(source)
                lines = (
                    "Les machines virtuelles Azure exécutent des applications.",
                    "Un réseau virtuel Azure isole les ressources du réseau public.",
                    "Un groupe de ressources réunit les éléments d'un projet.",
                    "Azure Monitor collecte des métriques et détecte les incidents.",
                    "Une adresse publique permet les connexions depuis Internet.",
                )
                for index, line in enumerate(lines):
                    pdf.drawString(60, 750 - 30 * index, line)
                from PIL import Image
                from reportlab.lib.utils import ImageReader
                import random

                visual = Image.frombytes("RGB", (100, 100), random.Random(2).randbytes(30000))
                pdf.drawImage(ImageReader(visual), 60, 430, width=100, height=100)
                pdf.drawString(60, 542, "Figure 1 Architecture Azure")
                for index, row in enumerate((
                    ("Composant", "Nombre", "Usage"),
                    ("Serveurs", "12", "Calcul"),
                    ("Routeurs", "3", "Réseau"),
                )):
                    for column, value in enumerate(row):
                        pdf.drawString(60 + 150 * column, 380 - index * 24, value)
                pdf.save()
                doc = page.request.post("/upload", headers=headers, multipart={
                    "file": {"name": "cours.pdf", "mimeType": "application/pdf", "buffer": source.getvalue()}
                })
                assert doc.ok, doc.text()
                doc_id = doc.json()["id"]
                prepared = page.request.post(f"/documents/{doc_id}/prepare", headers=headers,
                                             timeout=180000, data={"language": "fr"})
                assert prepared.ok, prepared.text()
                manifest = prepared.json()
                assert len(manifest["figures"]) == 1
                assert manifest["tables"] == [{"page": 1, "rows": [
                    ["Composant", "Nombre", "Usage"],
                    ["Serveurs", "12", "Calcul"],
                    ["Routeurs", "3", "Réseau"],
                ]}]
                page.evaluate("""({doc, figures, tables}) => {
                    state.doc = doc;
                    showPanel("interactiveBoard");
                    renderBoardSourceFigures({sourceFigures: figures}, {start: 1, end: 1});
                    renderBoardSourceTables({sourceTables: tables}, {start: 1, end: 1});
                }""", {"doc": doc_id, "figures": manifest["figures"], "tables": manifest["tables"]})
                tables = page.locator("#boardSourceTables")
                tables.locator(":scope > summary").click()
                expect(tables.locator("tbody tr").first).to_have_text("Serveurs12Calcul")
                expect(tables.locator("th").nth(1)).to_have_text("Nombre")
                figures = page.locator("#boardSourceFigures")
                figures.locator(":scope > summary").click()
                with page.expect_response(lambda response: response.url.endswith("/figures/0")) as image:
                    figures.locator("details summary").click()
                assert image.value.ok
                expect(figures.locator("img")).to_be_visible()
                page.wait_for_function("() => document.querySelector('#boardSourceFigures img').naturalWidth > 0")
                figure_screenshot = os.getenv("PROFESSEUR_FIGURE_SCREENSHOT")
                if figure_screenshot:
                    page.screenshot(path=figure_screenshot)
                if os.getenv("PROFESSEUR_REAL_FIGURE_VOICE") == "1":
                    assert manifest["figures"][0]["caption"].startswith("Figure 1"), manifest["figures"]
                    speech_voices = []
                    page.on("response", lambda response: speech_voices.append(response.header_value("x-speech-voice"))
                            if response.url.endswith("/speech") and response.ok else None)
                    page.evaluate("""({figures}) => {
                        const player = document.getElementById("player");
                        player.addEventListener("playing", () => { player.playbackRate = 2; });
                        window.figurePlayback = null;
                        void playBoardLesson({title: "Architecture Azure", language: "fr", sourceFigures: figures,
                            answer: "Nous allons examiner cette architecture. La figure 1 montre les composants du cours Azure et leur organisation dans le support."
                        }, 1).then(value => { window.figurePlayback = value; });
                    }""", {"figures": manifest["figures"]})
                    frame = page.locator("#boardNarrationFigure")
                    expect(frame).to_be_visible(timeout=45000)
                    expect(frame.locator("figcaption")).to_contain_text("Figure 1")
                    page.wait_for_function("() => document.querySelector('#boardNarrationFigure img').naturalWidth > 0")
                    screenshot = os.getenv("PROFESSEUR_NARRATION_FIGURE_SCREENSHOT")
                    if screenshot:
                        page.screenshot(path=screenshot)
                    page.wait_for_function("() => window.figurePlayback !== null")
                    assert page.evaluate("window.figurePlayback")
                    assert any("piper" in (voice or "").lower() or "siwis" in (voice or "").lower()
                               for voice in speech_voices), speech_voices
                    expect(frame).to_be_hidden()
                lesson = page.request.post("/study/tutor", timeout=180000, headers=headers, data={
                    "document_id": doc_id,
                    "mode": "lesson",
                    "language": "fr",
                    "question": "Explique les fonctions Azure décrites sur la page de ce cours.",
                    "chapter": {"start": 1, "end": 1},
                    "prepare_quiz": True,
                    "prepared_source_id": manifest["id"],
                })
                assert lesson.ok, lesson.text()
                reply = lesson.json()
                assert reply["answer"].strip()
                quiz_id = reply["prepared_quiz_id"]
                dashboard = page.request.get(f"/study/{doc_id}", headers=headers).json()
                quiz = next(quiz for quiz in dashboard["quizzes"] if quiz["id"] == quiz_id)
                assert len(quiz["questions"]) >= 2
                assert all("answer" not in question for question in quiz["questions"])
                page.evaluate("""({doc, quiz, dashboard}) => {
                    state.doc = doc;
                    state.data = dashboard;
                    state.quiz = quiz.id;
                    showChapterQuizOnBoard(quiz, "Azure");
                }""", {"doc": doc_id, "quiz": quiz, "dashboard": dashboard})
                mount = page.locator("#boardQuizMount")
                expect(mount.locator("fieldset:visible")).to_have_count(1)
                expect(page.locator("#readerQuizDock")).to_be_hidden()
                for index in range(len(quiz["questions"])):
                    mount.locator("fieldset:visible input").first.check()
                    if index < len(quiz["questions"]) - 1:
                        mount.get_by_role("button", name="Suivant").click()
                mount.get_by_role("button", name="Précédent").click()
                expect(mount.locator("fieldset:visible input").first).to_be_checked()
                mount.get_by_role("button", name="Suivant").click()
                with page.expect_response(lambda response: response.url.endswith("/submit")) as submitted:
                    mount.locator("#submitQuiz").click()
                assert submitted.value.ok, submitted.value.text()
                expect(mount.locator(".quiz-score-banner")).to_be_visible()
                expect(mount.locator(".quiz-result-card")).to_have_count(len(quiz["questions"]))
                screenshot = os.getenv("PROFESSEUR_QUIZ_SCREENSHOT")
                if screenshot:
                    page.screenshot(path=screenshot)
                browser.close()
        finally:
            server.should_exit = True
            worker.join(timeout=5)

def test_preparation_propagates_context_and_defers_unavailable_quiz():
    from contextvars import ContextVar

    from fastapi import HTTPException
    from app.course_preparation import prepare_chapter

    request_profile = ContextVar("test_profile")
    token = request_profile.set("chapter-owner")
    try:
        def unavailable_evaluation():
            assert request_profile.get() == "chapter-owner"
            raise HTTPException(502, "Unavailable")

        answer, quiz = prepare_chapter(request_profile.get, unavailable_evaluation)
        assert answer == "chapter-owner"
        assert quiz is None
    finally:
        request_profile.reset(token)


def test_preparation_records_each_model_call_under_its_stage():
    from app import course_preparation
    from app.course_preparation import prepare_chapter

    def explain():
        course_preparation.record_model_call(model="qwen2.5:1.5b", ms=1200, load_ms=400,
                                             prompt_eval_ms=500, eval_ms=300,
                                             prompt_tokens=900, answer_tokens=120)
        return "Leçon"

    def assess():
        course_preparation.record_model_call(model="qwen2.5:1.5b", ms=2100)
        course_preparation.record_model_call(model="qwen2.5:1.5b", ms=1900)
        return {"questions": []}

    timings = {}
    answer, quiz = prepare_chapter(explain, assess, timings=timings)
    assert answer == "Leçon"
    assert quiz == {"questions": []}
    assert timings["pedagogy_calls"] == [{"model": "qwen2.5:1.5b", "ms": 1200, "load_ms": 400,
                                          "prompt_eval_ms": 500, "eval_ms": 300,
                                          "prompt_tokens": 900, "answer_tokens": 120}]
    assert [call["ms"] for call in timings["evaluation_calls"]] == [2100, 1900]
    # Hors d'une étape mesurée, l'appel n'est rattaché à rien et ne lève pas.
    course_preparation.record_model_call(model="qwen2.5:1.5b", ms=50)


def test_quiz_asks_for_a_budget_sized_to_the_requested_items(monkeypatch):
    import json as jsonlib

    from fastapi.testclient import TestClient
    from app import core, main, model

    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])
    budgets = []

    def fake_call(url, payload, token=None, timeout=120):
        budgets.append(payload["options"]["num_predict"])
        item = {"question": "Quelle forme d'energie la batterie stocke-t-elle ?",
                "correct_answer": "chimique", "distractors": ["solide", "liquide"],
                "explanation": "La page indique une forme chimique : chimique.", "page": 1}
        return {"response": jsonlib.dumps({"items": [
            item, {**item, "question": "Sous quelle forme est stockee l'energie ?"},
            {**item, "question": "Quel type de stockage decrit la page ?"}]})}

    monkeypatch.setattr(model, "call", fake_call)
    doc = core.save_extracted("Cours", ["La batterie stocke l'energie sous forme chimique."], [])
    with TestClient(main.app, base_url="http://localhost") as client:
        response = client.post("/study/quizzes",
                               json={"document_id": doc["id"], "language": "fr", "count": 3})
    assert response.status_code == 200, response.text
    assert budgets == [1200]
    assert response.json()["origin"] == {"model": 3, "extractive": 0, "model_name": "llama3.2:3b"}


def test_quiz_reports_extractive_questions_when_model_rows_are_rejected(monkeypatch):
    import json as jsonlib

    from fastapi.testclient import TestClient
    from app import core, main, model

    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])

    def fake_call(url, payload, token=None, timeout=120):
        return {"response": jsonlib.dumps({"items": [
            {"question": "Que stocke la batterie ?", "correct_answer": "antigravite",
             "distractors": ["solide", "liquide"],
             "explanation": "Le support indique antigravite.", "page": 1},
            {"question": "Quelle conversion assure l'onduleur ?", "correct_answer": "antigravite",
             "distractors": ["solide", "liquide"],
             "explanation": "Le support indique antigravite.", "page": 1},
        ]})}

    monkeypatch.setattr(model, "call", fake_call)
    doc = core.save_extracted("Cours", [
        "La batterie stocke l'energie sous forme chimique.",
        "L'onduleur transforme le courant continu en alternatif.",
        "Les panneaux solaires produisent de l'electricite avec la lumiere.",
    ], [])
    with TestClient(main.app, base_url="http://localhost") as client:
        response = client.post("/study/quizzes",
                               json={"document_id": doc["id"], "language": "fr", "count": 2})
    assert response.status_code == 200, response.text
    assert response.json()["origin"] == {"model": 0, "extractive": 2, "model_name": "llama3.2:3b"}


def test_quiz_accepts_an_answer_carried_by_the_page_words(monkeypatch):
    import json as jsonlib

    from fastapi.testclient import TestClient
    from app import core, main, model

    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])

    def fake_call(url, payload, token=None, timeout=120):
        return {"response": jsonlib.dumps({"items": [
            {"question": "Quelle forme d'energie la batterie stocke-t-elle ?",
             "correct_answer": "stockage chimique", "distractors": ["stockage solide", "stockage liquide"],
             "explanation": "La page decrit un stockage chimique de l'energie.", "page": 1},
            {"question": "Sous quelle forme l'energie est-elle gardee ?",
             "correct_answer": "stockage chimique", "distractors": ["stockage solide", "stockage liquide"],
             "explanation": "La page decrit un stockage chimique de l'energie.", "page": 1},
        ]})}

    monkeypatch.setattr(model, "call", fake_call)
    doc = core.save_extracted("Cours", ["La batterie stocke l'energie sous forme chimique."], [])
    with TestClient(main.app, base_url="http://localhost") as client:
        response = client.post("/study/quizzes",
                               json={"document_id": doc["id"], "language": "fr", "count": 2})
    assert response.status_code == 200, response.text
    # « chimique » figure dans la page, la réponse reste ancrée même sans recopie exacte.
    assert response.json()["origin"] == {"model": 2, "extractive": 0, "model_name": "llama3.2:3b"}


def test_quiz_can_use_its_own_model_and_reports_it(monkeypatch):
    import json as jsonlib

    from fastapi.testclient import TestClient
    from app import core, main, model

    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b", "gemma3:4b"])
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.2:3b")
    monkeypatch.setenv("PROFESSEUR_QUIZ_MODEL", "gemma3:4b")
    seen = []

    def fake_generate_json(prompt, schema):
        seen.append(model.model_choice.get())
        amount = schema["properties"]["items"]["maxItems"]
        return jsonlib.dumps({"items": [{
            "question": f"Quelle forme d'energie ({index}) ?", "correct_answer": "chimique",
            "distractors": ["solide", "liquide"],
            "explanation": "La page indique un stockage chimique, donc chimique.", "page": 1}
            for index in range(amount)]})

    monkeypatch.setattr(core, "generate_json", fake_generate_json)
    doc = core.save_extracted("Cours", ["La batterie stocke l'energie sous forme chimique."], [])
    with TestClient(main.app, base_url="http://localhost") as client:
        response = client.post("/study/quizzes",
                               json={"document_id": doc["id"], "language": "fr", "count": 2})
    assert response.status_code == 200, response.text
    assert seen and set(seen) == {"gemma3:4b"}
    assert response.json()["origin"] == {"model": 2, "extractive": 0, "model_name": "gemma3:4b"}
    assert model.model_choice.get() == ""


def test_chapter_narration_starts_before_the_quiz_and_reuses_one_quiz(monkeypatch):
    import json as jsonlib

    from fastapi.testclient import TestClient
    from app import core, main, model

    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])
    json_schemas = []

    def fake_generate(prompt):
        return "La batterie stocke l'energie sous forme chimique et la restitue."

    def fake_generate_json(prompt, schema):
        json_schemas.append(schema)
        if "kind" in schema.get("properties", {}):
            return jsonlib.dumps({"kind": "diagram", "title": "Batterie", "page": 1, "items": [
                {"label": "Chimique", "detail": "Stockage de l'energie"},
                {"label": "Electrique", "detail": "Restitution au circuit"}]})
        amount = schema["properties"]["items"]["maxItems"]
        return jsonlib.dumps({"items": [{
            "question": f"Question {index} sur le stockage de la batterie ?",
            "correct_answer": "chimique", "distractors": ["solide", "liquide"],
            "explanation": "La page indique un stockage chimique, donc chimique.", "page": 1}
            for index in range(amount)]})

    monkeypatch.setattr(core, "generate", fake_generate)
    monkeypatch.setattr(core, "generate_json", fake_generate_json)
    doc = core.save_extracted("Cours", ["La batterie stocke l'energie sous forme chimique."], [])
    request = {"document_id": doc["id"], "language": "fr", "level": "beginner", "mode": "lesson",
               "source_mode": "source", "chapter": {"start": 1, "end": 1},
               "prepared_source_id": "0" * 31 + "1", "question": "Explique uniquement ce chapitre."}

    def quiz_schemas():
        return [schema for schema in json_schemas if "kind" not in schema.get("properties", {})]

    with TestClient(main.app, base_url="http://localhost") as client:
        narration = client.post("/study/tutor", json={**request, "prepare_only": True, "prepare_quiz": False})
        assert narration.status_code == 200, narration.text
        first = narration.json()
        assert first["quiz_ready"] is False
        assert first["prepared_lesson_id"]
        assert quiz_schemas() == []

        quiz = client.post("/study/tutor", json={**request, "prepare_only": True, "prepare_quiz": True,
                                                 "prepared_lesson_id": first["prepared_lesson_id"]})
        assert quiz.status_code == 200, quiz.text
        assert quiz.json()["quiz_ready"] is True
        assert quiz.json()["prepared_quiz_id"]
        assert len(quiz_schemas()) == 1

        delivery = client.post("/study/tutor", json={**request, "prepare_quiz": True,
                                                     "prepared_lesson_id": first["prepared_lesson_id"]})
        assert delivery.status_code == 200, delivery.text
        assert delivery.json()["prepared_quiz_id"] == quiz.json()["prepared_quiz_id"]

        dashboard = client.get(f"/study/{doc['id']}").json()
        assert len(dashboard["quizzes"]) == 1

@pytest.mark.skipif(os.getenv("PROFESSEUR_REAL_CHAPTER_TEST") != "1", reason="Requires local Ollama")
def test_english_pdf_prepares_french_text_for_each_page():
    from fastapi.testclient import TestClient
    from app import core, course_source
    from PIL import Image
    from reportlab.lib.utils import ImageReader
    import random

    client = TestClient(main.app, base_url="http://127.0.0.1")
    source = io.BytesIO()
    pdf = canvas.Canvas(source)
    pdf.drawString(50, 750, "Water enters the cooling tower through a pipe and cools when it evaporates.")
    pdf.drawString(50, 720, "Figure 1 Cooling tower")
    image = Image.frombytes("RGB", (100, 100), random.Random(1).randbytes(30000))
    pdf.drawImage(ImageReader(image), 50, 610, width=100, height=100)
    pdf.showPage()
    pdf.drawString(50, 750, "The pump moves 12 liters of water per minute from the tank to the cooling tower.")
    pdf.save()
    imported = client.post("/upload", files={"file": ("cooling.pdf", source.getvalue(), "application/pdf")})
    assert imported.status_code == 200, imported.text
    doc_id = imported.json()["id"]
    chunks = core.document_or_404(doc_id)["chunks"]
    translated, status = course_source.prepare_source(chunks, "fr")
    assert status["source_language"] == "en"
    assert status["translated_chunks"] == len(chunks), status
    assert not status["untranslated_pages"]
    assert [chunk["page"] for chunk in translated] == [1, 2]
    assert all("eau" in chunk["text"].casefold() for chunk in translated), translated
    assert "12" in translated[1]["text"]

    prepared = client.post(f"/documents/{doc_id}/prepare", json={"language": "fr"})
    assert prepared.status_code == 200, prepared.text
    manifest = prepared.json()
    assert manifest["id"] and manifest["pages"] == 2
    assert manifest["translated_chunks"] == len(chunks)
    assert manifest["figures"][0]["page"] == 1
    figure = client.get(f"/documents/{doc_id}/figures/0")
    assert figure.status_code == 200 and figure.content.startswith(b"\x89PNG")
    with course_source._cache_lock:
        course_source._cache.clear()
    second = client.post(f"/documents/{doc_id}/prepare", json={"language": "fr"}).json()
    assert second["cached"] and second["id"] == manifest["id"]
    lesson = client.post("/study/tutor", json={
        "document_id": doc_id,
        "mode": "lesson",
        "language": "fr",
        "question": "Explique en français comment l’eau circule et refroidit.",
        "chapter": {"start": 1, "end": 2},
        "prepare_quiz": True,
        "prepared_source_id": manifest["id"],
    })
    assert lesson.status_code == 200, lesson.text
    reply = lesson.json()
    assert reply["source_preparation"] == {**status, "prepared_document": True, "figures": manifest["figures"]}
    assert reply["sources"] == [1, 2]
    assert "eau" in reply["answer"].casefold()


def test_translation_keeps_the_page_and_never_sends_to_remote(monkeypatch):
    from app import core, course_source, model

    monkeypatch.setattr(model, "_default_local_model", lambda: "local-test")
    calls = []

    def translate(prompt, schema):
        assert not model.remote_consent.get()
        calls.append(prompt)
        return '{"translation":"Le réseau transporte 12 messages vers les appareils."}'

    monkeypatch.setattr(core, "generate_json", translate)
    consent = model.remote_consent.set(True)
    try:
        chunks = [{"page": 6, "text": "The network is used to carry 12 messages to the devices."}]
        output, status = course_source.prepare_source(chunks, "fr", "en")
        assert model.remote_consent.get()
        assert output[0]["page"] == 6
        assert status["translated_chunks"] == 1
        again, _ = course_source.prepare_source(chunks, "fr", "en")
        assert again == output
        assert len(calls) == 1
    finally:
        model.remote_consent.reset(consent)


@pytest.mark.skipif(os.getenv("PROFESSEUR_REAL_CHAPTER_TEST") != "1", reason="Requires local Ollama")
def test_prepared_table_translation_keeps_each_number_in_its_cell():
    from app import course_source

    table = {"page": 4, "rows": [
        ["Device", "Count", "Role"],
        ["Servers", "12", "Computing"],
        ["Routers", "3", "Networking"],
    ]}
    translated, failures = course_source._prepare_tables([table], "en", "fr")
    assert not failures, translated
    result, = translated
    assert result["page"] == 4
    assert result["rows"][1][1] == "12" and result["rows"][2][1] == "3"
    assert "serveur" in result["rows"][1][0].casefold()
    assert "routeur" in result["rows"][2][0].casefold()

def test_partial_table_snapshot_keeps_original_rows_available(monkeypatch):
    from app import course_source, model
    from fastapi.testclient import TestClient
    from test_app import make_pdf

    monkeypatch.setattr(model, "_default_local_model", lambda: "local-test")
    table = {"page": 2, "rows": [["Name", "Count"], ["A", "12"], ["B", "3"]]}
    monkeypatch.setattr(course_source.course_tables, "extract_tables", lambda _document_id: [table])
    original = [{"page": 2, "text": "The original text"}, {"page": 3, "text": "The last page"}]

    def source_result(chunks, target, source):
        status = {"source_language": "en", "target_language": "fr", "source_chunks": len(chunks),
                  "translated_chunks": 0, "untranslated_pages": [chunk["page"] for chunk in chunks]}
        return chunks, status

    monkeypatch.setattr(course_source, "prepare_source", source_result)
    response = TestClient(main.app, base_url="http://127.0.0.1").post(
        "/upload", files={"file": ("course.pdf", make_pdf(), "application/pdf")})
    response.raise_for_status()
    doc_id = response.json()["id"]
    first = course_source.prepare_document(doc_id, original, "fr")
    assert first["id"] and first["untranslated_pages"] == [2, 3]
    assert not course_source.prepare_document(doc_id, original, "fr")["cached"]
    chunks, status = course_source.prepared_chapter(doc_id, first["id"], "fr", 2, 2, original[:1])
    assert status["untranslated_pages"] == [2]
    assert chunks[-1] == {"page": 2, "source_kind": "table", "text": "Name | Count\nA | 12\nB | 3"}

@pytest.mark.skipif(os.getenv("PROFESSEUR_REAL_FIGURE_VOICE") != "1", reason="Requires local Piper and Edge")
def test_board_resumes_current_spoken_step_with_real_voice():
    from playwright.sync_api import sync_playwright

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(main.app, log_level="error", proxy_headers=False))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            with sync_playwright() as driver:
                browser = driver.chromium.launch(channel="msedge")
                page = browser.new_page(base_url=origin)
                page.add_init_script("localStorage.setItem('professeur::readingEngine', 'local')")
                voices = []
                page.on("response", lambda response: voices.append(response.header_value("x-speech-voice"))
                        if response.url.endswith("/speech") and response.ok else None)
                page.goto("/")
                page.wait_for_function("() => state.settings && !state.busy && !document.getElementById('documents').disabled")
                page.evaluate(r"""() => {
                    state.doc = "checkpoint-fixture";
                    const panel = document.getElementById("interactiveBoard");
                    const player = document.getElementById("player");
                    player.addEventListener("playing", () => { player.playbackRate = 3; });
                    window.resumeClips = [];
                    window.resumeFinished = false;
                    panel.addEventListener("board-narration-clip", ({detail}) => {
                        if (window.interruptedCheckpoint) { window.resumeClips.push(detail); return; }
                        if (detail.step !== 1 || activeBoardCheckpoint?.scene !== 1) return;
                        queueMicrotask(() => {
                            window.interruptedCheckpoint = {...activeBoardCheckpoint};
                            window.interruptedClip = detail.text;
                            stopSpeaking();
                            const sequence = ++activeLessonSeq;
                            void resumeInterruptedLesson(
                                {boardCheckpoint: window.interruptedCheckpoint, remainingText: ""}, sequence
                            ).then(() => { window.resumeFinished = true; });
                        });
                    });
                    void playBoardLesson({title: "Cycle de l’eau", language: "fr", answer:
                        "**Chaleur** Le soleil réchauffe l’eau de surface.\n\n" +
                        "La température peut augmenter au cours de la journée.\n\n" +
                        "**Évaporation** L’eau liquide devient de la vapeur.\n\n" +
                        "La vapeur d’eau quitte la surface et monte dans l’air."
                    }, 1);
                }""")
                page.wait_for_function("() => window.resumeFinished === true", timeout=75000)
                checkpoint = page.evaluate("window.interruptedCheckpoint")
                clips = page.evaluate("window.resumeClips")
                assert (checkpoint["scene"], checkpoint["step"]) == (1, 1)
                assert clips[0]["text"] == page.evaluate("window.interruptedClip")
                assert clips[0]["step"] == 1
                assert page.evaluate("savedBoardLesson()") is None
                assert any("piper" in (voice or "").lower() or "siwis" in (voice or "").lower()
                           for voice in voices), voices
                browser.close()
        finally:
            server.should_exit = True
            worker.join(timeout=5)

@pytest.mark.skipif(os.getenv("PROFESSEUR_REAL_MIC_TEST") != "1", reason="Requires Piper, Whisper, Ollama and Edge")
def test_microphone_question_is_explained_then_lesson_resumes(tmp_path):
    from playwright.sync_api import sync_playwright
    from test_app import make_pdf

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(main.app, log_level="error", proxy_headers=False))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            with sync_playwright() as driver:
                request = driver.request.new_context(base_url=origin)
                sample = request.post("/speech", data={
                    "text": "Quel est le rôle du cloud dans Azure ?", "language": "fr", "engine": "local"
                })
                assert sample.ok and sample.body().startswith(b"RIFF")
                wav = tmp_path / "question.wav"
                wav.write_bytes(sample.body())
                browser = driver.chromium.launch(channel="msedge", args=[
                    "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
                    f"--use-file-for-fake-audio-capture={wav}",
                ])
                page = browser.new_page(base_url=origin, permissions=["microphone"])
                page.add_init_script("localStorage.setItem('professeur::readingEngine', 'local')")
                page.goto("/")
                headers = {"X-Study-Profile": page.evaluate("() => selection()")}
                uploaded = page.request.post("/upload", headers=headers, multipart={
                    "file": {"name": "azure.pdf", "mimeType": "application/pdf", "buffer": make_pdf()}
                })
                assert uploaded.ok, uploaded.text()
                observed = []
                page.on("response", lambda response: observed.append(response)
                        if response.url.endswith(("/transcribe", "/study/tutor")) else None)
                page.evaluate(r"""doc => {
                    state.doc = doc;
                    const panel = document.getElementById("interactiveBoard");
                    const player = document.getElementById("player");
                    player.addEventListener("playing", () => { player.playbackRate = 3; });
                    window.micTest = {triggered: false, answerHeard: false, resumed: false};
                    panel.addEventListener("board-narration-clip", ({detail}) => {
                        const title = ProfesseurBoard.getScene().title;
                        if (window.micTest.triggered && !activeBoardCheckpoint && title !== "Cloud Azure") {
                            window.micTest.answerHeard = true;
                        }
                        if (window.micTest.answerHeard && title === "Cloud Azure" && detail.step === 1) {
                            window.micTest.resumed = true;
                        }
                        if (window.micTest.triggered || detail.step !== 1) return;
                        window.micTest.triggered = true;
                        queueMicrotask(async () => {
                            await startAvatarMicRecording();
                            if (avatarMicState?.recorder?.state === "recording") {
                                setTimeout(() => stopAvatarMicRecording(), 2900);
                            }
                        });
                    });
                    void playBoardLesson({title: "Cloud Azure", language: "fr", answer:
                        "Azure est une plateforme informatique dans le cloud. " +
                        "Les ressources informatiques sont accessibles à distance. " +
                        "Les applications utilisent ces ressources lorsque nécessaire."
                    }, 1);
                }""", uploaded.json()["id"])
                try:
                    page.wait_for_function("() => window.micTest.resumed", timeout=150000)
                except Exception:
                    print(page.evaluate("() => window.micTest"),
                          [(response.url.rsplit("/", 1)[-1], response.status) for response in observed])
                    raise
                transcript = next(response for response in observed if response.url.endswith("/transcribe"))
                tutor = next(response for response in observed if response.url.endswith("/study/tutor"))
                assert transcript.ok and "azure" in transcript.json()["text"].casefold(), transcript.text()
                assert tutor.ok, tutor.text()
                assert page.evaluate("window.micTest.answerHeard")
                browser.close()
        finally:
            server.should_exit = True
            worker.join(timeout=5)

@pytest.mark.skipif(os.getenv("PROFESSEUR_REAL_PROGRAMME_TEST") != "1", reason="Requires Ollama, Piper and Edge")
def test_course_starts_on_first_narration_then_prepares_quizzes_in_background():
    import json
    from pathlib import Path
    from time import perf_counter

    from playwright.sync_api import expect, sync_playwright

    source = io.BytesIO()
    pdf = canvas.Canvas(source)
    for index, (title, lines) in enumerate((
        ("Energie", ("La batterie stocke l'energie sous forme chimique.",
                     "L'onduleur transforme le courant continu en courant alternatif.",
                     "Les panneaux solaires produisent de l'electricite avec la lumiere.")),
        ("Mesures", ("Un voltmetre mesure la tension aux bornes du circuit.",
                     "Le courant circule dans le conducteur du circuit ferme.",
                     "La puissance augmente quand la tension et le courant augmentent.")),
    )):
        key = f"section-{index}"
        pdf.bookmarkPage(key)
        pdf.addOutlineEntry(title, key)
        for row, line in enumerate(lines):
            pdf.drawString(60, 750 - 25 * row, line)
        pdf.showPage()
    pdf.save()

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(main.app, log_level="error", proxy_headers=False))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            with sync_playwright() as driver:
                browser = driver.chromium.launch(channel="msedge")
                page = browser.new_page(base_url=origin)
                page.add_init_script("localStorage.setItem('professeur::readingEngine', 'local')")
                page.goto("/")
                headers = {"X-Study-Profile": page.evaluate("() => selection()")}
                uploaded = page.request.post("/upload", headers=headers, multipart={
                    "file": {"name": "energie.pdf", "mimeType": "application/pdf", "buffer": source.getvalue()}
                })
                assert uploaded.ok, uploaded.text()
                doc = uploaded.json()["id"]
                chapters = page.request.get(f"/documents/{doc}/chapters", headers=headers).json()
                assert len(chapters) == 2, chapters
                page.reload()
                page.locator("#documents").select_option(doc)
                expect(page.locator("#pageNumber")).to_have_value("1")
                lesson_requests = []
                document_timings = []
                audible = []
                quiz_requests = []
                def observe(response):
                    if response.url.endswith("/prepare") and response.ok:
                        document_timings.append(response.json()["timings_ms"])
                    if response.url.endswith("/study/quizzes"):
                        quiz_requests.append(round(1000 * (perf_counter() - started)))
                    if response.url.endswith("/study/tutor"):
                        lesson_requests.append((response.request.post_data_json, response.json(),
                                                round(1000 * (perf_counter() - started))))
                    if response.url.endswith("/speech") and response.ok:
                        audible.append((len(lesson_requests), response.header_value("x-speech-voice"),
                                        round(1000 * (perf_counter() - started))))

                page.on("response", observe)
                started = perf_counter()
                page.locator("#readerStartLesson").click()
                expect(page.locator("#boardPreparation")).to_be_visible()
                expect(page.locator("#cancelCoursePreparation")).to_be_visible()
                page.wait_for_function("() => document.fullscreenElement?.id === 'interactiveBoard'")
                expect(page.locator("#boardAvatarMount #avatarMicBtn")).to_be_in_viewport(ratio=1)
                screenshot = os.getenv("PROFESSEUR_CLASSROOM_SCREENSHOT")
                if screenshot:
                    page.screenshot(path=screenshot)
                page.wait_for_function("() => document.querySelector('#interactiveBoard').dataset.narrating === 'true'",
                                       timeout=600000)
                assert audible, audible
                assert "piper" in (audible[0][1] or "").lower() or "siwis" in (audible[0][1] or "").lower()
                first_audio_ms = audible[0][2]

                def prepared_requests(chapter_start, with_quiz):
                    return [(request, response, elapsed) for request, response, elapsed in lesson_requests
                            if request.get("prepare_only") and bool(request.get("prepare_quiz")) == with_quiz
                            and (request.get("chapter") or {}).get("start") == chapter_start]

                # Le cours démarre avec la seule narration du premier chapitre.
                first_narration = prepared_requests(1, False)
                assert first_narration, lesson_requests
                assert first_narration[0][1]["prepared_lesson_id"] and "answer" not in first_narration[0][1]
                assert first_narration[0][1]["quiz_ready"] is False
                assert first_audio_ms < 600000

                # Le quiz du chapitre 1 est préparé en fond, après le premier son.
                deadline = time.monotonic() + 600
                chapter_quiz = prepared_requests(1, True)
                while not chapter_quiz and time.monotonic() < deadline:
                    page.wait_for_timeout(300)
                    chapter_quiz = prepared_requests(1, True)
                assert chapter_quiz and chapter_quiz[0][1]["quiz_ready"], lesson_requests
                assert chapter_quiz[0][2] > first_audio_ms
                assert not [elapsed for elapsed in quiz_requests if elapsed < chapter_quiz[0][2]]

                # Les chapitres suivants sont préparés en arrière-plan.
                deadline = time.monotonic() + 900
                while not prepared_requests(2, False) and time.monotonic() < deadline:
                    page.wait_for_timeout(300)
                assert prepared_requests(2, False), lesson_requests

                warm = []
                narrations = prepared_requests(1, False) + prepared_requests(2, False)
                narration_timings = [response["timings_ms"] for _, response, _ in narrations]
                quiz_timings = [response["timings_ms"] for _, response, _ in chapter_quiz]
                for request, response, _ in narrations:
                    cached = page.request.post("/study/tutor", headers=headers, data=request)
                    assert cached.ok and cached.json()["cached"]
                    assert cached.json()["prepared_lesson_id"] == response["prepared_lesson_id"]
                    warm.append(cached.json()["timings_ms"])
                dashboard = page.request.get(f"/study/{doc}", headers=headers).json()
                assert len(dashboard["quizzes"]) == 1
                assert len(dashboard["sessions"]) == 1
                figures = {
                    "model": os.getenv("OLLAMA_MODEL"),
                    "document": document_timings,
                    "narrations": narration_timings,
                    "quiz": quiz_timings,
                    "quiz_ready_ms": chapter_quiz[0][2],
                    "cached_chapters": warm,
                    "first_audio_ms": first_audio_ms,
                }
                assert all({"pedagogy", "illustration", "total"} <= timings.keys()
                           for timings in figures["narrations"])
                assert all({"evaluation", "total"} <= timings.keys() for timings in figures["quiz"])
                assert chapter_quiz[0][1].get("quiz_origin"), chapter_quiz[0][1]
                report = os.getenv("PROFESSEUR_BENCHMARK_JSON")
                if report:
                    Path(report).write_text(json.dumps(figures, indent=2), encoding="utf-8")
                print(json.dumps(figures, ensure_ascii=False), flush=True)
                browser.close()
        finally:
            server.should_exit = True
            worker.join(timeout=5)


@pytest.mark.skipif(os.getenv("PLAYWRIGHT_BROWSER") != "msedge", reason="Requires Edge")
def test_classroom_opens_before_preparation_is_ready_and_can_cancel():
    from playwright.sync_api import expect, sync_playwright
    from test_app import make_pdf

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(main.app, log_level="error", proxy_headers=False))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            with sync_playwright() as driver:
                browser = driver.chromium.launch(channel="msedge")
                page = browser.new_page(base_url=origin)
                page.add_init_script("localStorage.setItem('professeur::readingEngine', 'local')")
                page.goto("/")
                headers = {"X-Study-Profile": page.evaluate("() => selection()")}
                uploaded = page.request.post("/upload", headers=headers, multipart={
                    "file": {"name": "azure.pdf", "mimeType": "application/pdf", "buffer": make_pdf()}
                })
                assert uploaded.ok
                doc = uploaded.json()["id"]
                page.reload()
                page.locator("#documents").select_option(doc)
                expect(page.locator("#pageNumber")).to_have_value("1")
                pending = []
                page.route(f"**/documents/{doc}/prepare", lambda route: pending.append(route))
                page.locator("#readerStartLesson").click()
                page.wait_for_function("() => document.fullscreenElement?.id === 'interactiveBoard'")
                expect(page.locator("#boardPreparationStatus")).to_be_visible()
                expect(page.locator("#boardAvatarMount #avatarMicBtn")).to_be_in_viewport(ratio=1)
                expect(page.locator("#boardSvg")).to_be_hidden()
                screenshot = os.getenv("PROFESSEUR_CLASSROOM_SCREENSHOT")
                if screenshot:
                    page.screenshot(path=screenshot)
                # Cancel while the preparation request is really waiting for its answer.
                deadline = time.monotonic() + 30
                while not pending and time.monotonic() < deadline:
                    page.wait_for_timeout(50)
                assert pending
                page.locator("#cancelCoursePreparation").click()
                page.wait_for_function("() => document.fullscreenElement === null")
                expect(page.locator("#interactiveBoard")).to_be_hidden()
                expect(page.locator("#status")).to_contain_text("Préparation arrêtée")
                assert pending
                if os.getenv("PROFESSEUR_REAL_FIGURE_VOICE") == "1":
                    page.unroute(f"**/documents/{doc}/prepare")
                    def prepared_lesson(route):
                        if route.request.post_data_json.get("prepare_only"):
                            route.fulfill(json={"prepared_lesson_id": "a" * 32, "quiz_ready": True})
                        else:
                            route.fulfill(json={"answer": "Azure héberge les ressources informatiques dans le nuage. "
                                                           "Les applications utilisent ces ressources à distance.",
                                                "session": None, "language": "fr"})
                    page.route("**/study/tutor", prepared_lesson)
                    with page.expect_response(lambda response: response.url.endswith("/speech") and response.ok) as speech:
                        page.locator("#readerStartLesson").click()
                    voice = speech.value.header_value("x-speech-voice").lower()
                    assert "piper" in voice or "siwis" in voice
                    page.wait_for_function(
                        "() => document.querySelector('#interactiveBoard').dataset.narrating === 'true'")
                    assert page.evaluate("document.fullscreenElement?.id") == "interactiveBoard"
                    expect(page.locator("#boardSvg")).to_be_visible()
                browser.close()
        finally:
            server.should_exit = True
            worker.join(timeout=5)
