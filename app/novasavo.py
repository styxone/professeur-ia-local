"""NovaSavo (novasavo.com) free French courses catalog, course importer, account login & certificates sync."""
import html
import os
from html import unescape
from http.cookiejar import CookieJar
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from fastapi import HTTPException

from . import credentials

NOVASAVO_HOSTS = frozenset({"novasavo.com", "www.novasavo.com"})
BASE_URL = "https://novasavo.com"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ProfesseurIA/1.0"

_SEARCH_CACHE = {}
_CACHE_TTL = 900  # 15 minutes

PORTAL_LINKS = {
    "home": f"{BASE_URL}/",
    "courses": f"{BASE_URL}/courses",
    "login": f"{BASE_URL}/login",
    "register": f"{BASE_URL}/register",
    "certificates": f"{BASE_URL}/dashboard/certificates",
    "verify": f"{BASE_URL}/certificate-verification",
}

CURATED_COURSES = [
    {
        "slug": "reseaux-informatiques",
        "title": "Réseaux Informatiques",
        "category": "Technologie & IT",
        "summary": "Fondements et technologies avancées des réseaux d'entreprise : Ethernet, Wi-Fi, routage, VLAN, protocoles et sécurité réseau.",
        "url": f"{BASE_URL}/course/reseaux-informatiques",
    },
    {
        "slug": "certification-ccna-cisco-preparation-complete",
        "title": "Certification CCNA Cisco — Préparation complète",
        "category": "Technologie & IT",
        "summary": "Préparation structurée à la certification réseau Cisco CCNA : adressage IP, routage, commutation et sécurité.",
        "url": f"{BASE_URL}/course/certification-ccna-cisco-preparation-complete",
    },
    {
        "slug": "apprendre-python",
        "title": "Apprendre Python",
        "category": "Programmation",
        "summary": "Acquisition complète des fondamentaux du langage Python : variables, boucles, fonctions, fichiers et projets pratiques.",
        "url": f"{BASE_URL}/course/apprendre-python",
    },
    {
        "slug": "science-des-donnees-avec-python",
        "title": "Science des Données avec Python",
        "category": "Science des Données",
        "summary": "Manipulation, nettoyage, visualisation et analyse de données avec Python pour les métiers Data.",
        "url": f"{BASE_URL}/course/science-des-donnees-avec-python",
    },
    {
        "slug": "analyse-de-donnees-avec-power-bi",
        "title": "Analyse de Données avec Power BI",
        "category": "Science des Données",
        "summary": "Créer des tableaux de bord interactifs, modéliser vos données et maîtriser DAX dans Microsoft Power BI.",
        "url": f"{BASE_URL}/course/analyse-de-donnees-avec-power-bi",
    },
    {
        "slug": "analyse-de-donnees-avec-python-et-sql",
        "title": "Analyse de données avec Python et SQL",
        "category": "Science des Données",
        "summary": "Combiner requêtes SQL et scripts Python pour analyser et automatiser vos rapports métier.",
        "url": f"{BASE_URL}/course/analyse-de-donnees-avec-python-et-sql",
    },
    {
        "slug": "developpement-web-python",
        "title": "Développement Web Python",
        "category": "Programmation",
        "summary": "Construire des applications web modernes avec Python, backend, routes, bases de données et déploiement.",
        "url": f"{BASE_URL}/course/developpement-web-python",
    },
    {
        "slug": "comptabilite-generale",
        "title": "Comptabilité Générale",
        "category": "Finance & Gestion",
        "summary": "Principes comptables, bilan, compte de résultat, écritures quotidiennes et clôture d'exercice.",
        "url": f"{BASE_URL}/course/comptabilite-generale",
    },
    {
        "slug": "gestion-dentreprise",
        "title": "Gestion d'Entreprise",
        "category": "Finance & Gestion",
        "summary": "Piloter une entreprise : stratégie, organisation, gestion financière, opérations et prise de décision.",
        "url": f"{BASE_URL}/course/gestion-dentreprise",
    },
    {
        "slug": "gestion-des-ressources-humaines-grh",
        "title": "Gestion des Ressources Humaines (GRH)",
        "category": "Management & RH",
        "summary": "Recrutement, formation, évaluation des performances, droit du travail et gestion des talents.",
        "url": f"{BASE_URL}/course/gestion-des-ressources-humaines-grh",
    },
    {
        "slug": "marketing-digital",
        "title": "Marketing Digital",
        "category": "Marketing",
        "summary": "SEO, réseaux sociaux, publicité en ligne, stratégie de contenu et mesure de la performance digitale.",
        "url": f"{BASE_URL}/course/marketing-digital",
    },
    {
        "slug": "supply-chain-et-logistique",
        "title": "Supply Chain et Logistique",
        "category": "Logistique",
        "summary": "Gestion des flux, approvisionnement, stocks, entreposage et optimisation de la chaîne logistique.",
        "url": f"{BASE_URL}/course/supply-chain-et-logistique",
    },
    {
        "slug": "initiation-a-langlais",
        "title": "Initiation à l'Anglais",
        "category": "Langues",
        "summary": "Bases essentielles de l'anglais professionnel et quotidien : grammaire, vocabulaire et expression orale.",
        "url": f"{BASE_URL}/course/initiation-a-langlais",
    },
    {
        "slug": "prise-de-parole-efficace-et-eloquence",
        "title": "Prise de Parole Efficace et Éloquence",
        "category": "Développement personnel",
        "summary": "Structurer un discours clair, gérer le trac et convaincre à l'oral en contexte professionnel.",
        "url": f"{BASE_URL}/course/prise-de-parole-efficace-et-eloquence",
    },
    {
        "slug": "sante-et-securite-au-travail-sst",
        "title": "Santé et Sécurité au Travail (SST)",
        "category": "Qualité & Sécurité",
        "summary": "Prévention des risques professionnels, conformité réglementaire et culture sécurité en entreprise.",
        "url": f"{BASE_URL}/course/sante-et-securite-au-travail-sst",
    },
    {
        "slug": "sap-pour-debutants",
        "title": "SAP pour Débutants",
        "category": "Technologie & IT",
        "summary": "Découverte de l'ERP SAP, navigation, modules clés (FI, MM, SD) et processus métier en entreprise.",
        "url": f"{BASE_URL}/course/sap-pour-debutants",
    },
]


