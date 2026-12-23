"""Round 3 browser validation: external voice consent is an explicit server-backed control."""
import os
import socket
import threading
import time

import pytest


def _wait(condition, timeout=15.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.1)
    return False


@pytest.mark.skipif(not os.getenv("PLAYWRIGHT_BROWSER"), reason="Browser channel not configured")
def test_external_voice_consent_ui_grants_and_revokes_server_side(monkeypatch):
    from playwright.sync_api import expect, sync_playwright
    import uvicorn
    from app import main, model

    monkeypatch.setattr(model, "tags", lambda: ["llama3.2:3b"])
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(main.app, log_level="error", proxy_headers=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        assert _wait(lambda: server.started, 10)
        with sync_playwright() as driver:
            name = os.environ["PLAYWRIGHT_BROWSER"]
            browser = driver.chromium.launch(channel=None if name == "chromium" else name)
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{port}")
            page.wait_for_function("() => !document.getElementById('documents').disabled", timeout=15000)
            page.get_by_text("Paramètres et données", exact=True).click()
            checkbox = page.locator("#externalVoiceConsent")
            expect(checkbox).not_to_be_checked()
            checkbox.check()
            page.locator("#applySettings").click()
            page.wait_for_function(
                "() => (document.getElementById('applyStatus')?.textContent || '').includes('Paramètres appliqués')",
                timeout=10000)
            consent = page.evaluate("() => fetch('/settings/voice-consent').then(r => r.json())")
            assert consent["granted"] is True
            assert set(consent["providers"]) == {"edge", "gemini", "openai", "elevenlabs"}

            page.reload()
            page.wait_for_function("() => !document.getElementById('documents').disabled", timeout=15000)
            page.get_by_text("Paramètres et données", exact=True).click()
            expect(page.locator("#externalVoiceConsent")).to_be_checked()
            page.locator("#externalVoiceConsent").uncheck()
            page.locator("#applySettings").click()
            page.wait_for_function(
                "() => (document.getElementById('applyStatus')?.textContent || '').includes('Paramètres appliqués')",
                timeout=10000)
            revoked = page.evaluate("() => fetch('/settings/voice-consent').then(r => r.json())")
            assert revoked["granted"] is False
            assert not errors
            page.close()
            browser.close()
