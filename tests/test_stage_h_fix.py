"""Stage H-Fix regressions: bounded documentary windows/calls and predictable termination."""
import json
from types import SimpleNamespace

from app import core, documentary_integration as bridge, model
from app.documentary import evidence_record


def _request(language="fr", mode="lesson", question="Explique la notion."):
    return SimpleNamespace(mode=mode, language=language, question=question,
                           level="intermediate", chapter=None)


def _dossier(rows, revision="r"):
    return {"evidence": rows, "source_evidence": rows, "revision": revision, "relations": []}


def _approve_all(monkeypatch):
    def fake(prompt, schema):
        payload = json.loads(prompt[prompt.find("{"):])
        claims = []
        for index, sentence in payload["sentences"]:
            if len([w for w in sentence.split() if any(c.isalpha() for c in w)]) < 4:
                continue
            claims.append({"index": index, "category": "documented_fact",
                           "evidence_ids": [item["id"] for item in payload["evidence"]],
                           "supported": True, "reason": "aligned with the cited evidence"})
        return json.dumps({"claims": claims})
    monkeypatch.setattr(core, "generate_json", fake)


def _rows(count):
    clause = "Le concept s'explique avec un exemple concret et une analogie utile pour l'élève. "
    return [evidence_record("doc", "r", index, f"Notion {index}: " + clause * 2)
            for index in range(1, count + 1)]


def _teach(monkeypatch, rows, responder, language="fr"):
    calls = []

    def gen(prompt):
        calls.append(prompt)
        return responder(prompt)

    monkeypatch.setattr(bridge.core, "generate", gen)
    _approve_all(monkeypatch)
    output, claims, report = bridge.teach_with_budget(_request(language=language), _dossier(rows), [])
    return output, claims, report, calls


def _paraphrase(prompt):
    content = json.loads(prompt.split("\n", 1)[1])
    return " ".join(f"J'explique la notion de la page {item['page']} avec un exemple concret. "
                    f"[Page {item['page']}]" for item in content["evidence"])


def test_documentary_instruction_overhead_is_bounded():
    rows = _rows(3)
    fr = bridge._teaching_instructions(_request(), rows, True)
    assert len(fr) < 1900
    assert "professeur" in fr.lower() and "exemple concret" in fr
    assert "[Page N]" in fr and "essential=true" in fr and "reformule" in fr
    en = bridge._teaching_instructions(_request(language="en"), rows, True)
    assert len(en) < 1900
    assert "professor" in en.lower() and "concrete example" in en
    assert "[Page N]" in en and "essential=true" in en and "reteach" in en


def test_windows_and_calls_are_bounded_for_large_evidence(monkeypatch):
    output, claims, report, calls = _teach(monkeypatch, _rows(120), _paraphrase)
    assert 2 <= report["windows"] <= 6
    assert report["max_llm_calls"] <= 18
    assert len(calls) == report["windows"]
    assert report["llm_calls"] <= report["max_llm_calls"]
    # No redundant calls: one teaching call and one verification call per window (the
    # Round 10 chapter completion states missing points from the course, without a call).
    assert report["llm_calls"] == 2 * report["windows"]
    assert report["repairs"] == 0
    assert report["limited"] is False
    assert "page 1 avec" in output and "page 120 avec" in output
    assert {proof for claim in claims for proof in claim["evidence_ids"]} <= {row["id"] for row in _rows(120)}


def test_capped_generator_terminates_with_bounded_output(monkeypatch):
    def capped(prompt):
        model.generation_limited.set(True)
        return "Début incomplet"

    output, claims, report, calls = _teach(monkeypatch, _rows(40), capped)
    assert report["limited"] is True
    assert report["windows"] <= 6
    assert report["llm_calls"] <= report["max_llm_calls"]
    assert "Certains passages" in output
    assert "Début incomplet" not in output
    assert len(claims) <= 2 * (report["windows"] + 1)
    assert all(bridge._is_fallback_claim(claim) for claim in claims)


def test_call_budget_exhaustion_returns_bounded_fallback(monkeypatch):
    monkeypatch.setenv("PROFESSEUR_DOCUMENTARY_MAX_CALLS", "1")
    output, claims, report, calls = _teach(monkeypatch, _rows(30), _paraphrase)
    assert report["call_budget_exhausted"] is True
    assert report["limited"] is True
    assert report["llm_calls"] <= 1
    assert len(calls) <= 1
    assert "Certains passages" in output


def test_window_cap_truncates_explicitly(monkeypatch):
    monkeypatch.setenv("PROFESSEUR_DOCUMENTARY_MAX_WINDOWS", "1")
    output, claims, report, calls = _teach(monkeypatch, _rows(60), _paraphrase)
    assert report["windows"] == 1
    assert report["windows_truncated"] >= 1
    assert report["limited"] is True
    assert report["skipped_evidence_ids"]
    assert len(calls) == 1