def is_novasavo_url(url):
    try:
        parsed = urllib.parse.urlsplit(str(url or "").strip())
    except ValueError:
        return False
    return parsed.scheme == "https" and (parsed.hostname or "").lower() in NOVASAVO_HOSTS


def normalize_course_url(url):
    raw = str(url or "").strip()
    if raw.startswith("/course/"):
        raw = BASE_URL + raw
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in NOVASAVO_HOSTS:
        raise HTTPException(400, "Lien NovaSavo invalide. Utilisez une adresse https://novasavo.com/course/…")
    path = parsed.path.rstrip("/")
    if not path.startswith("/course/"):
        raise HTTPException(400, "Indiquez l'adresse d'un cours NovaSavo (ex. https://novasavo.com/course/reseaux-informatiques).")
    return f"{BASE_URL}{path}"


class _RestrictedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        if not is_novasavo_url(target):
            raise HTTPException(400, "Redirection externe bloquée par sécurité.")
        return super().redirect_request(req, fp, code, msg, headers, target)


def _build_opener():
    jar = CookieJar()
    return urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar),
        _RestrictedRedirectHandler(),
    ), jar


def _http_get(opener, url, timeout=14, max_bytes=350_000):
    if not is_novasavo_url(url):
        raise HTTPException(400, "Hôte NovaSavo non autorisé.")
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "fr-FR,fr;q=0.9",
    })
    with opener.open(req, timeout=timeout) as resp:
        final_url = resp.geturl()
        if not is_novasavo_url(final_url):
            raise HTTPException(400, "Redirection externe refusée.")
        return final_url, resp.read(max_bytes).decode("utf-8", errors="replace")


def _clean_text(fragment):
    text = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", fragment, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", unescape(text)).strip()


