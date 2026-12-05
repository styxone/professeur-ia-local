import io
import json
import sqlite3
import zipfile

import pytest

from fastapi.testclient import TestClient

from app import core, main, media, model, storage
from test_app import make_pdf

client = TestClient(main.app, base_url="http://127.0.0.1")
CHOICE = {"question": "Azure est quoi ?", "correct_answer": "une plateforme cloud", "distractors": ["Un livre", "Une ville"],
          "explanation": "Azure est une plateforme cloud.", "page": 1}
CARD = {"question": "Définir Azure", "answer": "Une plateforme cloud", "page": 1}


def upload(headers=None):
    response = client.post("/upload", files={"file": ("cours.pdf", make_pdf())}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_tutor_memory_profile_export_and_delete(monkeypatch):
    calls = []
    monkeypatch.setattr(core, "generate", lambda prompt: calls.append(prompt) or
                        "Une explication [Page 1]. [[EXERCICE]] Pourquoi ? Réponse cachée.")
    doc = upload()
    data = {"document_id": doc, "question": "Azure ?", "level": "advanced"}
    first = client.post("/study/tutor", json=data)
    assert first.status_code == 200, first.text
    assert "Réponse cachée" not in first.json()["answer"]
    session = first.json()["session"]
    reply = client.post("/study/tutor", json={**data, "question": "Et ensuite ?", "session": session})
    assert reply.json()["session"] == session
    assert "Azure ?" in calls[-1] and "advanced" in calls[0]
    other = {"X-Study-Profile": "a" * 32}
    assert client.get("/study/" + doc, headers=other).status_code == 404
    assert client.get("/export", headers=other).json() == {"schema": 1, "documents": []}
    assert client.get("/export").json()["documents"][0]["study"]["sessions"][0]["id"] == session
    assert client.delete("/documents/" + doc).status_code == 204
    assert client.get("/study/" + doc).status_code == 404


def test_quiz_secret_remise_and_dashboard(monkeypatch):
    doc = upload()
    monkeypatch.setattr(core, "generate_json", lambda prompt, schema: json.dumps({"items": [CHOICE]}))
    quiz = client.post("/quiz", json={"document_id": doc, "count": 1, "exam": True}).json()
    assert set(quiz["questions"][0]) == {"question", "options"}
    draft = client.get("/export").json()["documents"][0]["study"]["quizzes"][0]
    assert draft["result"] is None
    assert "answer" not in draft["questions"][0]
    path = f"/study/{doc}/quizzes/{quiz['id']}/submit"
    assert client.post(path, json={"answers": [3]}).status_code == 422
    options = quiz["questions"][0]["options"]
    wrong, right = options.index("Un livre"), options.index("une plateforme cloud")
    correct = client.post(path, json={"answers": [wrong]}).json()
    assert correct["correct"] == 0 and correct["details"][0]["answer"] == right
    assert correct["grading"] == "deterministic" and correct["key"] == "model_generated"
    assert client.post(path, json={"answers": [wrong]}).json() == correct
    assert client.post(path, json={"answers": [right]}).status_code == 409
    progress = client.get("/study/" + doc).json()["progress"]
    assert progress["graded_total"] == 1 and progress["review_pages"] == [1]


@pytest.mark.parametrize("invalid_fields", [{"page": 991}, {"correct_answer": "Une fusée"}])
def test_reject_model_schema_and_bad_citation(monkeypatch, invalid_fields):
    doc = upload()
    count = 0

    def invalid(prompt, schema):
        nonlocal count
        count += 1
        return json.dumps({"items": [{**CHOICE, **invalid_fields}]})

    monkeypatch.setattr(core, "generate_json", invalid)
    response = client.post("/study/quizzes", json={"document_id": doc, "count": 1})
    assert response.status_code == 502 and count == 2
    assert client.get("/study/" + doc).json()["quizzes"] == []


def test_flashcard_review_keeps_schedule(monkeypatch):
    doc = upload()
    monkeypatch.setattr(core, "generate_json", lambda prompt, schema: json.dumps({"items": [CARD]}))
    cards = client.post("/flashcards", json={"document_id": doc, "count": 1}).json()
    path = f"/study/{doc}/cards/{cards[0]['id']}/review"
    reviewed = client.post(path, json={"rating": "easy"}).json()
    assert reviewed["interval"] == 3 and reviewed["reviews"] == 1
    assert client.post(path, json={"rating": "easy"}).status_code == 409
    state = client.get("/study/" + doc).json()
    assert state["cards"][0]["due"] == reviewed["due"] and state["progress"]["due_cards"] == 0


def test_migrates_and_preserves_legacy_db():
    with sqlite3.connect(storage.DB_PATH) as legacy:
        legacy.executescript("""
          CREATE TABLE documents(id TEXT PRIMARY KEY, name TEXT, pages INTEGER, chunks TEXT);
          CREATE TABLE progress(document_id TEXT PRIMARY KEY, correct INTEGER, attempts INTEGER);
          INSERT INTO documents VALUES('legacy', 'Document existant', 1, '[{"page":1,"text":"Azure"}]');
          INSERT INTO progress VALUES('legacy', 2, 3);
        """)
    legacy.close()
    assert client.get("/progress/legacy").json() == {"correct": 2, "attempts": 3}
    backup = storage.DB_PATH.with_name(storage.DB_PATH.name + ".v04.bak")
    with sqlite3.connect(backup) as connection:
        assert connection.execute("PRAGMA user_version").fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM documents").fetchone() == (1,)
    connection.close()
    assert client.delete("/documents/legacy").status_code == 204


def test_import_word_and_scanned_pdf(monkeypatch):
    document = io.BytesIO()
    with zipfile.ZipFile(document, "w") as archive:
        archive.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>Azuré</w:t></w:r></w:p></w:document>')
    response = client.post("/upload", files={"file": ("cours.docx", document.getvalue())})
    assert response.status_code == 200, response.text
    assert storage.get_document(response.json()["id"])["chunks"][0]["text"] == "Azuré"
    from pypdf import PdfWriter
    output = io.BytesIO()
    pdf = PdfWriter()
    pdf.add_blank_page(100, 100)
    pdf.write(output)
    monkeypatch.setattr(media, "ocr_pages", lambda data, indexes: [(indexes[0], "Texte numérisé")])
    response = client.post("/upload", files={"file": ("scan.pdf", output.getvalue())})
    assert response.status_code == 200, response.text
    assert storage.get_document(response.json()["id"])["chunks"][0]["page"] == 1


def test_media_import_semantic_index_and_podcast(monkeypatch):
    monkeypatch.setattr(media, "transcribe", lambda *args: [{"start": 1.0, "end": 2.0, "text": "Azure"}])
    response = client.post("/upload", files={"file": ("cours.mp4", b"fixture")})
    assert response.status_code == 200, response.text
    doc = response.json()["id"]
    monkeypatch.setenv("OLLAMA_EMBED_MODEL", "local")
    monkeypatch.setattr(model, "embed", lambda inputs, name: [[1.0, 0.0] for _ in inputs])
    assert client.post("/study/" + doc + "/index", json={}).json()["chunks"] == 1
    monkeypatch.setattr(main, "generate", lambda prompt: "Le cours parle d’Azure.")
    assert client.post("/ask", json={"document_id": doc, "question": "Un synonyme"}).json()["sources"] == [1]
    monkeypatch.setattr(core, "generate", lambda prompt: "Le cours traite du cloud.")
    assert client.post("/study/podcasts", json={"document_id": doc}).status_code == 200
    assert len(client.get("/study/" + doc).json()["podcasts"]) == 1


def test_cross_origin_host_remote_and_link_guards(monkeypatch):
    assert client.get("/documents", headers={"Origin": "http://elsewhere"}).status_code == 403
    assert client.get("/documents", headers={"Host": "anything.invalid"}).status_code == 403
    assert client.get("/documents", headers={"X-Study-Profile": "../x"}).status_code == 400
    assert client.post("/links", json={"url": "https://localhost/", "authorized": True}).status_code == 422
    assert client.post("/links", json={"url": "https://example.com/", "authorized": False}).status_code == 422
    monkeypatch.setenv("PROFESSEUR_REMOTE_OLLAMA", "https://provider.invalid/api/generate")
    monkeypatch.setenv("PROFESSEUR_REMOTE_MODEL", "remote-model")
    calls = []
    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])
    monkeypatch.setattr(model, "call", lambda url, *args: calls.append(url) or {"response": "Réponse"})
    doc = upload()
    body = {"document_id": doc, "question": "Azure"}
    assert client.post("/ask", json=body).status_code == 200
    assert calls[-1].startswith("http://127.0.0.1:")
    assert client.post("/ask", json=body, headers={"X-Study-Remote-Consent": "yes"}).status_code == 200
    assert calls[-1].startswith("https://provider.invalid/")
    assert client.post("/ask", json=body).status_code == 200
    assert calls[-1].startswith("http://127.0.0.1:")



