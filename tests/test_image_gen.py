"""Tests for contextual educational image generation, SVG sanitization, caching, and API routes."""
from fastapi.testclient import TestClient

from app import image_gen, main, storage


def test_svg_sanitizer_strips_xss_and_external_refs():
    dirty = (
        '<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)" viewBox="0 0 1280 720">'
        '<script>alert(1)</script>'
        '<foreignObject width="50" height="50"><div>bad</div></foreignObject>'
        '<rect width="1280" height="720" fill="#0b1224" onclick="hack()"/>'
        '<circle cx="120" cy="120" r="40" fill="#38bdf8"/>'
        '<rect x="200" y="200" width="120" height="80" fill="#818cf8"/>'
        '<line x1="10" y1="10" x2="200" y2="200" stroke="#34d399"/>'
        '<text x="40" y="60" fill="#fff">Intune & Entra ID</text>'
        '<image href="https://evil.example/tracker.png" width="10" height="10"/>'
        '</svg>'
    )
    cleaned = image_gen.sanitize_svg(dirty)
    assert cleaned.startswith("<svg")
    assert "<script" not in cleaned
    assert "foreignObject" not in cleaned
    assert "onload" not in cleaned
    assert "onclick" not in cleaned
    assert "evil.example" not in cleaned
    assert "Intune &amp; Entra ID" in cleaned


def test_offline_contextual_image_generation_and_route(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "study.db")
    doc_id = "test-doc-img-1"
    storage.save_document(
        doc_id,
        {
            "name": "cours-cloud.txt",
            "pages": 1,
            "chunks": [{"page": 1, "text": "Windows Autopilot automatise le déploiement des postes avec Microsoft Intune et Entra ID."}],
        },
    )
    res = image_gen.generate_contextual_image(
        title="Windows Autopilot",
        context_text="Windows Autopilot automatise le déploiement des postes avec Microsoft Intune.",
        language="fr",
        allow_remote=False,
    )
    assert res["image_url"].startswith("/study/images/")
    assert res["image_format"] == "svg"
    assert res["cached"] is False

    # Second call hits disk cache immediately
    res2 = image_gen.generate_contextual_image(
        title="Windows Autopilot",
        context_text="Windows Autopilot automatise le déploiement des postes avec Microsoft Intune.",
        language="fr",
        allow_remote=False,
    )
    assert res2["cached"] is True
    assert res2["image_id"] == res["image_id"]

    client = TestClient(main.app, base_url="http://127.0.0.1:8000")
    img_resp = client.get(res["image_url"])
    assert img_resp.status_code == 200
    assert "image/svg+xml" in img_resp.headers["content-type"]
    assert b"<svg" in img_resp.content

    # Path traversal / invalid IDs are rejected with 404
    bad_resp = client.get("/study/images/../../etc/passwd")
    assert bad_resp.status_code in (400, 404)

    # POST /study/images/generate works end-to-end (offline fallback when remote disabled)
    monkeypatch.setattr(image_gen, "_call_gemini_svg", lambda prompt: ("", ""))
    monkeypatch.setattr(image_gen, "_call_groq_svg", lambda prompt: ("", ""))
    gen_resp = client.post(
        "/study/images/generate",
        json={"document_id": doc_id, "prompt": "Déploiement Autopilot", "page": 1, "language": "fr"},
    )
    assert gen_resp.status_code == 200
    body = gen_resp.json()
    assert body["image_url"].startswith("/study/images/")
    assert body["visual"]["image_url"] == body["image_url"]