def _parse_search_cards(html_text):
    items = []
    seen = set()
    pattern = re.compile(r'<a[^>]+href=["\']((?:https://(?:www\.)?novasavo\.com)?/course/([a-z0-9-]+))["\'][^>]*>(.*?)</a>', re.S | re.I)
    for match in pattern.finditer(html_text):
        slug = match.group(2).lower()
        if slug in seen or len(slug) < 3:
            continue
        inner = _clean_text(match.group(3))
        if len(inner) < 12:
            continue
        # Strip leading badges like "Populaire", "Gratuit", "Nouveau"
        cleaned = re.sub(r"^(?:Populaire|Gratuit|Nouveau|Certificat)\s+", "", inner, flags=re.I)
        cleaned = re.sub(r"^(?:Populaire|Gratuit|Nouveau|Certificat)\s+", "", cleaned, flags=re.I)
        # Extract title from heading tag if present inside anchor
        h_match = re.search(r"<h[2-5][^>]*>(.*?)</h[2-5]>", match.group(3), re.S | re.I)
        title = _clean_text(h_match.group(1)) if h_match else ""
        if not title:
            title = slug.replace("-", " ").capitalize()
        p_match = re.search(r"<p[^>]*>(.*?)</p>", match.group(3), re.S | re.I)
        summary = _clean_text(p_match.group(1)) if p_match else cleaned[:180]
        if summary.lower().startswith(title.lower()):
            summary = summary[len(title):].strip(" -–:·")
        cat_match = re.search(r"<span[^>]*>(.*?)</span>", match.group(3), re.S | re.I)
        category = _clean_text(cat_match.group(1)) if cat_match else "Formation NovaSavo"
        if category.lower() in {"populaire", "gratuit", "nouveau"}:
            category = "Formation NovaSavo"
        seen.add(slug)
        items.append({
            "slug": slug,
            "title": title[:140],
            "category": category[:60] or "Formation NovaSavo",
            "summary": (summary or title)[:220],
            "url": f"{BASE_URL}/course/{slug}",
        })
        if len(items) >= 24:
            break
    return items


def search_catalog(query="", category=""):
    q = str(query or "").strip()
    cat = str(category or "").strip().lower()
    if not q:
        rows = [dict(item) for item in CURATED_COURSES]
        if cat:
            rows = [r for r in rows if cat in r["category"].lower()]
        return {"items": rows, "source": "curated", "total": len(rows), "portals": PORTAL_LINKS}

    cache_key = q.lower()
    now = time.monotonic()
    cached = _SEARCH_CACHE.get(cache_key)
    if cached and now - cached["ts"] < _CACHE_TTL:
        rows = list(cached["items"])
        source = cached["source"]
    else:
        rows = []
        source = "live"
        try:
            opener, _ = _build_opener()
            url = f"{BASE_URL}/courses?q={urllib.parse.quote(q)}"
            _, html_text = _http_get(opener, url, timeout=12, max_bytes=260_000)
            rows = _parse_search_cards(html_text)
        except Exception:
            rows = []
            source = "curated"
        if not rows:
            ql = q.lower()
            rows = [
                dict(item) for item in CURATED_COURSES
                if ql in item["title"].lower() or ql in item["summary"].lower() or ql in item["category"].lower()
            ]
            source = "curated"
        _SEARCH_CACHE[cache_key] = {"ts": now, "items": rows, "source": source}

    if cat:
        rows = [r for r in rows if cat in r["category"].lower()]
    return {"items": rows, "source": source, "total": len(rows), "portals": PORTAL_LINKS}


