from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import learn_import, library
from app.main import app


def test_import_learn_path_preserves_unit_order_and_language_fallback(monkeypatch):
    root = "https://learn.microsoft.com"
    index = "/training/paths/cloud/"
    module = "/training/modules/basics/"
    first, second = module + "intro", module + "evaluation"
    pages = {
        "/fr-fr" + index: '<h1>Parcours</h1><a href="../../modules/basics/">Module</a>',
        "/fr-fr" + module: '<h1>Module</h1><a href="intro">Intro</a><a href="evaluation">Evaluation</a>',
        "/fr-fr" + first: '<meta name="ms.contentlocale" content="fr-fr"><h1>Introduction</h1>'
                          '<div id="module-unit-content"><p>Le cloud.</p><script>ignored</script></div>',
        "/en-us" + second: '<meta name="ms.contentlocale" content="en-us"><h1>Assessment</h1>',
    }

    def fetch(url, allowed):
        assert allowed == {"learn.microsoft.com"}
        path = url.removeprefix(root)
        if path not in pages:
            raise HTTPException(422, "Missing page")
        return None, "text/html", pages[path]

    monkeypatch.setattr(library, "fetch_web_page", fetch)
    with TestClient(app, base_url="http://localhost") as client:
        response = client.post("/links", json={"url": root + "/en-us" + index, "authorized": True})
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["pages"] == 2
        assert len(result["warnings"]) == 2
        document = "/documents/" + result["id"]
        units = client.get(document + "/preview").json()["units"]
        assert [(unit["title"], unit["language"], unit["text_available"]) for unit in units] == [
            ("Introduction", "fr-fr", True), ("Assessment", "en-us", False)
        ]
        assert client.get(document + "/pages/1").json()["text"] == "Introduction\n\nLe cloud."
        assert client.get(document + "/pages/2").status_code == 200
        assert client.post("/links", json={"url": root + "/en-us" + index, "authorized": False}).status_code == 422


def test_learn_catalog_search_filters_cache_and_imported_status(monkeypatch):
    learn_import._CATALOG_MEMORY.clear()
    calls = []
    sample_catalog = {
        "products": [{"id": "azure", "name": "Azure"}, {"id": "dotnet", "name": ".NET"}],
        "roles": [{"id": "administrator", "name": "Administrateur"}, {"id": "developer", "name": "Développeur"}],
        "levels": [{"id": "beginner", "name": "Débutant"}, {"id": "intermediate", "name": "Intermédiaire"}],
        "learningPaths": [
            {
                "uid": "learn.azure.fundamentals",
                "title": "Principes de base de Microsoft Azure",
                "summary": "Découvrir le cloud computing et la sécurité Azure.",
                "url": "https://learn.microsoft.com/fr-fr/training/paths/azure-fundamentals/?WT.mc_id=api_CatalogApi",
                "duration_in_minutes": 180,
                "number_of_children": 1,
                "levels": ["beginner"],
                "products": ["azure"],
                "roles": ["administrator"],
                "popularity": 0.95,
                "modules": ["learn.azure.cloud-intro"],
            },
        ],
        "modules": [
            {
                "uid": "learn.azure.cloud-intro",
                "title": "Décrire le cloud computing",
                "summary": "Introduction aux services cloud Azure.",
                "url": "https://learn.microsoft.com/fr-fr/training/modules/describe-cloud-compute/?WT.mc_id=api_CatalogApi",
                "duration_in_minutes": 45,
                "number_of_children": 2,
                "levels": ["beginner"],
                "products": ["azure"],
                "roles": ["administrator"],
                "popularity": 0.88,
            },
            {
                "uid": "learn.dotnet.csharp",
                "title": "Premiers pas avec C#",
                "summary": "Apprendre la syntaxe .NET et C#.",
                "url": "https://learn.microsoft.com/fr-fr/training/modules/csharp-first-steps/",
                "duration_in_minutes": 30,
                "number_of_children": 4,
                "levels": ["intermediate"],
                "products": ["dotnet"],
                "roles": ["developer"],
                "popularity": 0.72,
            },
        ],
    }

    def fake_fetch_json(url, allowed):
        assert allowed == {"learn.microsoft.com"}
        assert "locale=fr-fr" in url
        calls.append(url)
        return sample_catalog

    monkeypatch.setattr(library, "fetch_json_page", fake_fetch_json)
    with TestClient(app, base_url="http://localhost") as client:
        first = client.get("/learn/catalog?language=fr")
        assert first.status_code == 200, first.text
        data = first.json()
        assert data["catalog_total"] == 3
        assert data["paths_total"] == 1
        assert data["modules_total"] == 2
        assert data["from_cache"] is False
        assert data["items"][0]["title"] == "Principes de base de Microsoft Azure"
        assert data["items"][0]["url"].endswith("/training/paths/azure-fundamentals/")
        assert data["items"][0]["levels"] == ["Débutant"]

        # Second call hits local cache without hitting remote API again
        cached = client.get("/learn/catalog?language=fr&q=securite")
        assert cached.status_code == 200
        assert len(calls) == 1
        assert cached.json()["from_cache"] is True
        assert [row["uid"] for row in cached.json()["items"]] == ["learn.azure.fundamentals"]

        # Filter by product and level
        filtered = client.get("/learn/catalog?language=fr&product=dotnet&level=intermediate")
        assert [row["uid"] for row in filtered.json()["items"]] == ["learn.dotnet.csharp"]

        # Drill down into learning path modules
        path_mods = client.get("/learn/catalog?language=fr&path_uid=learn.azure.fundamentals")
        assert path_mods.status_code == 200
        assert path_mods.json()["selected_path"]["uid"] == "learn.azure.fundamentals"
        assert [row["uid"] for row in path_mods.json()["items"]] == ["learn.azure.cloud-intro"]

        # Import a module and verify imported_id is reported in the catalog
        pages = {
            "/fr-fr/training/modules/describe-cloud-compute/":
                '<h1>Décrire le cloud computing</h1><a href="intro">Intro</a>',
            "/fr-fr/training/modules/describe-cloud-compute/intro":
                '<meta name="ms.contentlocale" content="fr-fr"><h1>Intro</h1>'
                '<div id="module-unit-content"><p>Azure cloud.</p></div>',
        }
        monkeypatch.setattr(
            library,
            "fetch_web_page",
            lambda url, allowed: (None, "text/html", pages[url.removeprefix("https://learn.microsoft.com")]),
        )
        imported = client.post(
            "/links",
            json={"url": "https://learn.microsoft.com/fr-fr/training/modules/describe-cloud-compute/", "authorized": True},
        )
        assert imported.status_code == 200
        after = client.get("/learn/catalog?language=fr&kind=module&product=azure").json()
        assert after["items"][0]["imported_id"] == imported.json()["id"]

        # Offline fallback serves disk cache with stale=True when remote refresh fails
        monkeypatch.setattr(
            library,
            "fetch_json_page",
            lambda url, allowed: (_ for _ in ()).throw(HTTPException(502, "Offline")),
        )
        offline = client.get("/learn/catalog?language=fr&refresh=true")
        assert offline.status_code == 200
        assert offline.json()["stale"] is True
        assert offline.json()["catalog_total"] == 3


