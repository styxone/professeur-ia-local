import os
import socket
import threading

import pytest
import uvicorn

from app import core, learning, main


def test_model_echo_recovers_using_course_text(monkeypatch):
    monkeypatch.setattr(core, "generate", lambda prompt: "Enseigne en t’appuyant sur le tableau. [Page 6]")
    request = learning.TutorRequest(document_id="test", mode="lesson", question="Explique le cours.")
    passages = [{"page": 6, "text": "La chaleur favorise l’évaporation de l’eau."}]
    answer = learning.tutor_text(request, passages, [], recovery_passages=passages)
    assert "évaporation" in answer
    assert "Enseigne" not in answer
    assert "avec tes propres mots" not in answer


@pytest.mark.skipif(not os.getenv("PLAYWRIGHT_BROWSER"), reason="Browser channel not configured")
def test_chapter_scenes_continuous_then_questions_then_quiz():
    from playwright.sync_api import expect, sync_playwright

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(main.app, log_level="error", proxy_headers=False))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            with sync_playwright() as driver:
                browser = driver.chromium.launch(channel=os.environ["PLAYWRIGHT_BROWSER"])
                page = browser.new_page(base_url=f"http://127.0.0.1:{port}")
                page.goto("/")
                page.wait_for_function("Boolean(window.ProfesseurBoard)")
                # The page restores the last session while it starts, and that closes an open board.
                expect(page.locator("#documents")).to_be_enabled(timeout=20000)
                recap = page.evaluate("""() => chapterRecap({language: "fr", visual: {
                    items: [
                        {label: "Extrait 1", detail: "Générique"},
                        {label: "Chaleur", detail: "Le soleil réchauffe l’eau."},
                        {label: "Évaporation", detail: "L’eau liquide devient vapeur."},
                    ],
                    links: [{from: 2, to: 3, label: "provoque"}],
                }})""")
                assert "devient vapeur" in recap["answer"]
                assert "Extrait" not in recap["answer"]
                assert recap["visual"]["links"] == [{"from": 1, "to": 2, "label": "provoque"}]
                for title, narration, kind in (
                    ("Comparaison GPM et GAM",
                     "La gestion des appareils mobiles (GPM) applique les règles.\n\n"
                     "La gestion des applications mobiles (GAM) protège les données.",
                     "comparison"),
                    ("Cycle de l’eau",
                     "**Chaleur** Le soleil chauffe.\n\n**Évaporation** L’eau monte.\n\n"
                     "La chaleur provoque l’évaporation.",
                     "process"),
                ):
                    scene = page.evaluate("""args => {
                        ProfesseurBoard.narrateLesson({
                            title: args.title, answer: args.answer, language: "fr", autoplay: false,
                        });
                        return ProfesseurBoard.getScene();
                    }""", {"title": title, "answer": narration})
                    assert scene["kind"] == kind, scene
                    left, right = [item for item in scene["elements"] if item["type"] == "node"][1:]
                    assert left["x"] < right["x"] and left["y"] == right["y"]
                    if kind == "process":
                        arrow = next(item for item in scene["elements"] if item["type"] == "arrow")
                        assert arrow["x"] < arrow["x2"]
                for marker, title, source, terms in (
                    ("**Exemple concret :**", "Gestion des appareils",
                     "Imaginez une entreprise appelée Contoso avec 10 000 ordinateurs portables gérés par Configuration Manager.",
                     ("Contoso", "10 000", "Configuration Manager")),
                    ("## Concrete example", "Water cycle",
                     "A cold glass collects droplets when water vapor condenses.",
                     ("cold glass", "droplets")),
                ):
                    labels = page.evaluate(r"""args => {
                        ProfesseurBoard.narrateLesson({
                            title: args.title,
                            language: args.title === "Water cycle" ? "en" : "fr",
                            answer: args.marker + "\n\n" + args.source,
                            autoplay: false,
                        });
                        return ProfesseurBoard.getScene().elements.map(item => item.label);
                    }""", {"title": title, "marker": marker, "source": source})
                    assert all(any(term in label for label in labels) for term in terms), labels
                    assert not any(label.rstrip(" :") == marker.strip("*# ").rstrip(" :") for label in labels)
                page.route("**/study/quizzes", lambda route: route.fulfill(status=422, json={"detail": "Quiz de test"}))
                page.route("**/speech", lambda route: route.fulfill(status=422, json={"detail": "Voix de test"}))
                page.evaluate(r"""() => {
                    state.doc = "chapter-fixture";
                    window.testChapters = [];
                    ProfesseurBoard.configure({play: entry => {
                        testChapters.push({title: ProfesseurBoard.getScene().title,
                            cards: ProfesseurBoard.getScene().elements.length,
                            text: entry.segments.map(segment => segment.text).join(" ")});
                        return Promise.resolve(true);
                    }});
                    void ProfesseurBoard.narrateCourse({
                        title: "Cycle de l’eau", language: "fr",
                        prefix: "Petit bilan avant de continuer : nous avons vu les états de l’eau.",
                        answer: "**Évaporation** L’eau monte.\n\nElle reçoit de la chaleur.\n\n**Condensation** L’eau refroidit.\n\nLes gouttes se forment.",
                    }).then(() => launchEndOfChapterQuiz({start: 1, end: 1}, "Cycle de l’eau", activeLessonSeq));
                }""")
                expect(page.locator("#boardCheckQuestion")).to_have_text("As-tu des questions sur le chapitre ?")
                assert page.evaluate("testChapters.length") == 3
                assert page.evaluate("testChapters[0].title") == "Récapitulatif du chapitre précédent"
                assert page.evaluate("testChapters[0].cards") > 0
                assert "Condensation" in page.evaluate("testChapters[2].text")
                with page.expect_request("**/study/quizzes"):
                    page.get_by_role("button", name="Passer au quiz").click()
                browser.close()
        finally:
            server.should_exit = True
            worker.join(timeout=5)