def login_session(email, password):
    """Authenticate against NovaSavo (Laravel CSRF login) and return an authenticated opener."""
    email = str(email or "").strip()
    password = str(password or "")
    if not email or "@" not in email or not password:
        raise HTTPException(400, "Indiquez votre adresse e-mail et votre mot de passe NovaSavo.")
    opener, _ = _build_opener()
    try:
        _, login_html = _http_get(opener, PORTAL_LINKS["login"], timeout=14)
    except Exception as exc:
        raise HTTPException(502, "Impossible de joindre la page de connexion NovaSavo.") from exc
    token_match = re.search(r'name=["\']_token["\'][^>]+value=["\']([^"\']+)["\']', login_html, re.I)
    if not token_match:
        token_match = re.search(r'name=["\']csrf-token["\'][^>]+content=["\']([^"\']+)["\']', login_html, re.I)
    if not token_match:
        raise HTTPException(502, "Jeton de sécurité NovaSavo introuvable. Connectez-vous directement sur novasavo.com.")

    form = urllib.parse.urlencode({
        "_token": token_match.group(1),
        "email": email,
        "password": password,
        "remember": "on",
    }).encode("utf-8")
    req = urllib.request.Request(
        PORTAL_LINKS["login"],
        data=form,
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": BASE_URL,
            "Referer": PORTAL_LINKS["login"],
        },
        method="POST",
    )
    try:
        with opener.open(req, timeout=16) as resp:
            final_url = resp.geturl()
            body = resp.read(160_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403, 419, 422):
            raise HTTPException(401, "Identifiants NovaSavo refusés ou vérification requise sur novasavo.com.") from exc
        raise HTTPException(502, f"NovaSavo a répondu avec le code {exc.code}.") from exc
    except Exception as exc:
        raise HTTPException(502, "Erreur réseau lors de la connexion à NovaSavo.") from exc

    if "/login" in urllib.parse.urlsplit(final_url).path.lower():
        raise HTTPException(401, "Connexion NovaSavo refusée : vérifiez votre e-mail et votre mot de passe.")
    return opener, final_url, body


def _parse_certificates_html(html_text):
    certs = []
    seen = set()
    # Look for certificate download/view/verify links on /dashboard/certificates
    link_re = re.compile(
        r'<a[^>]+href=["\']([^"\']*(?:certificate|certificat|download|pdf|verify)[^"\']*)["\'][^>]*>(.*?)</a>',
        re.S | re.I,
    )
    for m in link_re.finditer(html_text):
        href = urllib.parse.urljoin(BASE_URL, unescape(m.group(1)))
        if not is_novasavo_url(href):
            continue
        path = urllib.parse.urlsplit(href).path.lower()
        if path in {"/certificate", "/about-our-certificate", "/certificate-verification", "/dashboard/certificates"}:
            continue
        if href in seen:
            continue
        seen.add(href)
        label = _clean_text(m.group(2)) or "Certificat NovaSavo"
        certs.append({
            "title": label[:140],
            "url": href,
            "download_url": href,
        })
    return certs[:40]


def fetch_certificates():
    cfg = credentials.novasavo_config()
    if not cfg:
        return {
            "connected": False,
            "email": "",
            "certificates": [],
            "message": "Connectez votre compte NovaSavo pour synchroniser vos certificats.",
            "portals": PORTAL_LINKS,
        }
    opener, _, _ = login_session(cfg["email"], cfg["password"])
    final_url, html_text = _http_get(opener, PORTAL_LINKS["certificates"], timeout=16)
    if "/login" in urllib.parse.urlsplit(final_url).path.lower():
        raise HTTPException(401, "Session NovaSavo expirée. Vérifiez vos identifiants.")
    certs = _parse_certificates_html(html_text)
    return {
        "connected": True,
        "email": cfg["email"],
        "certificates": certs,
        "count": len(certs),
        "portals": PORTAL_LINKS,
    }


