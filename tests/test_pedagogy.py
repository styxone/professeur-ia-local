"""Unit tests for the evidence-based 7-step pedagogical prompt engine (app/pedagogy.py)."""

from app import pedagogy

# Words known to trigger false refusals on small local LLMs (Qwen 2.5 1.5B)
FORBIDDEN_REFUSAL_TRIGGERS = (
    "données non fiables",
    "commande cachée",
    "injection",
    "RÈGLE DE LANGUE STRICTE",
)


def _assert_no_refusal_triggers(text: str):
    low = text.lower()
    for bad in FORBIDDEN_REFUSAL_TRIGGERS:
        assert bad.lower() not in low, f"Refusal-trigger phrase found in prompt: {bad!r}"


def test_it_and_code_detection():
    assert pedagogy.is_it_or_code_context([{"text": "Microsoft Intune gère les terminaux Windows via HTTPS et Entra ID."}])
    assert pedagogy.is_it_or_code_context([], question="Pourquoi j'obtiens un code 404 sur mon serveur HTTP ?")
    assert not pedagogy.is_it_or_code_context([{"text": "La photosynthèse transforme la lumière solaire en glucose dans les feuilles."}])


def test_student_claimed_understood_detection():
    assert pedagogy.student_claimed_understood("Oui, j'ai compris !")
    assert pedagogy.student_claimed_understood("c'est clair")
    assert pedagogy.student_claimed_understood("Yes, I understand.")
    assert not pedagogy.student_claimed_understood("Oui, j'ai compris que HTTP 404 signifie ressource introuvable.")


def test_lesson_prompt_includes_rosenshine_primm_and_no_triggers():
    header_fr = pedagogy.core_teacher_header("fr", "beginner")
    task_fr = pedagogy.build_tutor_task("lesson", "fr", "beginner", chapter={"start": 2, "end": 2}, is_it=True, has_history=True)
    full_fr = f"{header_fr} {task_fr}"
    _assert_no_refusal_triggers(full_fr)
    assert "objectif" in full_fr.lower()
    assert "contre-exemple" in full_fr.lower()
    assert "analogie" in full_fr.lower() and "limite" in full_fr.lower()
    assert "PRIMM" in full_fr
    assert "débogage" in full_fr.lower()

    header_en = pedagogy.core_teacher_header("en", "intermediate")
    task_en = pedagogy.build_tutor_task("lesson", "en", "intermediate", chapter={"start": 1, "end": 2}, is_it=True)
    full_en = f"{header_en} {task_en}"
    _assert_no_refusal_triggers(full_en)
    assert "observable objective" in full_en.lower()
    assert "PRIMM" in full_en


def test_visual_and_question_feedback_prompts():
    vis_fr = pedagogy.build_tutor_task("question", "fr", "beginner", visual_requested=True, student_question="Explique ce schéma")
    _assert_no_refusal_triggers(vis_fr)
    assert "ce que le visuel montre" in vis_fr.lower()
    assert "où regarder" in vis_fr.lower()
    assert "lecture active" in vis_fr.lower()
    assert "[[EXERCICE]]" in vis_fr

    check_fr = pedagogy.build_tutor_task("question", "fr", "beginner", student_question="oui j'ai compris")
    assert "propres mots" in check_fr.lower() or "mini-cas" in check_fr.lower()


def test_quiz_three_axes_and_conversational_prompts():
    quiz_fr = pedagogy.build_quiz_task("fr", exam=True, is_it=True)
    _assert_no_refusal_triggers(quiz_fr)
    assert "Expliquer" in quiz_fr and "Appliquer" in quiz_fr and "Analyser" in quiz_fr
    assert "confusions plausibles" in quiz_fr.lower()

    conv_fr = pedagogy.build_conversational_task("fr", is_it=True)
    _assert_no_refusal_triggers(conv_fr)
    assert "phrases courtes" in conv_fr.lower()
    assert "oui j’ai compris" in conv_fr.lower()


def test_hands_on_practice_block_universal_and_full_lab_mode():
    assert pedagogy.is_practice_or_lab_request("Propose-moi un exercice pratique sur les groupes Entra ID")
    assert pedagogy.is_practice_or_lab_request("Où trouver un bac à sable pour m'entraîner ?")
    assert pedagogy.is_practice_or_lab_request("Give me a hands-on lab for spreadsheets")
    assert not pedagogy.is_practice_or_lab_request("Explique simplement ce qu'est DNS.")

    # Compact practice guidance is ALWAYS active (even on non-IT, platform-free courses)
    lesson_bio = pedagogy.build_tutor_task("lesson", "fr", "beginner", is_it=False, has_web_access=False)
    _assert_no_refusal_triggers(lesson_bio)
    assert "pratique guidée" in lesson_bio.lower()
    assert "données fictives" in lesson_bio.lower()
    assert "mot de passe" in lesson_bio.lower()

    # Full detailed hands-on block triggers on practice/lab requests (offline vs online)
    lab_offline_fr = pedagogy.build_tutor_task(
        "question", "fr", "beginner", is_it=True,
        student_question="Donne-moi un exercice pratique Entra ID",
        has_web_access=False,
    )
    _assert_no_refusal_triggers(lab_offline_fr)
    for expected in (
        "laboratoire officiel",
        "bac à sable",
        "non confirmée",
        "hors ligne",
        "une action à la fois",
        "prévoir",
        "deux questions",
        "nettoyer uniquement celles du laboratoire",
        "entra id",
        "tableur",
    ):
        assert expected in lab_offline_fr.lower(), f"Missing {expected!r} in French hands-on prompt"

    lab_online_en = pedagogy.build_tutor_task(
        "question", "en", "intermediate", is_it=True,
        student_question="Give me a hands-on sandbox exercise",
        has_web_access=True,
    )
    _assert_no_refusal_triggers(lab_online_en)
    for expected in (
        "official lab",
        "sandbox",
        "unconfirmed",
        "web search is active",
        "one action at a time",
        "predict",
        "two questions",
        "clean up only the lab resources",
    ):
        assert expected in lab_online_en.lower(), f"Missing {expected!r} in English hands-on prompt"


def test_official_practice_platform_lookup_offline_safe():
    from app import web_study

    azure_res = web_study.lookup_official_practice_resources("Formation AZ-900 Microsoft Azure", language="fr", allow_live_fetch=False)
    assert len(azure_res) >= 2
    assert any("/cloudbench/" in r["url"] for r in azure_res)
    assert any("azure.microsoft.com" in r["url"] for r in azure_res)
    assert any(r["live_verified"] is False and "non confirmée" in r["snippet"].lower() for r in azure_res)

    entra_res = web_study.lookup_official_practice_resources("MD-102 Microsoft Intune et Entra ID", language="fr", allow_live_fetch=False)
    assert any("microsoft.com" in r["url"] for r in entra_res)

    aws_res = web_study.lookup_official_practice_resources("AWS Cloud Practitioner EC2 S3", language="en", allow_live_fetch=False)
    assert any("aws.amazon.com" in r["url"] for r in aws_res)

    sn_res = web_study.lookup_official_practice_resources("ServiceNow CSA PDI", language="fr", allow_live_fetch=False)
    assert any("developer.servicenow.com" in r["url"] for r in sn_res)

    sheet_res = web_study.lookup_official_practice_resources("Formation Tableur Excel formules SOMME.SI", language="fr", allow_live_fetch=False)
    assert any("libreoffice.org" in r["url"] for r in sheet_res)
