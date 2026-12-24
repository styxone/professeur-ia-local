"""First-launch student profile (owner request, 23 Dec 2026).

One row per study profile, stored in that profile's own SQLite database, so each
study profile keeps its own answers. The table is created on demand and the
database user_version is not changed, so older builds keep opening the file.
Free text (name, subjectOther) is stored as data only and never used as an
instruction.
"""
import json
import re

from . import study_store

_LISTS = {
    "subjects": {"cloud", "security", "code", "data", "science", "own"},
    "styles": {"examples", "diagrams", "practice", "discussion"},
}
_CHOICES = {
    "language": {"fr", "en"},
    "goal": {"exam", "job", "school", "curious"},
    "level": {"beginner", "intermediate", "advanced"},
    "avatar": {"duo-f", "duo-m", "duo", "off"},
    "tone": {"patient", "direct", "demanding"},
    "voice": {"female", "male"},
}
_TEXT = {"name": 40, "subjectOther": 120}
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _clean_text(value, limit):
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(value or "")).strip()
    return text[:limit]


def sanitize(raw):
    """Keep only the known answers, with their allowed values."""
    raw = raw if isinstance(raw, dict) else {}
    out = {"version": 2}
    for key, allowed in _CHOICES.items():
        value = str(raw.get(key) or "")
        out[key] = value if value in allowed else ""
    for key, allowed in _LISTS.items():
        values = raw.get(key) if isinstance(raw.get(key), list) else []
        out[key] = [v for v in dict.fromkeys(str(v) for v in values) if v in allowed]
    for key, limit in _TEXT.items():
        out[key] = _clean_text(raw.get(key), limit)
    exam = str(raw.get("examDate") or "")
    out["examDate"] = exam if out["goal"] == "exam" and _DATE.match(exam) else ""
    try:
        minutes = int(raw.get("minutesPerDay"))
    except (TypeError, ValueError):
        minutes = 30
    out["minutesPerDay"] = max(10, min(180, minutes))
    days = raw.get("days") if isinstance(raw.get("days"), list) else []
    clean_days = []
    for day in days:
        try:
            number = int(day)
        except (TypeError, ValueError):
            continue
        if 1 <= number <= 7 and number not in clean_days:
            clean_days.append(number)
    out["days"] = sorted(clean_days)
    if not out["voice"]:
        out["voice"] = "male" if out["avatar"] == "duo-m" else "female"
    return out