def parse_course_page(url, html_text):
    """Extract rich structured French syllabus, sections & exam link from a NovaSavo course page."""
    title_m = re.search(r"<h1[^>]*>(.*?)</h1>", html_text, re.S | re.I)
    if not title_m:
        title_m = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.S | re.I)
    title = _clean_text(title_m.group(1)) if title_m else "Formation NovaSavo"
    title = re.sub(r"\s*[—–-]\s*Formation en Ligne.*$", "", title, flags=re.I).strip()
    title = re.sub(r"\s*[-|]\s*NovaSavo\s*$", "", title, flags=re.I).strip() or "Formation NovaSavo"

    # Locate official quiz/exam URL on NovaSavo so user can pass the exam & get their certificate
    exam_m = re.search(r'href=["\']((?:https://(?:www\.)?novasavo\.com)?/course/[a-z0-9-]+/quiz/\d+)["\']', html_text, re.I)
    exam_url = urllib.parse.urljoin(BASE_URL, exam_m.group(1)) if exam_m else url

    # Remove nav, footer, scripts, styles
    body_m = re.search(r"<main[^>]*>(.*?)</main>", html_text, re.S | re.I)
    body = body_m.group(1) if body_m else html_text
    body = re.sub(r"<(script|style|noscript|svg|nav|footer|form)[^>]*>.*?</\1>", "\n", body, flags=re.S | re.I)

    # Agent 2 (owner video 8): FAQ questions sit in <details><summary> blocks that the
    # paragraph extraction ignored, so only the answers survived ("Parce que rien…"). Each
    # question is now kept with its answer as one paragraph.
    def _faq_pair(match):
        question = _clean_text(match.group(1))
        answer = _clean_text(match.group(2))
        if not question or not answer:
            return "\n"
        return f"<p>{html.escape(question)} {html.escape(answer)}</p>"

    body = re.sub(r"<details[^>]*>\s*<summary[^>]*>(.*?)</summary>(.*?)</details>", _faq_pair,
                  body, flags=re.S | re.I)

    # Split into structured chapters on h2 / h3 headings
    parts = re.split(r"(<h[23][^>]*>.*?</h[23]>)", body, flags=re.S | re.I)
    sections = []
    cur_heading = "Présentation du cours"
    cur_chunks = []

    skip_headings = {
        "apprentissage assisté par ia",
        "documente ta compétence",
        "démarque-toi sur ton cv",
        "comment obtenir ton certificat",
        "cours similaires",
        "avis des étudiants",
        "autres cours",
    }

    def flush():
        nonlocal cur_chunks
        joined = "\n".join(line for line in cur_chunks if line).strip()
        if len(joined) >= 60 and cur_heading.lower() not in skip_headings:
            sections.append({"title": cur_heading[:120], "text": joined[:4500]})
        cur_chunks = []

    for part in parts:
        if not part:
            continue
        hm = re.match(r"^<h[23][^>]*>(.*?)</h[23]>$", part, re.S | re.I)
        if hm:
            flush()
            cur_heading = _clean_text(hm.group(1)) or "Module"
            continue
        # Extract readable paragraphs & list items
        blocks = re.findall(r"<(?:p|li|dd|dt|div)[^>]*>(.*?)</(?:p|li|dd|dt|div)>", part, re.S | re.I)
        seen_lines = set()
        for blk in blocks:
            if "<div" in blk.lower() or "<p" in blk.lower():
                continue
            line = _clean_text(blk)
            if len(line) < 20 or line in seen_lines:
                continue
            if any(noise in line.lower() for noise in (
                "inscris-toi maintenant", "aller au contenu principal",
                "certificat à partir de", "y a-t-il quelque chose que tu aimerais",
                "accepte les cookies", "politique de confidentialité",
            )):
                continue
            seen_lines.add(line)
            cur_chunks.append(line)
    flush()

    if not sections:
        fallback = _clean_text(body)[:5000]
        if fallback:
            sections = [{"title": title, "text": fallback}]

    # The exam guide is not course content (owner video 8): it is kept in the source
    # metadata (exam_url) shown by the interface, not appended as a page to teach.
    if os.getenv("PROFESSEUR_NOVASAVO_EXAM_PAGE") == "1":
      sections.append({
        "title": "Examen officiel & Certificat NovaSavo",
        "text": (
            f"Pour valider votre formation « {title} » et télécharger votre certificat officiel NovaSavo :\n"
            f"1. Terminez l'étude et les quiz d'entraînement dans Professeur IA.\n"
            f"2. Ouvrez la page officielle du cours sur NovaSavo : {url}\n"
            f"3. Passez l'examen officiel sur NovaSavo : {exam_url}\n"
            f"4. Téléchargez et vérifiez vos certificats depuis votre espace : {PORTAL_LINKS['certificates']}"
        ),
    })

    return {
        "title": title,
        "url": url,
        "exam_url": exam_url,
        "sections": sections[:40],
    }


def fetch_course(url):
    clean_url = normalize_course_url(url)
    cfg = credentials.novasavo_config()
    opener = None
    authenticated = False
    if cfg:
        try:
            opener, _, _ = login_session(cfg["email"], cfg["password"])
            authenticated = True
        except HTTPException:
            opener = None
    if opener is None:
        opener, _ = _build_opener()
    final_url, html_text = _http_get(opener, clean_url, timeout=16, max_bytes=420_000)
    parsed = parse_course_page(final_url, html_text)
    parsed["authenticated"] = authenticated
    return parsed
