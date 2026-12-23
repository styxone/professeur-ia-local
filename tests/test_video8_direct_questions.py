"""Owner video 8 (SQL course) and decision 2026-12-22: questions are never blocked,
for every course; pages and check questions follow the content, not the page layout."""
from app import learning, model


EVIDENCE = [{"page": 4, "text": "Clé primaire : une colonne dont la valeur identifie chaque ligne de façon "
                                  "unique. Le contenu représente environ 12 heures."}]


def _run(monkeypatch, reply, *, cloud):
    monkeypatch.setattr(learning, "_short_dialogue_generate", lambda prompt: reply)
    tokens = [model.remote_consent.set(cloud), model.remote_provider.set("deepseek" if cloud else "")]
    try:
        return learning.answer_learner_question(
            "Quelle est la différence entre une relation hiérarchique et une relation objet ?",
            EVIDENCE, [], "fr")
    finally:
        model.remote_provider.reset(tokens[1])
        model.remote_consent.reset(tokens[0])


def test_question_outside_the_course_is_answered_and_labelled(monkeypatch):
    reply = ("Une relation hiérarchique organise les données en arbre, chaque enfant ayant un seul parent. "
             "Une relation objet relie des objets qui portent leurs propres attributs et méthodes.")
    answer = _run(monkeypatch, reply, cloud=True)
    assert answer.startswith("Le cours n'en parle pas directement.")
    assert "En dehors du cours : Une relation hiérarchique organise" in answer
    assert "12 heures" not in answer and "Extrait essentiel" not in answer


def test_course_part_is_said_as_the_course_and_never_padded_with_the_page(monkeypatch):
    reply = "Une clé primaire est une colonne dont la valeur identifie chaque ligne de façon unique."
    answer = _run(monkeypatch, reply, cloud=True)
    assert answer == reply
    assert "12 heures" not in answer


def test_local_model_answers_outside_the_course_like_the_online_one(monkeypatch):
    # Owner decision 2026-12-22: no difference between the local and the online teacher.
    reply = "Une relation hiérarchique organise les données en arbre avec des nœuds parents uniques."
    assert _run(monkeypatch, reply, cloud=False) == _run(monkeypatch, reply, cloud=True)
    assert "En dehors du cours : Une relation hiérarchique" in _run(monkeypatch, reply, cloud=False)


def test_check_question_names_a_defined_notion_not_the_page_title():
    answer = "Ce détail est le point de départ. Clé primaire : une colonne qui identifie chaque ligne."
    question = learning._lesson_check_question(
        "Commence par la leçon. Chapitre : Présentation du cours", answer, None, [], "fr")
    assert question == "Peux-tu expliquer avec tes propres mots la notion de clé primaire ?"


def test_internal_notices_are_removed_from_answers():
    text = ("Certains passages sont présentés sous forme d’extraits ou restent à vérifier. "
            "Extrait essentiel du support : Une table contient des lignes.")
    assert learning._INTERNAL_ANSWER_NOTICE.sub("", text).strip() == "Une table contient des lignes."