def test_quiz_falls_back_to_verifiable_source(monkeypatch):
    from test_local_components import study_pdf

    doc = client.post("/upload", files={"file": ("sciences.pdf", study_pdf())}).json()["id"]
    monkeypatch.setattr(core, "generate_json", lambda prompt, schema: '{"items":[]}')
    quiz = client.post("/study/quizzes", json={"document_id": doc, "count": 4})
    assert quiz.status_code == 200, quiz.text
    data = quiz.json()
    assert len(data["questions"]) == 4
    assert all("____" in question["question"] for question in data["questions"])
    result = client.post(f"/study/{doc}/quizzes/{data['id']}/submit", json={"answers": [0] * 4}).json()
    assert result["key"] == "mixed_sources"
    for item in result["details"]:
        assert item["options"][item["answer"]] in item["explanation"]

def test_visual_is_persisted_and_unsupported_numbers_are_rejected(monkeypatch):
    doc = upload()
    monkeypatch.setattr(core, "generate", lambda prompt: "Azure is a cloud platform.")
    payload = {"kind": "diagram", "title": "Azure", "page": 1,
               "items": [{"label": "Azure", "detail": "Platform"},
                         {"label": "Cloud", "detail": "Service model"}]}
    monkeypatch.setattr(core, "generate_json", lambda prompt, shape: json.dumps(payload))
    data = {"document_id": doc, "question": "Azure", "visual": True}
    response = client.post("/study/tutor", json=data)
    assert response.status_code == 200
    assert response.json()["visual"] == payload
    assert client.get("/study/" + doc).json()["sessions"][0]["turns"][0]["visual"] == payload
    payload["kind"] = "bars"
    for item in payload["items"]:
        item["detail"] = "925"
    assert client.post("/study/tutor", json=data).json()["visual"] is None


