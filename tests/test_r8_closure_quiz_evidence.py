"""R8C-NEW-06: a documented chapter keeps a full, traceable quiz.

Agent 1 accepts answers carried by the page words; Agent 2 keeps only answers verbatim in
one evidence item. The rows Agent 2 dropped used to shrink the quiz to 1 question or drop
it entirely (real Ollama run: KeyError prepared_quiz_id / "1 >= 2").
"""
from app import learning

EVIDENCE = [
    {"id": "e1", "locator": {"page": 1}, "text": "Les machines virtuelles Azure exécutent des applications métier."},
    {"id": "e2", "locator": {"page": 1}, "text": "Un réseau virtuel Azure isole les ressources du réseau public."},
    {"id": "e3", "locator": {"page": 1}, "text": "Azure Monitor collecte des métriques et détecte les incidents."},
    {"id": "e4", "locator": {"page": 1}, "text": "Un groupe de ressources réunit les éléments d'un projet."},
]
DOSSIER = {"revision": "r1", "evidence": EVIDENCE}


def _row(question, correct, distractors):
    options = [correct, *distractors]
    return {"question": question, "options": options, "answer": 0, "page": 1,
            "explanation": "Le support l'indique."}


def test_rows_dropped_by_evidence_are_replaced_by_traceable_extractive_rows():
    quiz = {"questions": [
        _row("Que fait Azure Monitor ?", "Azure Monitor collecte des métriques", ["Il compile", "Il chiffre"]),
        # Carried by page words but not verbatim in any evidence item: Agent 2 drops it.
        _row("Que réunit un groupe ?", "les éléments réunis du projet", ["les clés", "les comptes"]),
        _row("Qu'isole le réseau virtuel ?", "ressources isolées du public", ["les disques", "les licences"]),
    ], "origin": {"model": 3, "extractive": 0}}
    out = learning.attach_and_complete_quiz(quiz, DOSSIER, "fr", 3)
    assert out is not None and len(out["questions"]) == 3
    for row in out["questions"]:
        assert row["documentary"]["evidence_ids"], row
        answer = row["options"][row["answer"]].casefold()
        assert any(answer in item["text"].casefold() for item in EVIDENCE)
    assert out["origin"]["documentary_top_up"] == 2


def test_quiz_without_any_traceable_row_is_withheld():
    quiz = {"questions": [_row("Que fait X ?", "une chose absente", ["a b", "c d"])], "origin": {}}
    dossier = {"revision": "r1", "evidence": [{"id": "x", "locator": {"page": 2}, "text": "Hors page."}]}
    assert learning.attach_and_complete_quiz(quiz, dossier, "fr", 3) is None
