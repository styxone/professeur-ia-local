"""Run with PLAYWRIGHT_BROWSER=msedge or chromium on the Windows test host."""
import io
import json
import os
import re
import socket
import threading
import time
import wave

import pytest

from app import core, main, media, model
from test_app import make_pdf


@pytest.mark.skipif(not os.getenv("PLAYWRIGHT_BROWSER"), reason="Browser channel not configured")
def test_study_workflow_in_browser(monkeypatch):
    from playwright.sync_api import expect, sync_playwright
    import uvicorn

    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])
    monkeypatch.setattr(core, "generate", lambda prompt: "**Étape 1** : Azure est une plateforme cloud. [Page 1] [[EXERCICE]] Pourquoi ?")
    monkeypatch.setattr(core, "generate_json", lambda prompt, schema: json.dumps({"kind": "diagram", "title": "Azure et Cloud", "page": 1,
        "items": [{"label": "Azure", "detail": "Plateforme", "icon": "compute"}, {"label": "Cloud", "detail": "Service", "icon": "network"}],
        "links": [{"from": 1, "to": 2, "label": "fournit"}]}
        if "kind" in schema.get("properties", {}) or "properties" not in schema else {"items": [
        {"question": f"Question {i} ?", "correct_answer": "Cloud", "distractors": ["Livre", "Ville"],
         "explanation": "Azure est une plateforme cloud.", "page": 1}
        for i in range(1, schema["properties"]["items"]["maxItems"] + 1)
    ]}))
    silence = io.BytesIO()
    with wave.open(silence, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\x00\x00" * 16000)
    from app import remote_tts
    monkeypatch.setattr(remote_tts, "edge_available", lambda: False)
    monkeypatch.setattr(media, "windows_speech", lambda action, *args: [] if action == "list" else silence.getvalue())
    from app import library
    monkeypatch.setattr(library, "_local_fallback_voice", lambda language, requested="": "")
    monkeypatch.setattr(media, "transcribe", lambda *args: [{"start": 0, "end": 1, "text": "Question au microphone"}])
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
                page = browser.new_page(viewport={"width": 1200, "height": 900}, permissions=["microphone"])
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{port}")
                expect(page.locator("#documents")).to_be_enabled(timeout=20000)
                expect(page.get_by_role("heading", name="Espace d’étude")).to_be_visible()
                page.get_by_text("Paramètres et données", exact=True).click()
                page.locator("#onlineProvider").select_option("gemini")
                expect(page.locator("#geminiKey")).to_have_attribute("type", "password")
                page.locator("#onlineProvider").select_option("")
                expect(page.locator("#geminiKey")).to_be_hidden()
                page.locator("#applySettings").click()
                expect(page.locator("#applyStatus")).to_have_text("Paramètres appliqués.")
                expect(page.locator("#rememberGeminiStudy")).not_to_be_checked()
                expect(page.locator("#rememberGeminiReading")).not_to_be_checked()
                page.locator("#rememberGeminiStudy").check()
                page.locator("#rememberGeminiReading").check()
                page.locator("#applySettings").click()
                page.reload()
                expect(page.locator("#documents")).to_be_enabled(timeout=20000)
                page.get_by_text("Paramètres et données", exact=True).click()
                expect(page.locator("#rememberGeminiStudy")).to_be_checked()
                expect(page.locator("#rememberGeminiReading")).to_be_checked()
                assert page.evaluate("""() => {
                    state.settings.online.gemini = true;
                    state.settings.gemini_read_aloud = true;
                    localStorage.setItem(preference("onlineProvider"), "gemini");
                    localStorage.setItem(preference("readingEngine"), "gemini");
                    const original = window.confirm;
                    try {
                      window.confirm = () => { throw Error("Unexpected consent prompt"); };
                      return remote() && readingOptions().engine === "gemini";
                    } finally {
                      window.confirm = original;
                      localStorage.removeItem(preference("onlineProvider"));
                      localStorage.removeItem(preference("readingEngine"));
                      state.settings.online.gemini = false;
                      state.settings.gemini_read_aloud = false;
                      refreshSettings();
                    }
                }""")
                page.locator("#rememberGeminiStudy").uncheck()
                page.locator("#rememberGeminiReading").uncheck()
                page.locator("#applySettings").click()
                page.locator("#closeSettingsDialog").click()
                library = page.locator("main > aside").bounding_box()
                classroom = page.locator(".classroom").bounding_box()
                navigation = page.locator(".study-nav").bounding_box()
                assert library["x"] < classroom["x"] < navigation["x"]
                # The right dock is one vertical column of equal buttons, whatever CSS layout the theme uses.
                tools = page.locator(".study-nav > button[data-panel]").evaluate_all(
                    """buttons => buttons.map(button => {
                         const box = button.getBoundingClientRect();
                         return {x: Math.round(box.x), right: box.right, y: box.y, bottom: box.bottom}; })""")
                assert len(tools) >= 5 and len({(tool["x"], round(tool["right"])) for tool in tools}) == 1, tools
                assert all(above["bottom"] <= below["y"] for above, below in zip(tools, tools[1:])), tools
                assert navigation["x"] <= tools[0]["x"]
                assert tools[0]["right"] <= navigation["x"] + navigation["width"]
                page.locator("#file").set_input_files({"name": "cours.pdf", "mimeType": "application/pdf",
                                                       "buffer": make_pdf()})
                page.get_by_role("button", name="Importer le fichier").click()
                expect(page.locator("#sourceMeta")).to_have_text("cours.pdf")
                expect(page.locator("#pdfImage")).to_be_visible()
                page.set_viewport_size({"width": 1500, "height": 900})
                nav = page.locator(".study-nav").bounding_box()
                workspace = page.locator(".classroom").bounding_box()
                assert 0 <= workspace["y"] - (nav["y"] + nav["height"]) <= 24
                page.set_viewport_size({"width": 1200, "height": 900})
                page.wait_for_function("document.getElementById('pdfImage').naturalWidth > 0")
                expect(page.locator(".answer")).to_contain_text("plateforme cloud")
                expect(page.locator(".lesson-visual figcaption")).to_have_text("Azure et Cloud")
                expect(page.locator("#level")).to_have_value("beginner")
                page.reload()
                expect(page.locator("#sessions option")).to_have_count(2)
                page.locator("#sessions").select_option(index=1)
                expect(page.locator(".learner")).to_contain_text("part de zéro")
                page.locator(".answer + .citations").get_by_role("button", name="1", exact=True).click()
                expect(page.get_by_role("dialog")).to_contain_text("Azure")
                page.get_by_role("button", name="Fermer", exact=True).click()
                page.locator("#requestVisual").click()
                expect(page.locator(".lesson-visual figcaption")).to_have_count(2)
                visual = page.locator("#conversation .concept-visual").last
                expect(visual.locator(".concept-icon")).to_have_count(2)
                page.wait_for_function("document.querySelector('#conversation .concept-icon use')?.getBBox().width > 0")
                assert page.evaluate("labels => labels.map(label => courseIcon({label}))",
                                     ["Authentification", "Flexibilité", "Ligne de commande",
                                      "Photosynthèse", "DNA", "Justice"]) == [
                    "lock", "git-fork", "terminal", "leaf", "dna", "scale"
                ]
                visual.get_by_role("button", name="Cloud", exact=True).click()
                expect(visual.locator(".concept-explanation p")).to_have_text("Service")
                expect(visual.get_by_role("button", name="Cloud", exact=True)).to_have_attribute("aria-pressed", "true")
                visual.get_by_role("button", name="Agrandir le visuel").click()
                expanded = page.locator("#illustrationDialog")
                expect(expanded.locator(".concept-explanation p")).to_have_text("Service")
                expanded.get_by_role("button", name="Azure", exact=True).click()
                expect(expanded.locator(".concept-explanation p")).to_have_text("Plateforme")
                page.keyboard.press("Escape")
                expect(expanded).to_be_hidden()
                expect(visual.locator(".concept-explanation p")).to_have_text("Service")
                expect(page.locator("#requestIllustration, #readerIllustrateBtn")).to_have_count(0)
                page.evaluate("""async () => {
                    await sendTutor("question", "Illustre la notion principale de la page affichée.", [], true, false, true);
                }""")
                architecture = page.locator(".lesson-illustration canvas")
                expect(architecture).to_be_visible()
                expect(architecture).to_have_attribute("width", "1400")
                assert architecture.evaluate("(canvas) => canvas.getContext('2d').getImageData(20, 20, 1, 1).data[3]") == 255
                with page.expect_download() as image_download:
                    page.locator(".lesson-illustration > .actions").first.locator("button").last.click()
                assert image_download.value.path().read_bytes().startswith(b"\x89PNG")
                assert page.evaluate("""() => {
                    const chapters = [{start:1,end:3,title:"Cover"}, {start:4,end:12,title:"Introduction"},
                                      {start:13,end:25,title:"Cloud"}];
                    return [lessonStart(chapters, 1), lessonStart(chapters, 7), lessonStart(chapters, 13)];
                }""") == [{"index": 1, "firstPage": None}, {"index": 1, "firstPage": 7},
                           {"index": 2, "firstPage": 13}]
                expect(page.locator("#autoRead")).not_to_be_checked()
                page.evaluate("""() => document.addEventListener("playing", event => {
                    if (event.target instanceof HTMLMediaElement) document.body.dataset.lessonPlayed = "yes";
                }, true)""")
                page.evaluate("() => { void run(() => new Promise(resolve => { window.finishImport = resolve; })); }")
                with page.expect_response(lambda response: response.url.endswith("/speech")) as lesson_speech:
                    page.locator("#lesson").click()
                    expect(page.locator("#status")).to_contain_text("La leçon démarrera")
                    page.evaluate("() => window.finishImport()")
                assert lesson_speech.value.ok
                expect(page.locator("body")).to_have_attribute("data-lesson-played", "yes")
                expect(page.locator("main")).to_have_class(re.compile(r"sidebar-collapsed"))
                expect(page.locator("main")).to_have_class(re.compile(r"right-collapsed"))
                expect(page.locator("#interactiveBoard")).to_be_visible()
                page.locator("#boardReturn").click()
                expect(page.locator("#interactiveBoard")).to_be_hidden()
                # Leaving the board opens the study panel again, whatever the lesson had collapsed.
                expect(page.locator("main")).not_to_have_class(re.compile(r"right-collapsed"))
                if page.locator("#focusCourseBtn").get_attribute("aria-pressed") == "true":
                    page.locator("#focusCourseBtn").click()
                if page.locator("#stopSpeak").is_visible():
                    page.locator("#stopSpeak").click()
                if not page.locator('[data-panel="quiz"]').is_visible():
                    page.locator("#toggleRightPanel").click()
                page.locator('[data-panel="quiz"]').click()
                page.locator("#createQuiz").click()
                expect(page.locator("#quizQuestions fieldset")).to_have_count(4)
                for choice in page.locator("#quizQuestions fieldset").all():
                    choice.get_by_role("radio", name="Cloud").check()
                page.locator("#submitQuiz").click()
                expect(page.locator("#quizResults")).to_be_visible()
                page.locator('[data-panel="tutor"]').click()
                page.locator("#autoRead").check()
                page.locator("#mic").click()
                expect(page.locator("#mic")).to_have_text("Terminer l’enregistrement")
                page.wait_for_timeout(250)
                with page.expect_response(lambda response: response.url.endswith("/speech")) as speech:
                    page.locator("#mic").click()
                assert speech.value.ok
                narrated = speech.value.request.post_data_json["text"]
                assert "Étape 1" in narrated and "*" not in narrated
                expect(page.get_by_text("Question au microphone", exact=True)).to_be_visible()
                assert speech.value.request.post_data_json["rate"] == 0.9
                expect(page.locator("#player")).to_have_js_property("playbackRate", 1)
                if page.locator("#stopSpeak").is_visible():
                    page.locator("#stopSpeak").click()
                page.evaluate("""() => {
                    let frames = 0;
                    AnalyserNode.prototype.getFloatTimeDomainData = samples => {
                        samples.fill(window.interruptFrames-- > 0 || ++frames <= 5 ? 0.05 : 0);
                    };
                }""")
                if page.locator("#reader").is_visible():
                    page.locator("#toggleReader").click()
                expect(page.locator("#reader")).to_be_hidden()
                page.locator('[data-panel="voiceRoom"]').click()
                dashboard_requests = []
                def hold_dashboard(route):
                    dashboard_requests.append(route)
                page.route("**/study/" + page.locator("#documents").input_value(), hold_dashboard)
                with page.expect_response(lambda response: response.url.endswith("/speech")) as voice_reply:
                    page.locator("#voiceConversation").click()
                assert voice_reply.value.ok
                assert dashboard_requests, "Speech must finish while dashboard refresh is still pending"
                for request in dashboard_requests:
                    request.continue_()
                page.unroute("**/study/" + page.locator("#documents").input_value(), hold_dashboard)
                expect(page.locator("#voicePreparation")).to_have_js_property("value", 2)
                expect(page.locator("#reader")).to_be_visible()
                assert "[[EXERCICE]]" not in voice_reply.value.request.post_data_json["text"]
                assert "Pourquoi" not in voice_reply.value.request.post_data_json["text"]
                page.wait_for_function("!document.getElementById('player').paused")
                page.evaluate("window.interruptFrames = 8")
                expect(page.locator("#voiceState")).to_contain_text("Le professeur répond")
                expect(page.locator("#voiceState")).to_have_text("Professeur prêt. Je vous écoute…", timeout=5000)
                with page.expect_request(lambda request: request.url.endswith("/study/tutor")) as follow_up:
                    page.evaluate("window.interruptFrames = 8")
                assert follow_up.value.post_data_json["conversational"] is True
                assert follow_up.value.post_data_json["question"] == "Question au microphone"
                page.locator("#voiceConversation").click()
                expect(page.locator("#voiceState")).to_have_text("Conversation terminée.")
                page.locator("#voiceQuestion").fill("Peux-tu reformuler ?")
                page.locator("#voiceQuestionForm button").click()
                expect(page.locator("#voiceTranscript .learner").last).to_have_text("Peux-tu reformuler ?")
                page.evaluate("""() => {
                    window.followedPages = [];
                    window.followedTurns = 0;
                    const scroll = Element.prototype.scrollIntoView;
                    Element.prototype.scrollIntoView = function (...args) {
                        if (this.parentElement?.id === "voiceTranscript") window.followedTurns++;
                        return scroll.apply(this, args);
                    };
                    preview = {...preview, pages: 3};
                    const original = displayPage;
                    displayPage = page => {
                        window.followedPages.push(page);
                        return original(page);
                    };
                    document.getElementById("pageNumber").value = 2;
                }""")
                if page.locator("#interactiveBoard").is_visible():
                    page.locator("#boardReturn").click()
                if not page.locator('[data-panel="voiceRoom"]').is_visible():
                    page.locator("#toggleRightPanel").click()
                page.locator('[data-panel="voiceRoom"]').click()
                page.locator("#followConversationLesson").click()
                expect(page.locator("#followConversationLesson")).to_have_text("Expliquer le cours page par page", timeout=45000)
                assert page.evaluate("window.followedPages") == [2, 3]
                assert page.evaluate("window.followedTurns") == 2
                # Full-width reading shows the page: hidden panels used to keep their grid column (2 px page).
                assert page.locator("#reader").bounding_box()["width"] > 800
                page.locator("#focusCourseBtn").click()
                page.evaluate("state.settings.online.gemini = true")
                page.locator("#voiceEngine").select_option("gemini")
                page.locator("#voiceConversation").click()
                expect(page.locator("#voiceState")).to_contain_text("Autorise")
                page.locator("#liveConsent").check()
                events = [
                    {"type": "question", "value": "Question en ligne"},
                    {"type": "audio", "value": "AAAAAA=="},
                    {"type": "complete", "value": None},
                ]
                page.route("**/study/tutor/live", lambda route: route.fulfill(
                    content_type="application/x-ndjson",
                    body="".join(json.dumps(event) + "\n" for event in events),
                ))
                with page.expect_response(lambda response: response.url.endswith("/study/tutor/live")) as live_reply:
                    page.locator("#voiceConversation").click()
                    page.evaluate("window.interruptFrames = 8")
                assert live_reply.value.ok
                expect(page.locator("#voiceState")).to_contain_text("Je vous écoute.")
                page.locator("#voiceConversation").click()
                expect(page.locator("#liveConsent")).not_to_be_checked()
                page.get_by_role("button", name="Quiz", exact=True).click()
                page.get_by_role("button", name="Nouveau quiz").click()
                expect(page.get_by_text("Question 1 ?", exact=False)).to_be_visible()
                expect(page.get_by_text("Corrigé", exact=False)).to_have_count(0)
                for radio in page.get_by_role("radio", name="Cloud", exact=True).all():
                    radio.check()
                page.get_by_role("button", name="Remettre mes réponses").click()
                expect(page.locator("#quizResults .quiz-score-banner")).to_have_text("4 / 4 (100 %)")
                expect(page.locator("#quizResults .debrief-score-pill")).to_have_text("4 / 4 · 100 %")
                expect(page.locator("#quizResults .quiz-correct")).to_have_text(["Correct"] * 4)
                # The language change re-renders the dashboard asynchronously (it reloads the
                # documents, then the dashboard). Wait until that refresh has finished before the
                # synthetic quiz below is injected, or a late refresh can replace it (R8C-NEW-23).
                page.evaluate("""() => { const original = window.loadDashboard; window.__dashboardPending = 0;
                  window.loadDashboard = async (...args) => { window.__dashboardPending += 1;
                    try { return await original(...args); } finally { window.__dashboardPending -= 1; } }; }""")
                page.locator("#language").select_option("en")
                expect(page.locator("#quizResults .quiz-correct")).to_have_text(["True"] * 4)
                page.wait_for_function("() => window.__dashboardPending === 0")
                expect(page.get_by_role("heading", name="Study workspace")).to_be_visible()
                page.get_by_role("button", name="Progress", exact=True).click()
                # Two four-question quizzes were graded above.
                expect(page.get_by_text("8/8", exact=True)).to_be_visible()
                page.evaluate("""() => showQuiz({result:{correct:0,total:1,answers:[0],
                  details:[{question:"Example", options:["No","Yes"], answer:1, explanation:"Example", page:1}]}})""")
                expect(page.locator("#quizResults .quiz-incorrect")).to_have_text("False")
                page.get_by_role("button", name="Summary", exact=True).click()
                page.locator("#summaryIllustration").check()
                page.locator("#generateSummary").click()
                expect(page.locator("#summaryResults .script")).to_contain_text("plateforme cloud")
                expect(page.locator("#summaryResults canvas")).to_be_visible()
                # Owner, 26 Dec 2026: the summary's actions stand beside its text, in the same studio.
                summary_studio = page.locator("#summaryPane")
                with page.expect_response(lambda response: response.url.endswith("/speech")) as summary_audio:
                    summary_studio.get_by_role("button", name="Read summary aloud").click()
                assert summary_audio.value.ok
                assert "plateforme cloud" in summary_audio.value.request.post_data_json["text"]
                assert "[Page 1]" not in summary_audio.value.request.post_data_json["text"]
                assert summary_audio.value.request.post_data_json["rate"] == 0.9
                expect(summary_studio.locator(".summary-player audio")).to_be_visible()
                summary_studio.get_by_role("button", name="Stop audio").click()
                page.locator("#summaryResults").get_by_role("button", name="Enlarge illustration").click()
                illustration_dialog = page.locator("#fullscreenVisualStage")
                expect(illustration_dialog.locator("canvas")).to_be_visible()
                illustration_dialog.get_by_role("button", name="✕ Back to course", exact=True).click()
                expect(illustration_dialog).to_be_hidden()
                page.get_by_role("button", name="Mind map", exact=True).click()
                page.locator("#generateMindmap").click()
                # Owner, 27 Dec 2026: the drawing carries the title and the links, and each step is a
                # readable card below it, in order. A new map opens large.
                map_dialog = page.locator("#mindmapDialog")
                expect(map_dialog).to_be_visible()
                expect(map_dialog.get_by_role("img", name="Azure et Cloud", exact=True)).to_be_visible()
                assert map_dialog.locator(".mindmap-visual-canvas").evaluate("""canvas => {
                    const pixels = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height).data;
                    const seen = new Set();
                    for (let i = 0; i < pixels.length; i += 4000) seen.add(pixels[i] + "," + pixels[i + 1] + "," + pixels[i + 2]);
                    return seen.size > 20; }"""), "The mind map drawing is empty"
                map_dialog.get_by_role("button", name="Return to panel", exact=True).click()
                expect(map_dialog).to_be_hidden()
                expect(page.locator("#mindmapResults").get_by_role("img", name="Azure et Cloud", exact=True)).to_be_visible()
                branch = page.locator("#mindmapResults .mindmap-branches details").first
                branch.locator("summary").click()
                expect(branch.locator("p").first).to_have_text("Plateforme")
                expect(branch.locator("p").first).to_be_visible()
                branch.locator("summary").click()
                expect(branch.locator("p").first).to_be_hidden()
                page.locator("#mindmapResults").get_by_role("button", name="Expand", exact=True).click()
                expect(map_dialog).to_be_visible()
                expect(map_dialog.locator(".mindmap-node-icon")).to_have_count(2)
                expect(map_dialog.locator(".mindmap-node-label")).to_have_text(["Azure", "Cloud"])
                first, second = [card.bounding_box() for card in map_dialog.locator(".mindmap-step-cards > li").all()]
                assert first["x"] + first["width"] <= second["x"] or first["y"] + first["height"] <= second["y"]
                map_dialog.get_by_role("button", name="Expand all").click()
                expect(map_dialog.locator(".mindmap-branches details[open]")).to_have_count(2)
                map_dialog.get_by_role("button", name="Collapse all").click()
                expect(map_dialog.locator(".mindmap-branches details[open]")).to_have_count(0)
                drawn = map_dialog.locator(".mindmap-visual-canvas").bounding_box()["width"]
                map_dialog.get_by_role("button", name="Zoom in").click()
                expect(map_dialog.locator(".mindmap-tree")).to_have_attribute("data-zoom", "125")
                assert map_dialog.locator(".mindmap-visual-canvas").bounding_box()["width"] > drawn * 1.2
                zoom_out = map_dialog.get_by_role("button", name="Zoom out")
                for _ in range(4):
                    zoom_out.click()
                expect(map_dialog.locator(".mindmap-tree")).to_have_attribute("data-zoom", "50")
                expect(zoom_out).to_be_disabled()
                map_dialog.get_by_role("button", name="Return to panel", exact=True).click()
                expect(map_dialog).to_be_hidden()
                page.route("**/chapters", lambda route: route.fulfill(json=[
                    {"start": 1, "end": 1, "title": "Introduction"},
                    {"start": 1, "end": 2, "title": "Azure"},
                ]))
                page.reload()
                expect(page.locator("#documents")).to_be_enabled(timeout=20000)
                expect(page.locator("#interactiveBoard")).to_be_hidden()
                if not page.locator('[data-panel="mindmap"]').is_visible():
                    page.locator("#toggleRightPanel").click()
                page.get_by_role("button", name="Mind map", exact=True).click()
                expect(page.locator("#mindmapResults").get_by_role("img", name="Azure et Cloud", exact=True)).to_be_visible()
                page.get_by_role("button", name="Quiz", exact=True).click()
                expect(page.locator("#quizChapter option")).to_have_count(2)
                page.locator("#createChapterQuiz").click()
                expect(page.locator("#chapterQuizTitle")).to_contain_text("Introduction")
                expect(page.locator("#nextChapterQuiz")).to_be_hidden()
                for radio in page.locator("#quizQuestions").get_by_role("radio", name="Cloud", exact=True).all():
                    radio.check()
                page.locator("#submitQuiz").click()
                with page.expect_request(lambda request: request.url.endswith("/study/quizzes")) as next_quiz:
                    page.locator("#nextChapterQuiz").click()
                assert next_quiz.value.post_data_json["chapter"] == {"start": 1, "end": 2, "title": "Azure"}
                expect(page.locator("#chapterQuizTitle")).to_contain_text("Azure")
                page.set_viewport_size({"width": 390, "height": 800})
                assert page.evaluate("document.documentElement.scrollWidth") <= 390
                assert page.locator(".study-nav").bounding_box()["y"] < page.locator(".classroom").bounding_box()["y"]
                assert errors == []
                browser.close()
        finally:
            server.should_exit = True
            thread.join(10)


@pytest.mark.skipif(not os.getenv("PLAYWRIGHT_BROWSER"), reason="Browser channel not configured")
def test_microsoft_learn_catalog_in_browser(monkeypatch):
    from playwright.sync_api import expect, sync_playwright
    import uvicorn

    from app import learn_import, library

    learn_import._CATALOG_MEMORY.clear()
    monkeypatch.setattr(model, "tags", lambda: ["gemma3:4b"])
    monkeypatch.setattr(media, "windows_speech", lambda action, *args: [])
    sample_catalog = {
        "products": [{"id": "azure", "name": "Azure"}, {"id": "dotnet", "name": ".NET"}],
        "roles": [{"id": "administrator", "name": "Administrateur"}],
        "levels": [{"id": "beginner", "name": "Débutant"}],
        "learningPaths": [
            {
                "uid": "learn.azure.az900",
                "title": "Principes de base de Microsoft Azure",
                "summary": "Apprendre le cloud computing en français gratuitement.",
                "url": "https://learn.microsoft.com/fr-fr/training/paths/azure-fundamentals/",
                "duration_in_minutes": 150,
                "number_of_children": 1,
                "levels": ["beginner"],
                "products": ["azure"],
                "roles": ["administrator"],
                "popularity": 0.99,
                "modules": ["learn.azure.cloud"],
            },
        ],
        "modules": [
            {
                "uid": "learn.azure.cloud",
                "title": "Décrire le cloud computing",
                "summary": "Comprendre les notions de base du cloud Azure.",
                "url": "https://learn.microsoft.com/fr-fr/training/modules/describe-cloud-compute/",
                "duration_in_minutes": 40,
                "number_of_children": 1,
                "levels": ["beginner"],
                "products": ["azure"],
                "roles": ["administrator"],
                "popularity": 0.91,
            },
        ],
    }
    pages = {
        "/fr-fr/training/modules/describe-cloud-compute/":
            '<h1>Décrire le cloud computing</h1><a href="intro">Introduction</a>',
        "/fr-fr/training/modules/describe-cloud-compute/intro":
            '<meta name="ms.contentlocale" content="fr-fr"><h1>Introduction au cloud</h1>'
            '<div id="module-unit-content"><p>Azure est un service cloud gratuit à apprendre.</p></div>',
    }
    monkeypatch.setattr(library, "fetch_json_page", lambda url, allowed: sample_catalog)
    monkeypatch.setattr(
        library,
        "fetch_web_page",
        lambda url, allowed, **kwargs: (
            (None, "text/html", "") if "youtube.com" in url
            else (None, "text/html", pages[url.removeprefix("https://learn.microsoft.com")])
        ),
    )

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
                browser = driver.chromium.launch(channel=None if name == "chromium" else name)
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{port}")
                expect(page.locator("#documents")).to_be_enabled(timeout=20000)

                page.locator('[data-panel="msLearn"]').click()
                expect(page.locator("#msLearn")).to_be_visible()
                expect(page.locator(".ms-card")).to_have_count(2)
                expect(page.locator("#msLearnMeta")).to_contain_text("2 formations gratuites en français")

                # Expand path modules and click Import -> Video-or-AI choice modal appears for Cloud Computing
                page.locator(".ms-card").first.get_by_role("button", name="Modules (1)").click()
                expect(page.locator("#msLearnPathBanner")).to_be_visible()
                expect(page.locator(".ms-card")).to_have_count(1)
                page.locator(".ms-card").first.get_by_role("button", name="Importer et étudier").click()
                expect(page.locator("#courseModeDialog")).to_be_visible(timeout=10000)
                expect(page.locator("#courseModeQuestion")).to_contain_text("vidéo")
                page.locator("#chooseCourseVideoBtn").click()
                expect(page.locator("#readerYoutubeDock")).to_be_visible()
                expect(page.locator("#readerYoutubeIframe")).to_have_attribute("src", re.compile(r"youtube-nocookie\.com/embed/"))
                page.locator("#readerYoutubeSwitchAiBtn").click()
                expect(page.locator("#tutor")).to_be_visible(timeout=15000)
                expect(page.locator("#sourceMeta")).to_have_text("Décrire le cloud computing")
                expect(page.locator("#reader")).to_be_visible()
                expect(page.locator("#pdfText")).to_contain_text("Azure est un service cloud gratuit")

                # Returning to Formation Microsoft marks the imported course as ready to open
                page.locator("#openMsLearn").click()
                expect(page.locator(".ms-card .ms-open-imported")).to_be_visible()

                # Right-menu Google button opens Formation Google (including Google Cloud Computing)
                page.locator("#navGoogleLearn").click()
                expect(page.locator("#msLearnTitle")).to_contain_text("Formation Google")
                expect(page.locator(".ms-card")).to_have_count(24)
                expect(page.locator("#msLearnGrid")).to_contain_text("Google Cloud Computing")
                page.locator("#msLearnQuery").fill("Machine Learning")
                expect(page.locator(".ms-card").first).to_contain_text("Machine Learning")

                # Switching to Open Source tab shows Python / MDN / Kubernetes / Git
                page.locator('[data-learn-platform="open"]').click()
                expect(page.locator(".ms-card")).to_have_count(11)
                expect(page.locator("#msLearnGrid")).to_contain_text("Python 3")

                # Right-menu Udemy button opens Mes cours Udemy and imports a transcript cleanly
                page.locator('[data-panel="udemyPane"]').click()
                expect(page.locator("#udemyPane")).to_be_visible()
                page.locator("#udemyCourseTitle").fill("Docker Pratique")
                page.locator("#udemyTranscript").fill(
                    "## Chapitre 1 — Conteneurs\nDocker isole chaque application avec ses dépendances dans un conteneur léger."
                )
                page.locator("#udemyImportForm button[type='submit']").click()
                expect(page.locator("#tutor")).to_be_visible(timeout=15000)
                expect(page.locator("#sourceMeta")).to_have_text("Udemy — Docker Pratique")
                expect(page.locator("#pdfText")).to_contain_text("Docker isole chaque application")

                # Right-menu ServiceNow button opens ServiceNow API & tracks panel + compact icon-rail toggle works
                page.locator('[data-panel="servicenowPane"]').click()
                expect(page.locator("#servicenowPane")).to_be_visible()
                expect(page.locator("#snowTracksGrid .ms-card").first).to_contain_text("ServiceNow CSA")
                page.locator("#toggleNavIcons").click()
                expect(page.locator(".study-nav")).to_have_class(re.compile(r"is-icons-only"))
                page.locator("#toggleNavIcons").click()

                # Mobile viewport stays overflow-free
                page.set_viewport_size({"width": 390, "height": 800})
                assert page.evaluate("document.documentElement.scrollWidth") <= 390
                assert errors == []
                browser.close()
        finally:
            server.should_exit = True
            thread.join(10)


@pytest.mark.skipif(not os.getenv("PLAYWRIGHT_BROWSER"), reason="Browser channel not configured")
def test_emerald_studio_notes_summary_podcast_cards_and_malleable_layout(monkeypatch):
    from playwright.sync_api import expect, sync_playwright
    import uvicorn

    monkeypatch.setattr(model, "tags", lambda: ["gemma3:4b"])
    monkeypatch.setattr(
        core,
        "generate",
        lambda prompt: "## Introduction\nAzure est une plateforme cloud [Page 1].\n\n## Services\nCalcul et stockage cloud [Page 1].",
    )
    # Deterministic schema call: avoid cold-start loading of the real gemma3:4b
    # model for the visual JSON (this test covers UI layout, not model latency).
    monkeypatch.setattr(core, "generate_json", lambda prompt, schema: json.dumps({
        "kind": "diagram", "title": "Azure et Cloud", "page": 1,
        "items": [{"label": "Azure", "detail": "Plateforme cloud", "icon": "compute"},
                  {"label": "Cloud", "detail": "Service", "icon": "network"}]}))
    monkeypatch.setattr(media, "windows_speech", lambda action, *args: [])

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
                browser = driver.chromium.launch(channel=None if name == "chromium" else name)
                page = browser.new_page(viewport={"width": 1360, "height": 900})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{port}")
                expect(page.locator("#documents")).to_be_enabled(timeout=20000)
                expect(page.locator("html")).to_have_attribute("data-theme", "originkit")
                expect(page.locator("#professorAvatarDock")).to_be_hidden()
                page.locator("#themeSelect").select_option("emerald")
                expect(page.locator("html")).to_have_attribute("data-theme", "emerald")
                page.locator("#themeSelect").select_option("originkit")
                expect(page.locator("html")).to_have_attribute("data-theme", "originkit")

                # Malleable sidebar fold + wide mode
                page.locator("#toggleSidebar").click()
                expect(page.locator("main")).to_have_class(re.compile(r"sidebar-collapsed"))
                page.locator("#toggleSidebar").click()
                page.locator("#toggleWideMode").click()
                expect(page.locator("body")).to_have_class(re.compile(r"wide-layout"))

                # Upload PDF and wait for automatic beginner lesson to complete
                page.locator("#file").set_input_files({"name": "azure.pdf", "mimeType": "application/pdf", "buffer": make_pdf()})
                page.get_by_role("button", name="Importer le fichier").click()
                expect(page.locator("#sourceMeta")).to_have_text("azure.pdf", timeout=15000)
                expect(page.locator(".answer")).to_contain_text("plateforme cloud", timeout=45000)
                expect(page.locator("#documents")).to_be_enabled(timeout=15000)

                # Chat with AI toggle sends source_mode="ai" and illuminates active reader teaching banner
                page.locator("#chatModeAi").click()
                page.locator("#question").fill("Explique le cloud librement")
                with page.expect_request(lambda req: req.url.endswith("/study/tutor")) as ai_req:
                    page.locator("#questionForm button.primary").click()
                assert ai_req.value.post_data_json["source_mode"] == "ai"
                expect(page.locator("#readerTeachingBanner")).to_be_visible()

                # Retractable right panel & Course focus mode center the reader in large view
                page.locator("#focusCourseBtn").click()
                expect(page.locator("main")).to_have_class(re.compile(r"sidebar-collapsed"))
                expect(page.locator("main")).to_have_class(re.compile(r"right-collapsed"))
                expect(page.locator("#reader")).to_be_visible()
                expect(page.locator("#readerContinueBtn")).to_be_visible()
                page.locator("#focusCourseBtn").click()
                expect(page.locator(".classroom")).to_be_visible()

                # Notes tab: apply template, save & convert to flashcards
                page.locator('[data-panel="notesPane"]').click()
                expect(page.locator("#notesPane")).to_be_visible()
                page.locator('[data-note-tpl="course"]').click()
                expect(page.locator("#noteTitle")).to_have_value("Fiche de cours")
                page.locator("#noteContent").fill("Q: C'est quoi Azure ?\nR: Un cloud Microsoft.")
                page.locator("#convertNoteToCards").click()
                expect(page.locator("#noteStatus")).to_contain_text("1 fiche")

                # Cards tab: verify coverage bar, manual card & browse all cards
                page.locator('[data-panel="cards"]').click()
                expect(page.locator("#cardsDeckSummary")).to_be_visible()
                page.locator("#toggleManualCard").click()
                page.locator("#manualCardQ").fill("Qu'est-ce que IaaS ?")
                page.locator("#manualCardA").fill("Infrastructure en tant que service")
                page.locator("#manualCardForm button.primary").click()
                page.locator("#toggleAllCards").click()
                expect(page.locator("#allCardsList .card-list-row")).to_have_count(2)

                # Summary tab: structured accordion with clickable [1] citation pill
                page.locator('[data-panel="summaryPane"]').click()
                page.locator("#generateSummary").click()
                expect(page.locator(".summary-accordion details")).to_have_count(2)
                page.locator(".summary-accordion .cite-pill").first.click()
                expect(page.locator("#sourceDialog")).to_be_visible()
                page.locator("#closeSource").click()

                # Audio / Podcast tab: duration pill + chapter selection
                page.locator('[data-panel="audio"]').click()
                page.locator('#podcastDurationGroup [data-duration="medium"]').click()
                with page.expect_request(lambda req: req.url.endswith("/study/podcasts")) as pod_req:
                    page.locator("#createPodcast").click()
                assert pod_req.value.post_data_json["duration"] == "medium"

                # Mobile responsiveness check
                page.set_viewport_size({"width": 390, "height": 800})
                assert page.evaluate("document.documentElement.scrollWidth") <= 390
                assert errors == []
                browser.close()
        finally:
            server.should_exit = True
            thread.join(10)

