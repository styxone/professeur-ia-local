"""Recette du tableau SVG, avec synthèse vocale et navigateur simulés."""
import io
import os
import socket
import threading
import time
import wave
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from app import main, media, model


client = TestClient(main.app, base_url="http://127.0.0.1")


def test_interactive_board_assets_are_served():
    page = client.get("/")
    assert page.status_code == 200
    assert 'data-panel="interactiveBoard"' in page.text
    assert 'id="boardSceneLayer"' in page.text
    for asset in ("interactive-board.js", "interactive-board.css", "interactive-board-adapter.js"):
        response = client.get("/assets/" + asset)
        assert response.status_code == 200
        assert len(response.content) > 1000


@pytest.mark.skipif(not os.getenv("PLAYWRIGHT_BROWSER"), reason="Browser channel not configured")
def test_interactive_board_voice_drawing_history_and_export(monkeypatch):
    from playwright.sync_api import expect, sync_playwright
    import uvicorn

    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])
    silence = io.BytesIO()
    with wave.open(silence, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\x00\x00" * 16000 * 3)
    monkeypatch.setattr(media, "windows_speech", lambda action, *args: [] if action == "list" else silence.getvalue())
    monkeypatch.setattr(media, "transcribe", lambda *args: [{"start": 0, "end": 1, "text": "Dessine un cycle avec Observer, Essayer, Mémoriser"}])

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(main.app, log_level="error", proxy_headers=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            limit = time.monotonic() + 10
            while not server.started and time.monotonic() < limit:
                time.sleep(.05)
            assert server.started
            with sync_playwright() as driver:
                name = os.environ["PLAYWRIGHT_BROWSER"]
                browser = driver.chromium.launch(channel=None if name == "chromium" else name,
                                                 args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
                page = browser.new_page(viewport={"width": 1440, "height": 1000}, permissions=["microphone"])
                page.add_init_script("localStorage.setItem('professeur::readingEngine', 'local')")
                errors = []
                failed_assets = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("response", lambda response: failed_assets.append(response.url)
                        if "interactive-board" in response.url and response.status >= 400 else None)
                page.goto(f"http://127.0.0.1:{port}")

                def wait_until(expression, timeout=10):
                    deadline = time.monotonic() + timeout
                    while time.monotonic() < deadline:
                        if page.evaluate(expression):
                            return
                        time.sleep(.05)
                    raise AssertionError("Condition navigateur non satisfaite : " + expression)

                expect(page.locator("#documents")).to_be_enabled(timeout=20000)
                page.locator('[data-panel="interactiveBoard"]').click()
                expect(page.locator("#interactiveBoard")).to_be_visible()
                assert page.evaluate("Boolean(window.ProfesseurBoard)")
                expect(page.locator("#boardSvg")).to_have_css("background-color", "rgb(255, 255, 255)")
                expect(page.locator("#boardColor")).to_have_value("#000000")

                # Un cycle possède de vraies étapes et rejoint immédiatement l’historique.
                page.locator('[data-board-template="cycle"]').click()
                assert page.evaluate("ProfesseurBoard.getScene().kind") == "cycle"
                assert page.evaluate("ProfesseurBoard.getScene().steps.length") == 3
                assert page.evaluate("ProfesseurBoard.getHistory().length") == 1

                # La progression suit le temps du lecteur partagé, pas un minuteur décoratif.
                with page.expect_response(lambda response: response.url.endswith("/speech")) as speech:
                    page.locator("#boardPlayBtn").click()
                assert speech.value.ok
                assert "Commençons par Lire" in speech.value.request.post_data_json["text"]
                wait_until("() => document.getElementById('interactiveBoard').dataset.narrating === 'true'")
                wait_until("() => Number(document.querySelector('#boardSceneLayer [data-step=\"0\"]')?.dataset.progress) > 0.01")
                expect(page.locator("#boardAudioMount #player")).to_be_visible()
                expect(page.locator("#professorAvatarDock")).to_have_class(__import__("re").compile(r"is-speaking"))
                first_progress = page.locator('#boardSceneLayer [data-step="0"]').first.get_attribute("data-progress")
                assert 0 < float(first_progress) < 1
                page.locator("#boardPauseBtn").click()
                expect(page.locator("#interactiveBoard")).to_have_attribute("data-narration-state", "paused")
                assert page.locator("#player").evaluate("player => player.paused")
                paused_progress = page.locator('#boardSceneLayer [data-step="0"]').first.get_attribute("data-progress")
                page.wait_for_timeout(180)
                assert page.locator('#boardSceneLayer [data-step="0"]').first.get_attribute("data-progress") == paused_progress
                page.locator("#boardPauseBtn").click()
                expect(page.locator("#interactiveBoard")).to_have_attribute("data-narration-state", "playing")
                page.locator("#boardStopBtn").click()
                expect(page.locator("#interactiveBoard")).to_have_attribute("data-narration-state", "stopped")
                expect(page.locator("#player")).to_be_hidden()

                # Le formulaire principal reconnaît le graphique sans appeler le tuteur.
                page.locator('[data-panel="tutor"]').click()
                with page.expect_response(lambda response: response.url.endswith("/speech")):
                    page.locator("#question").fill("Graphique en barres : Lecture 40, Pratique 70, Révision 90")
                    page.locator("#questionForm button[type='submit'], #questionForm .primary").first.click()
                wait_until("() => ProfesseurBoard.getScene().kind === 'bars'")
                expect(page.locator("#question")).to_have_value("")
                assert page.evaluate("ProfesseurBoard.getScene().elements.filter(e => e.type === 'bar').map(e => e.value)") == [40, 70, 90]
                page.locator("#boardStopBtn").click()

                # Commande dédiée, annulation et rétablissement par snapshots.
                with page.expect_response(lambda response: response.url.endswith("/speech")):
                    page.locator("#boardCommand").fill("Graphique en courbe : Lecture 10, Pratique 30, Révision 65")
                    page.locator("#boardCommandForm button[type='submit']").click()
                wait_until("() => ProfesseurBoard.getScene().kind === 'line'")
                page.locator("#boardStopBtn").click()
                assert page.evaluate("ProfesseurBoard.getScene().elements.some(e => e.type === 'line-path')")
                page.locator("#boardUndo").click()
                assert page.evaluate("ProfesseurBoard.getScene().kind") == "bars"
                page.locator("#boardRedo").click()
                assert page.evaluate("ProfesseurBoard.getScene().kind") == "line"

                # Dessin libre réel au pointeur.
                page.locator('[data-board-tool="pen"]').click()
                box = page.locator("#boardSvg").bounding_box()
                page.mouse.move(box["x"] + box["width"] * .25, box["y"] + box["height"] * .3)
                page.mouse.down()
                page.mouse.move(box["x"] + box["width"] * .35, box["y"] + box["height"] * .45, steps=6)
                page.mouse.move(box["x"] + box["width"] * .48, box["y"] + box["height"] * .33, steps=6)
                page.mouse.up()
                assert page.evaluate("ProfesseurBoard.getScene().elements.some(e => e.type === 'freehand' && e.d.includes('L'))")

                with page.expect_download() as download:
                    page.locator("#boardExport").click()
                exported = download.value.path().read_text(encoding="utf-8")
                assert download.value.suggested_filename.endswith(".svg")
                assert "<svg" in exported and "boardSceneLayer" in exported and "Lecture" in exported
                svg = ET.fromstring(exported)
                ns = {"svg": "http://www.w3.org/2000/svg"}
                assert svg.find("svg:rect", ns).get("fill") == "#ffffff"
                assert {node.get("fill") for node in svg.findall(".//svg:text", ns)} == {"#000000"}

                # Rechargement : la scène et l’historique local sont conservés.
                history_count = page.evaluate("ProfesseurBoard.getHistory().length")
                assert history_count >= 3
                page.reload()
                expect(page.locator("#documents")).to_be_enabled(timeout=20000)
                page.locator('[data-panel="interactiveBoard"]').click()
                expect(page.locator("#interactiveBoard")).to_be_visible()
                assert page.evaluate("ProfesseurBoard.getHistory().length") == history_count
                assert page.evaluate("ProfesseurBoard.getScene().elements.some(e => e.type === 'freehand')")
                page.locator(".board-history-restore").last.click()
                assert page.evaluate("ProfesseurBoard.getScene().kind") == "cycle"
                page.locator("#boardClear").click()
                assert page.evaluate("ProfesseurBoard.getScene().elements.length") == 0
                assert page.evaluate("ProfesseurBoard.getHistory().length") == history_count
                page.locator("#boardUndo").click()
                assert page.evaluate("ProfesseurBoard.getScene().elements.length") > 0

                # Les questions ordinaires restent destinées au tuteur.
                assert page.evaluate("ProfesseurBoard.handleCommand('Explique-moi simplement la photosynthèse')") is False
                assert page.evaluate("ProfesseurBoard.handleCommand('Crée un quiz sur ce chapitre')") is False
                assert page.evaluate("ProfesseurBoard.handleCommand('Explique le cycle de l’eau')") is False

                # Une narration courte arrivée à son terme révèle tout et conserve l’état « complete ».
                page.locator("#boardCommand").fill("Écris « À retenir » sur le tableau")
                page.locator("#boardCommandForm button[type='submit']").click()
                wait_until("() => document.getElementById('interactiveBoard').dataset.narrationState === 'complete'", timeout=8)
                assert page.evaluate("ProfesseurBoard.getScene().elements.some(e => e.type === 'text' && e.label.includes('À retenir'))")
                assert page.evaluate("[...document.querySelectorAll('#boardSceneLayer .board-element')].every(e => e.dataset.progress === '1.000')")

                # Le microphone principal achemine aussi une commande explicite vers le tableau.
                page.locator('[data-panel="tutor"]').click()
                page.locator("#mic").click()
                expect(page.locator("#mic")).to_have_text("Terminer l’enregistrement")
                page.wait_for_timeout(250)
                with page.expect_response(lambda response: response.url.endswith("/speech")), \
                     page.expect_response(lambda response: response.url.endswith("/transcribe")):
                    page.locator("#mic").click()
                wait_until("() => ProfesseurBoard.getScene().kind === 'cycle'")
                assert page.evaluate("ProfesseurBoard.getScene().elements.filter(e => e.type === 'cycle-node').map(e => e.label)") == ["Observer", "Essayer", "Mémoriser"]
                page.locator("#boardStopBtn").click()

                # Le canevas et ses commandes restent dans le panneau à largeur mobile.
                page.set_viewport_size({"width": 390, "height": 844})
                expect(page.locator("#boardSvg")).to_be_visible()
                assert page.locator("#interactiveBoard").evaluate("panel => panel.scrollWidth <= panel.clientWidth + 1")
                assert page.locator("#boardSvg").bounding_box()["width"] <= page.locator("#interactiveBoard").bounding_box()["width"]
                assert errors == []
                assert failed_assets == []
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