def _table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS student_profile (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        skipped INTEGER NOT NULL,
        payload TEXT NOT NULL,
        updated TEXT NOT NULL)""")


def load():
    with study_store.connect() as db:
        _table(db)
        row = db.execute("SELECT skipped, payload, updated FROM student_profile WHERE id=1").fetchone()
    if not row:
        return {"exists": False, "skipped": False, "profile": None, "updated": ""}
    profile = json.loads(row["payload"]) if row["payload"] else None
    return {"exists": True, "skipped": bool(row["skipped"]), "profile": profile, "updated": row["updated"]}


def save(payload):
    payload = payload if isinstance(payload, dict) else {}
    skipped = bool(payload.get("skipped"))
    previous = load()
    if skipped:
        # "Answer later" stores no answers: keep earlier real answers if there are any.
        profile = previous["profile"] if previous["exists"] and not previous["skipped"] else None
        skipped = profile is None
    else:
        profile = sanitize(payload.get("profile"))
    with study_store.connect() as db:
        _table(db)
        db.execute("INSERT OR REPLACE INTO student_profile VALUES (1, ?, ?, ?)",
                   (int(skipped), json.dumps(profile, ensure_ascii=False) if profile else "", study_store.timestamp()))
    return load()


# How the student's answers shape the teaching (owner, 24 Dec 2026). Only fixed sentences chosen
# from whitelisted answers reach the prompt: free text (name, subjectOther) never does. The course
# content and its facts do not change, only the way the professor teaches them.
_STYLE_NOTES = {
    "examples": ("Give a concrete, everyday example for each new idea.",
                 "Donne un exemple concret et quotidien pour chaque nouvelle idée."),
    "diagrams": ("When a diagram or schema would help, describe or propose it.",
                 "Quand un schéma aiderait, propose-le ou décris-le."),
    "practice": ("The student learns by doing: end each explanation with one short exercise or practical question.",
                 "L’élève apprend en pratiquant : termine chaque explication par un court exercice ou une question pratique."),
    "discussion": ("Keep it a dialogue: ask the student a short question to check or extend their thinking.",
                   "Garde un dialogue : pose à l’élève une courte question pour vérifier ou prolonger sa réflexion."),
}
_TONE_NOTES = {
    "patient": ("Go step by step and reassure the student.", "Avance pas à pas et rassure l’élève."),
    "direct": ("Be concise and go straight to the point.", "Sois concis et va droit au but."),
    "demanding": ("Be demanding: expect precise wording and correct imprecisions frankly but kindly.",
                  "Sois exigeant : attends des formulations précises et corrige franchement, avec bienveillance, les imprécisions."),
}
_GOAL_NOTES = {
    "exam": ("The student is preparing an exam: point out what exam questions typically check.",
             "L’élève prépare un examen : signale ce que les questions d’examen vérifient habituellement."),
    "job": ("The student learns for work: link ideas to real workplace situations.",
            "L’élève apprend pour son travail : relie les notions à des situations réelles en entreprise."),
}


def _stored_profile():
    """Read-only lookup of the current study profile's answers; never creates anything."""
    import sqlite3
    path = study_store.database_path()
    if not path.exists():
        return None
    try:
        db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=2)
    except sqlite3.Error:
        return None
    try:
        row = db.execute("SELECT skipped, payload FROM student_profile WHERE id=1").fetchone()
    except sqlite3.Error:
        return None
    finally:
        db.close()
    if not row or row[0] or not row[1]:
        return None
    try:
        return sanitize(json.loads(row[1]))
    except (TypeError, ValueError):
        return None


def teaching_note(language, profile=None):
    """One extra sentence block for the professor's prompt, or "" when the student gave no answers."""
    profile = profile if profile is not None else _stored_profile()
    if not profile:
        return ""
    index = 0 if language == "en" else 1
    parts = [_STYLE_NOTES[s][index] for s in profile.get("styles", []) if s in _STYLE_NOTES]
    if profile.get("tone") in _TONE_NOTES:
        parts.append(_TONE_NOTES[profile["tone"]][index])
    if profile.get("goal") in _GOAL_NOTES:
        parts.append(_GOAL_NOTES[profile["goal"]][index])
    if not parts:
        return ""
    lead = ("How this student prefers to learn (adapt only the way you teach; the course content and its facts stay exactly the same): "
            if index == 0 else
            "Façon d’apprendre de cet élève (adapte seulement ta manière d’enseigner ; le contenu du cours et ses faits restent exactement les mêmes) : ")
    return lead + " ".join(parts)


def delete_current_profile():
    """Delete the current study profile (owner, 24 Dec 2026).

    The files are not erased: they are moved, together, into a "deleted" folder next to the
    profiles, so a mistake can still be undone by hand. The main profile can never be deleted.
    """
    import shutil
    import time
    from . import credentials

    key = study_store.profile.get()
    if not key or not re.fullmatch(r"[0-9a-f]{32}", key):
        raise ValueError("main profile")
    path = study_store.database_path()
    target = path.parent / "deleted" / f"{key}-{time.strftime('%Y%m%d-%H%M%S')}"
    moved = []
    sources = [path.with_name(path.name + suffix) for suffix in ("", "-wal", "-shm", "-journal")]
    cred_dir = credentials.key_file().parent
    if cred_dir.exists():
        sources += [item for item in cred_dir.iterdir() if item.name.startswith(key + ".")]
    for source in sources:
        if not source.exists():
            continue
        target.mkdir(parents=True, exist_ok=True)
        with study_store.schema_lock:
            shutil.move(str(source), str(target / source.name))
        moved.append(source.name)
    return {"deleted": True, "files": len(moved)}