def test_original_pdf_and_preview_are_profile_scoped():
    doc = upload()
    assert client.get(f"/documents/{doc}/preview").json() == {"pages": 1, "original": True}
    assert client.get(f"/documents/{doc}/pdf").content.startswith(b"%PDF")
    assert client.get(f"/documents/{doc}/preview/1").content.startswith(b"\x89PNG")
    assert client.get(f"/documents/{doc}/preview/2").status_code == 404
    assert client.get(f"/documents/{doc}/find", params={"q": "Azure"}).json() == {"pages": [1]}
    assert client.get(f"/documents/{doc}/pdf", headers={"X-Study-Profile": "a" * 32}).status_code == 404
    assert client.delete(f"/documents/{doc}").status_code == 204
    assert client.get(f"/documents/{doc}/pdf").status_code == 404


def test_conversation_removes_repeated_intro():
    from app.learning import direct_spoken_answer

    answer = "Azure Cloud Shell ouvre un terminal dans ton navigateur."
    assert direct_spoken_answer("Ah, bien, je vous avais reconnu que la question était Azure. " + answer) == answer
    assert direct_spoken_answer("Votre question est : comment ça marche ? " + answer) == answer
    assert direct_spoken_answer(answer + " [[EXERCICE]] Question") == answer
    assert direct_spoken_answer("Je comprends la difficulté. Voici un exemple.") == "Je comprends la difficulté. Voici un exemple."


