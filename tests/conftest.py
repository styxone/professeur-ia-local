import os
import tempfile

# R8C-NEW-04: the diagnostics logger is created on first use and resolves its file from
# PROFESSEUR_LOG_FILE or the default home; app.main logs at import time, before any
# fixture isolates the database, so test runs were appending to the learner's real
# ~/.professeur_ia/professeur-ia.log. Pin the test log to a session temp file first.
if not os.environ.get("PROFESSEUR_LOG_FILE"):
    os.environ["PROFESSEUR_LOG_FILE"] = os.path.join(
        tempfile.mkdtemp(prefix="professoria-tests-"), "professeur-ia.log")

import pytest  # noqa: E402

# CL-R8-05: the suite runs under the single production profile unless the gate sets
# PROFESSEUR_DOCUMENTARY_INTEGRATION explicitly (the runner executes it both ON and OFF).
from app import runtime_profile as _runtime_profile

_runtime_profile.apply()

# Tests whose fakes model the NON-documentary tutor path (kill switch OFF). Their
# contract is the OFF configuration, so they pin it; the ON path has its own tests
# (test_round8_progressive*, test_phase2d_root_causes, test_stage_h_pedagogy,
# test_round8_provider_routing, test_phase2d_round3_downstream, test_r8_closure_*).
# Each entry was checked: the ON failure comes from a fake that answers the legacy
# prompt/schema (e.g. generate_json fakes without the documentary schema, fixed local
# replies compared verbatim), not from a product defect. The one product defect the
# ON run exposed (pre-cancelled progressive request still streamed) was fixed instead.
LEGACY_PATH_TESTS = {
    "tests/test_round7_hybrid.py::test_progressive_chapter_never_emits_unsupported_or_cancelled_segments": "legacy stream_chat fake",
    "tests/test_agents_orchestrator.py::test_progressive_stream_chapter_emits_sequences_then_caches": "legacy stream-chapter sequence fake",
    "tests/test_browser.py::test_study_workflow_in_browser": "fixed legacy answer text in the browser",
    "tests/test_course_preparation.py::test_chapter_narration_starts_before_the_quiz_and_reuses_one_quiz": "generate_json fake requires legacy quiz schema",
    "tests/test_interactive_board.py::test_interactive_board_voice_drawing_history_and_export": "legacy answer/board fake",
    "tests/test_learning.py::test_lesson_visual_rejects_generic_excerpt_labels": "visual fake on legacy path",
    "tests/test_learning.py::test_visual_is_persisted_and_unsupported_numbers_are_rejected": "visual fake on legacy path",
    "tests/test_online_providers.py::test_online_provider_requires_explicit_consent": "fixed 'A local reply.' compared verbatim",
    "tests/test_phase2d_round2_browser.py::test_guided_classroom_shows_complete_whiteboard_without_scrolling": "legacy board fake",
    "tests/test_phase2d_round4_browser.py::test_browser_adaptive_dialogue_interruption_and_board_preservation": "legacy adaptive dialogue fake",
    "tests/test_phase2d_round4_downstream.py": "adaptive dialogue fakes seeded for the legacy evidence ids",
    "tests/test_phase2d_round5_continuation.py::test_stream_adaptive_misconception_and_mastery_updates_once": "legacy adaptive dialogue fake",
    "tests/test_round7_hybrid.py::test_local_only_isolation_explicit_consent_and_actual_provider_trace": "fixed local reply compared verbatim",
}


def pytest_configure(config):
    config.addinivalue_line("markers", "r8_legacy_path(reason): test pins documentary integration OFF")


def pytest_collection_modifyitems(config, items):
    for item in items:
        node = item.nodeid.replace("\\", "/")
        for prefix, reason in LEGACY_PATH_TESTS.items():
            if node == prefix or node.startswith(prefix + "[") or node.startswith(prefix + "::"):
                item.add_marker(pytest.mark.r8_legacy_path(reason))
                break


@pytest.fixture(autouse=True)
def r8_runtime_configuration(request, monkeypatch):
    if request.node.get_closest_marker("r8_legacy_path"):
        monkeypatch.setenv("PROFESSEUR_DOCUMENTARY_INTEGRATION", "0")
    yield


@pytest.fixture(autouse=True)
def isolate_voice_fallback_state():
    from app import voice_fallback
    voice_fallback.reset()
    yield
    voice_fallback.reset()


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    from app import storage

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test.sqlite3")



@pytest.fixture(autouse=True)
def isolate_gemini_credentials(monkeypatch, tmp_path):
    from app import credentials

    key_file = credentials.key_file
    monkeypatch.setattr(credentials, 'key_file', lambda: tmp_path / 'ProfesseurIA' / 'credentials' / key_file().name)
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)


@pytest.fixture(autouse=True)
def isolate_runtime_environment(monkeypatch, tmp_path):
    """Keep DPAPI credentials (LOCALAPPDATA), runtime home and /api/tags cache hermetic."""
    from app import model

    local = tmp_path / 'localappdata'
    local.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv('LOCALAPPDATA', str(local))
    monkeypatch.setenv('PROFESSEUR_HOME', str(tmp_path / 'home'))
    model.reset_tags_cache()
    yield
    model.reset_tags_cache()


@pytest.fixture(scope="session")
def piper_ready():
    """Provision the pinned Piper voices from the offline cache before real-voice tests (CL-R8-01).

    Never skips: when the voices cannot be provisioned and verified, the test fails with
    an explicit "voice assets not provisioned" message.
    """
    from app import voice_assets

    report = voice_assets.install_models(log=lambda *_: None)
    status = voice_assets.provisioning_status(refresh=True)
    if not status["ok"]:
        pytest.fail(
            "voice assets not provisioned: "
            f"{status['reason']} install={report} "
            f"(set {voice_assets.CACHE_ENV} to an offline cache or run scripts/install_voices.py --download)"
        )
    return status


@pytest.fixture(autouse=True)
def isolate_documentary_caches():
    """Documentary caches key on id(core.generate_json); a monkeypatched stub can reuse a
    freed stub's address and hit another test's cached result (seen once in a full run)."""
    from app import documentary_integration
    documentary_integration.clear_documentary_caches()
    yield
    documentary_integration.clear_documentary_caches()