def test_open_courses_catalog_and_google_multi_lesson_import(monkeypatch):
    pages = {
        "https://web.dev/learn/ai?hl=fr": (
            "<main><h1>Apprendre l'IA Web</h1>"
            "<p>Découvrez comment intégrer des modèles d'intelligence artificielle directement dans le navigateur avec les API modernes de Google Chrome et WebGPU pour des performances locales rapides.</p>"
            '<a href="/learn/ai/welcome">Bienvenue</a>'
            '<a href="/learn/ai/prompt-api">API Prompt</a></main>'
        ),
        "https://web.dev/learn/ai/welcome?hl=fr": (
            "<main><h1>Bienvenue dans l'IA sur le Web</h1>"
            "<p>Ce premier chapitre explique l'exécution locale des modèles dans le navigateur, la confidentialité des données et les avantages de l'IA embarquée pour les applications web modernes.</p></main>"
        ),
        "https://web.dev/learn/ai/prompt-api?hl=fr": (
            "<main><h1>Utiliser l'API Prompt</h1>"
            "<p>Apprenez à envoyer des instructions structurées, gérer le contexte conversationnel et diffuser les réponses en continu avec l'API Prompt de Google.</p></main>"
        ),
    }

    def fake_fetch(url, allowed):
        assert "web.dev" in allowed
        assert url in pages, f"Unexpected URL: {url}"
        return None, "text/html", pages[url]

    monkeypatch.setattr(library, "fetch_web_page", fake_fetch)
    with TestClient(app, base_url="http://localhost") as client:
        # Catalog lists Google & Open courses cleanly
        g_res = client.get("/learn/open-courses?provider=google")
        assert g_res.status_code == 200, g_res.text
        g_data = g_res.json()
        assert g_data["google_total"] >= 20
        assert g_data["open_total"] >= 10
        assert all(item["provider"] == "google" for item in g_data["items"])

        # Search and level filter (both French & English aliases)
        ml_res = client.get("/learn/open-courses?provider=google&q=machine+learning&level=beginner")
        assert ml_res.status_code == 200
        assert any("crash-course" in item["url"] for item in ml_res.json()["items"])

        # Open source providers (Python, MDN, Kubernetes, Git)
        open_res = client.get("/learn/open-courses?provider=open&q=python")
        assert open_res.status_code == 200
        assert any("docs.python.org" in item["url"] for item in open_res.json()["items"])

        # Multi-lesson import of a Google course via POST /links
        imp = client.post("/links", json={"url": "https://web.dev/learn/ai", "authorized": True, "language": "fr"})
        assert imp.status_code == 200, imp.text
        body = imp.json()
        assert body["pages"] == 3
        doc_id = body["id"]

        # Preview exposes units & chapters match imported lessons
        preview = client.get(f"/documents/{doc_id}/preview").json()
        assert len(preview["units"]) == 3
        assert preview["units"][1]["title"] == "Bienvenue dans l'IA sur le Web"
        chapters = client.get(f"/documents/{doc_id}/chapters").json()
        assert len(chapters) == 3

        # Catalog marks the imported Google course with imported_id
        after = client.get("/learn/open-courses?provider=google&q=Web+AI").json()
        matched = [item for item in after["items"] if item["url"] == "https://web.dev/learn/ai"]
        assert matched and matched[0]["imported_id"] == doc_id


