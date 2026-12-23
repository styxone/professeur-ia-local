from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi.testclient import TestClient

from app import documentary_routes as routes, main, resource_manager, storage
from app.documentary import fingerprint

client = TestClient(main.app, base_url="http://127.0.0.1")


def import_fixture():
    response = client.post("/upload", files={"file": ("fixture.md", b"Heat causes evaporation in a heated vessel.", "text/markdown")})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_cancel_signals_real_documentary_lease(monkeypatch):
    monkeypatch.setenv("PROFESSEUR_DOCUMENTARY_V1", "1")
    monkeypatch.setenv("PROFESSEUR_RESOURCE_MANAGER", "1")
    received = Event()
    finish = Event()
    doc_id = import_fixture()
    revision = routes.documentary_store.source_identity(doc_id)[1]
    chapter = {"start": 1, "end": 1, "title": ""}
    task = fingerprint([doc_id, revision, fingerprint(chapter)])
    original = routes.source_pages
    manager = resource_manager.get_resource_manager()
    active = []

    def inspect(*args, **kwargs):
        active.append(list(manager._cpu_lane._active.values()))
        received.set()
        assert finish.wait(10)
        return original(*args, **kwargs)

    monkeypatch.setattr(routes, "source_pages", inspect)
    base = f"/documents/{doc_id}"
    with ThreadPoolExecutor() as executor:
        running = executor.submit(client.post, base + "/documentary-dossier", json=chapter)
        try:
            assert received.wait(10)
            assert active[0]
            assert client.delete(f"{base}/documentary-tasks/{task}").json()["cancelled"]
            assert active[0][0].is_set()
            assert not client.delete(f"{base}/documentary-tasks/{task}").json()["cancelled"]
        finally:
            finish.set()
        assert running.result().status_code == 409
    assert not manager._cpu_lane._active
    assert client.post(base + "/documentary-dossier", json=chapter).json()["cached"] is False


def test_revision_cache_bypasses_source_payload_and_invalidates(monkeypatch):
    monkeypatch.setenv("PROFESSEUR_DOCUMENTARY_V1", "1")
    doc_id = import_fixture()
    endpoint = f"/documents/{doc_id}/documentary-dossier"
    chapter = {"start": 1, "end": 1}
    prior = client.post(endpoint, json=chapter).json()["dossier"]["revision"]
    with monkeypatch.context() as patch:
        def fail(*args, **kwargs):
            raise AssertionError("Warm cache must not deserialize the original document")
        patch.setattr(routes.core, "document_or_404", fail)
        assert client.post(endpoint, json=chapter).json()["cached"]
    with storage.connect() as db:
        db.execute("UPDATE documents SET name=? WHERE id=?", ("Changed", doc_id))
    new = client.post(endpoint, json=chapter).json()
    assert new["cached"] is False
    assert new["dossier"]["revision"] != prior


def test_source_change_between_compile_and_publication_is_rejected(monkeypatch):
    monkeypatch.setenv("PROFESSEUR_DOCUMENTARY_V1", "1")
    doc_id = import_fixture()
    endpoint = f"/documents/{doc_id}/documentary-dossier"
    chapter = {"start": 1, "end": 1}
    compile_dossier = routes.documentary.compile_dossier

    def update_during_compile(*args, **kwargs):
        dossier = compile_dossier(*args, **kwargs)
        with storage.connect() as db:
            db.execute("UPDATE documents SET name=? WHERE id=?", ("Revised", doc_id))
        return dossier

    with monkeypatch.context() as patch:
        patch.setattr(routes.documentary, "compile_dossier", update_during_compile)
        assert client.post(endpoint, json=chapter).status_code == 409
    result = client.post(endpoint, json=chapter)
    assert result.status_code == 200 and not result.json()["cached"]


def test_experimental_fixed_context_applies_to_large_generation(monkeypatch):
    from app import model

    large_prompt = "An excerpt. " * 1000
    monkeypatch.delenv("PROFESSEUR_OLLAMA_FIXED_4096", raising=False)
    assert model._ollama_payload("llama3.2:3b", large_prompt)["options"]["num_ctx"] == 8192
    monkeypatch.setenv("PROFESSEUR_OLLAMA_FIXED_4096", "1")
    payload = model._ollama_payload("llama3.2:3b", large_prompt)
    assert payload["options"]["num_ctx"] == 4096
    assert payload["prompt"] == large_prompt
