from fastapi.testclient import TestClient

from app import model, web_study
from app.main import app


def test_web_lookup_shares_only_question_and_uses_local_model(monkeypatch):
    def explain(prompt):
        assert not model.remote_consent.get()
        assert "Wikipedia excerpt" in prompt
        return "Explanation"

    monkeypatch.setattr(model, "generate", explain)
    monkeypatch.setattr(web_study, "wiki_results", lambda q: [
        {"title": "Test", "url": "https://en.wikipedia.org/?curid=12", "snippet": "Wikipedia excerpt"}
    ])
    with TestClient(app, base_url="http://localhost") as client:
        data = {"question": "What is a test?", "language": "en"}
        assert client.post("/study/web", json=data).status_code == 422
        headers = {"X-Study-Remote-Consent": "yes", "X-Study-Provider": "gemini"}
        result = client.post("/study/web", json={**data, "consent": True}, headers=headers)
        assert result.json()["answer"] == "Explanation"
        assert result.json()["sources"][0]["url"].startswith("https://")
        monkeypatch.setenv("GEMINI_API_KEY", "fixture")
        monkeypatch.delenv("PROFESSEUR_ALLOW_GOOGLE_SEARCH", raising=False)
        assert client.post("/study/web", json={**data, "consent": True, "provider": "google"}).status_code == 403


def test_google_lookup_extracts_safe_sources(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    monkeypatch.setenv("PROFESSEUR_ALLOW_GOOGLE_SEARCH", "1")

    def call(url, payload, **kwargs):
        assert kwargs["google_key"] == "fixture"
        assert payload["tools"] == [{"type": "google_search"}]
        assert payload["store"] is False
        return {"steps": [
            {"type": "google_search_result", "result": [
                {"search_suggestions": '<a href="https://www.google.com/search?q=test">test</a>'}
            ]},
            {"type": "model_output", "content": [{"type": "text", "text": "Result", "annotations": [
                {"type": "url_citation", "url": "https://example.com", "title": "Example"},
                {"type": "url_citation", "url": "javascript:alert(1)", "title": "Unsafe"},
            ]}]},
        ]}

    monkeypatch.setattr(model, "call", call)
    with TestClient(app, base_url="http://localhost") as client:
        reply = client.post("/study/web", json={"question": "test", "consent": True, "provider": "google"})
        assert reply.json() == {"answer": "Result", "sources": [{"title": "Example", "url": "https://example.com"}],
                                "suggestions": [{"title": "test", "url": "https://www.google.com/search?q=test"}]}


def test_local_tutor_opt_in_web_fallback(monkeypatch):
    from app import core
    doc = core.save_extracted("Azure Course", ["Microsoft Azure is a cloud platform."], [])
    called_web = []

    def fake_wiki(question, language="fr"):
        called_web.append((question, language))
        return [{"title": "Alan Turing", "url": "https://fr.wikipedia.org/?curid=100",
                 "snippet": "Alan Turing est un mathématicien et informaticien britannique."}]

    monkeypatch.setattr(web_study, "wiki_fallback", fake_wiki)
    monkeypatch.setattr(core, "generate", lambda prompt: "Alan Turing était un mathématicien britannique (Wikipédia).")
    with TestClient(app, base_url="http://localhost") as client:
        # Without opt-in, Web fallback must NOT be called
        r1 = client.post("/study/tutor", json={
            "document_id": doc["id"], "question": "Qui est Alan Turing ?", "conversational": True, "web_fallback": False
        })
        assert r1.status_code == 200
        assert called_web == []
        assert "web_sources" not in r1.json()
        # With explicit opt-in, Web fallback triggers when course does not cover the question
        r2 = client.post("/study/tutor", json={
            "document_id": doc["id"], "question": "Qui est Alan Turing ?", "conversational": True, "web_fallback": True
        })
        assert r2.status_code == 200
        assert len(called_web) == 1
        assert r2.json()["web_sources"][0]["title"] == "Alan Turing"