def test_udemy_transcript_append_subtitles_and_youtube_videos(monkeypatch):
    from app import open_courses

    open_courses._VIDEO_CACHE.clear()
    fake_yt = (
        '<html><script>var ytInitialData = {"contents":{"videoRenderer":{"videoId":"abcDEF12345",'
        '"title":{"runs":[{"text":"Cours Google Cloud Complet"}]},'
        '"ownerText":{"runs":[{"text":"Cloud Academy FR"}]},'
        '"lengthText":{"simpleText":"1:12:00"}}}};</script></html>'
    )
    monkeypatch.setattr(
        library,
        "fetch_web_page",
        lambda url, allowed, **kwargs: (None, "text/html", fake_yt),
    )

    with TestClient(app, base_url="http://localhost") as client:
        # 1. YouTube video lookup returns parsed + curated videos
        v_res = client.get("/learn/videos?q=Google+Cloud+Computing&provider=google&language=fr")
        assert v_res.status_code == 200, v_res.text
        vids = v_res.json()["videos"]
        assert len(vids) >= 2
        assert vids[0]["id"] == "abcDEF12345"
        assert vids[0]["embed_url"].startswith("https://www.youtube-nocookie.com/embed/")

        # 2. Multi-chapter Udemy transcript import + append new chapter
        imp = client.post("/udemy/import", json={
            "title": "Architecture Cloud Pratique",
            "course_url": "https://www.udemy.com/course/architecture-cloud/",
            "transcript": (
                "## Chapitre 1 — Fondamentaux\n"
                "Le cloud computing fournit des ressources de calcul à la demande.\n\n"
                "## Chapitre 2 — Réseaux VPC\n"
                "Un VPC isole vos serveurs virtuels dans un réseau privé sécurisé."
            ),
        })
        assert imp.status_code == 200, imp.text
        doc_id = imp.json()["id"]
        assert imp.json()["pages"] == 2
        assert imp.json()["name"] == "Udemy — Architecture Cloud Pratique"

        appended = client.post("/udemy/import", json={
            "title": "Architecture Cloud Pratique",
            "chapter_title": "Chapitre 3 — Sécurité IAM",
            "append_document_id": doc_id,
            "transcript": "La gestion des identités IAM applique le principe du moindre privilège sur chaque service cloud.",
        })
        assert appended.status_code == 200, appended.text
        assert appended.json()["pages"] == 3
        preview = client.get(f"/documents/{doc_id}/preview").json()
        assert len(preview["units"]) == 3
        assert preview["units"][2]["title"] == "Chapitre 3 — Sécurité IAM"

        # 3. Direct .vtt subtitle upload strips timestamps cleanly
        vtt = b"WEBVTT\n\n1\n00:00:01.000 --> 00:00:04.000\nBienvenue dans ce cours Udemy sur Docker et Kubernetes.\n"
        up = client.post("/upload", files={"file": ("lesson1.vtt", vtt, "text/vtt")}, data={"language": "fr"})
        assert up.status_code == 200, up.text
        page1 = client.get(f"/documents/{up.json()['id']}/pages/1").json()["text"]
        assert "Docker et Kubernetes" in page1
        assert "-->" not in page1


