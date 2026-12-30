"""Outside course sites shown as links (Alison, Cursa…) and the search over every course source.

Alison's terms forbid copying or repackaging its course material, and Cursa forbids mass copying
of its catalogue, so these sites are link-only: Professeur IA lists the course title, its length and
a link that opens the course on the site. Nothing is fetched from them at run time.
"""

import unicodedata
from urllib.parse import quote_plus

from .course_sites_data import SITE_COURSES
from .learn_import import token_in

SITES = {
    "alison": {
        "name": "Alison",
        "home": {"fr": "https://alison.com/fr", "en": "https://alison.com/"},
        # The French listing ignores ?query=, the English one honours it (checked 2026-12-27).
        "search": "https://alison.com/courses?query={q}",
        "note_fr": "Cours gratuits en anglais pour la plupart ; le certificat est payant.",
        "note_en": "Free courses, mostly in English; certificates are paid.",
    },
    "cursa": {
        "name": "Cursa",
        "home": {"fr": "https://cursa.app/cours-online-linformatique-gratuits", "en": "https://cursa.app/cours-online-linformatique-gratuits"},
        "search": "",
        "note_fr": "Cours vidéo gratuits en français, avec exercices.",
        "note_en": "Free video courses in French, with exercises.",
    },
}


def _fold(text):
    text = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _tokens(q):
    return [tok for tok in _fold(q).replace("+", " plus ").split() if len(tok) > 1 or tok.isdigit()]


def site_info(site, language="fr"):
    meta = SITES[site]
    return {
        "site": site,
        "name": meta["name"],
        "home": meta["home"]["fr" if language == "fr" else "en"],
        "note": meta["note_fr" if language == "fr" else "note_en"],
    }


def search_link(site, q):
    template = SITES.get(site, {}).get("search") or ""
    return template.format(q=quote_plus(q.strip())) if template and q.strip() else ""


def query_site_courses(site, q="", limit=60):
    tokens = _tokens(q)
    rows = []
    for item in SITE_COURSES:
        if item["site"] != site:
            continue
        if tokens:
            hay = _fold(item["title"] + " " + item.get("topics", ""))
            if any(not token_in(tok, hay) for tok in tokens):
                continue
        rows.append(item)
    return {"total": len(rows), "items": [dict(r) for r in rows[:limit]]}


def matches(text, q):
    tokens = _tokens(q)
    hay = _fold(text)
    return bool(tokens) and all(token_in(tok, hay) for tok in tokens)