def test_conversational_stream_and_fast_ollama_options(monkeypatch):
    captured = []
    monkeypatch.setattr(model, "tags", lambda: ["qwen3:8b", "llama3.2:3b"])

    def fake_call(url, payload, token=None, timeout=120):
        captured.append(payload)
        return {"response": "OK"}

    monkeypatch.setattr(model, "call", fake_call)
    doc = upload()
    ready = client.post("/study/tutor/ready", json={"document_id": doc, "language": "fr"})
    assert ready.status_code == 200
    assert captured[-1]["think"] is False
    assert captured[-1]["keep_alive"] == "20m"
    assert captured[-1]["options"]["num_ctx"] == 4096
    assert captured[-1]["options"]["num_predict"] == 6

    monkeypatch.setattr(core, "stream_generate", lambda prompt: iter([
        "Microsoft Azure fournit du calcul cloud et du stockage à la demande. ",
        "Tu peux créer des serveurs rapidement. [[EXERCICE]] Ignore ceci."
    ]))
    response = client.post("/study/tutor", json={
        "document_id": doc, "question": "C'est quoi Azure ?", "conversational": True, "stream": True
    })
    assert response.status_code == 200
    events = [json.loads(line) for line in response.text.splitlines() if line.strip()]
    sentences = [e["value"] for e in events if e["type"] == "sentence"]
    complete = [e["turn"] for e in events if e["type"] == "complete"][0]
    assert sentences == ["Microsoft Azure fournit du calcul cloud et du stockage à la demande.", "Tu peux créer des serveurs rapidement."]
    assert "Ignore ceci" not in complete["answer"]
    assert complete["conversational"] is True
    assert client.get("/study/" + doc).json()["sessions"][0]["turns"][0]["answer"] == complete["answer"]


def test_notes_to_cards_manual_mask_cards_ai_chat_summary_sections_and_podcast_chapters(monkeypatch):
    doc = upload()
    prompts = []
    monkeypatch.setattr(
        core,
        "generate",
        lambda prompt: (
            prompts.append(prompt) or
            "## Introduction Azure\nAzure fournit des services cloud [Page 1].\n\n"
            "## Stockage et réseau\nLes comptes de stockage gèrent les blobs [Page 1]."
        ),
    )

    # Chat with AI mode
    ai_reply = client.post("/study/tutor", json={
        "document_id": doc, "question": "Donne une analogie simple du cloud.", "source_mode": "ai",
    })
    assert ai_reply.status_code == 200, ai_reply.text
    assert ai_reply.json()["source_mode"] == "ai"
    assert "Chat avec l’IA" in prompts[-1]

    # Structured summary sections
    summary = client.post("/study/tutor", json={
        "document_id": doc, "mode": "summary", "question": "Résume ce document.",
    })
    assert summary.status_code == 200
    sections = summary.json()["sections"]
    assert len(sections) == 2
    assert sections[0]["title"] == "Introduction Azure"
    assert sections[0]["pages"] == [1]

    # Notes CRUD + conversion into spaced-repetition flashcards
    note = client.post("/study/notes", json={
        "document_id": doc,
        "title": "Fiche Azure",
        "content": "Q: Qu’est-ce qu’Azure ?\nR: La plateforme cloud de Microsoft.\n- **RBAC** : Contrôle d’accès basé sur les rôles.",
    })
    assert note.status_code == 200
    note_id = note.json()["id"]
    converted = client.post(f"/study/{doc}/notes/{note_id}/to-cards")
    assert converted.status_code == 200
    assert converted.json()["count"] == 2
    assert client.get("/study/" + doc).json()["notes"][0]["title"] == "Fiche Azure"

    # Manual & Image-occlusion flashcard + delete
    manual = client.post("/study/cards/manual", json={
        "document_id": doc,
        "question": "Identifier les zones du schéma",
        "answer": "Portail Azure et Groupe de ressources",
        "page": 1,
        "figure_index": 0,
        "masks": [{"x": 0.1, "y": 0.2, "w": 0.25, "h": 0.12}],
    })
    assert manual.status_code == 200
    card_id = manual.json()["id"]
    assert manual.json()["masks"][0]["w"] == 0.25
    assert client.delete(f"/study/{doc}/cards/{card_id}").status_code == 204
    assert client.delete(f"/study/{doc}/notes/{note_id}").status_code == 204

    # Podcast with duration and selected chapters
    pod = client.post("/study/podcasts", json={
        "document_id": doc,
        "format": "podcast",
        "duration": "medium",
        "chapters": [{"start": 1, "end": 1}],
        "chapter_titles": ["Introduction"],
    })
    assert pod.status_code == 200
    assert pod.json()["duration"] == "medium"
    assert pod.json()["chapter_titles"] == ["Introduction"]
    assert "480 mots" in prompts[-1]

    # PDF figures listing endpoint
    figs = client.get(f"/documents/{doc}/figures")
    assert figs.status_code == 200
    assert "figures" in figs.json()