def test_import_microsoft_certification_course_md102(monkeypatch):
    def fake_json(url, allowed):
        assert allowed == {"learn.microsoft.com"}
        if "type=courses" in url:
            return {
                "courses": [{
                    "uid": "course.md-102t00",
                    "course_number": "MD-102T00",
                    "title": "Gérer et sécuriser les points de terminaison de Microsoft 365 à l’aide d’Intune",
                    "study_guide": [{"uid": "learn.intune.lp1", "type": "learningPath"}],
                }]
            }
        if "type=learningPaths" in url:
            return {"learningPaths": [{"uid": "learn.intune.lp1", "modules": ["learn.intune.m1"]}]}
        return {
            "modules": [{
                "uid": "learn.intune.m1",
                "url": "https://learn.microsoft.com/fr-fr/training/modules/intune-intro/",
            }]
        }

    pages = {
        "/fr-fr/training/modules/intune-intro/": '<h1>Intro Intune</h1><a href="1-overview">Vue ensemble</a>',
        "/fr-fr/training/modules/intune-intro/1-overview": (
            '<meta name="ms.contentlocale" content="fr-fr"><h1>Vue d’ensemble Intune</h1>'
            '<div id="module-unit-content"><p>Microsoft Intune gère et sécurise les points de terminaison Microsoft 365.</p></div>'
        ),
    }
    monkeypatch.setattr(library, "fetch_json_page", fake_json)
    monkeypatch.setattr(
        library,
        "fetch_web_page",
        lambda url, allowed, **kwargs: (None, "text/html", pages[url.removeprefix("https://learn.microsoft.com")]),
    )
    with TestClient(app, base_url="http://localhost") as client:
        res = client.post(
            "/links",
            json={"url": "https://learn.microsoft.com/fr-fr/training/courses/md-102t00", "authorized": True, "language": "fr"},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["name"].startswith("MD-102T00 :")
        assert data["pages"] == 1
        assert "Microsoft Intune" in client.get(f"/documents/{data['id']}/pages/1").json()["text"]


def test_servicenow_rest_api_dpapi_kb_search_and_import(monkeypatch):
    from app import servicenow

    sid = "a" * 32
    def fake_snow_req(config, path, *, timeout=15):
        assert config["instance"] == "dev123456.service-now.com"
        if "sys_idIN" in path:
            return {
                "result": [{
                    "sys_id": sid,
                    "number": {"value": "KB0010001", "display_value": "KB0010001"},
                    "short_description": {"value": "Configurer VPN ServiceNow", "display_value": "Configurer VPN ServiceNow"},
                    "text": {"value": "<h2>Étapes</h2><p>Connectez-vous au portail ITSM pour activer le profil VPN.</p>"},
                }]
            }
        if "sysparm_limit=1&sysparm_fields=sys_id,number" in path:
            return {"result": [{"sys_id": sid, "number": "KB0010001"}]}
        return {
            "result": [{
                "sys_id": {"value": sid},
                "number": {"display_value": "KB0010001"},
                "short_description": {"display_value": "Configurer VPN ServiceNow"},
                "kb_knowledge_base": {"display_value": "IT"},
                "kb_category": {"display_value": "Réseau"},
                "sys_updated_on": {"display_value": "2026-12-01 10:00:00"},
            }]
        }

    monkeypatch.setattr(servicenow, "request_json", fake_snow_req)
    with TestClient(app, base_url="http://localhost") as client:
        # Reject non-ServiceNow hostnames (SSRF protection)
        bad = client.post("/servicenow/config", json={
            "instance": "https://evil.example.com",
            "auth_mode": "basic",
            "username": "admin",
            "secret": "secret123",
        })
        assert bad.status_code == 422

        # Connect and save encrypted config via Windows DPAPI
        ok = client.post("/servicenow/config", json={
            "instance": "dev123456",
            "auth_mode": "basic",
            "username": "admin",
            "secret": "secret123",
        })
        assert ok.status_code == 200, ok.text
        assert ok.json()["instance"] == "dev123456.service-now.com"

        st = client.get("/servicenow/status").json()
        assert st["configured"] is True
        assert st["instance"] == "dev123456.service-now.com"
        assert len(st["tracks"]) >= 5

        # Search KB articles
        kb = client.get("/servicenow/kb?q=VPN").json()
        assert kb["total"] == 1
        assert kb["items"][0]["number"] == "KB0010001"

        # Import KB article into Professeur IA
        imp = client.post("/servicenow/import", json={"sys_ids": [sid]})
        assert imp.status_code == 200, imp.text
        doc_id = imp.json()["id"]
        assert "KB0010001" in imp.json()["name"]
        assert "portail ITSM" in client.get(f"/documents/{doc_id}/pages/1").json()["text"]
        assert client.get(f"/documents/{doc_id}/preview").json()["units"][0]["url"].endswith(sid)

        # Disconnect clears saved DPAPI file
        assert client.delete("/servicenow/config").status_code == 204
        assert client.get("/servicenow/status").json()["configured"] is False
