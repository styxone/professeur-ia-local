"""Import public Microsoft Learn training units and browse the official free catalog."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
import unicodedata
from urllib.parse import urljoin, urlsplit

from fastapi import HTTPException

HOST = "learn.microsoft.com"
ROOT = f"https://{HOST}"
CATALOG_API = f"{ROOT}/api/catalog/"
SLUG = r"[a-z0-9][a-z0-9-]{0,159}"
ROUTE = re.compile(rf"/(?:[a-z]{{2,3}}-[a-z]{{2,4}}/)?training/(courses|paths|modules)/({SLUG})(?:/({SLUG}))?/?")
MAX_MODULES = 20
MAX_COURSE_MODULES = 50
MAX_UNITS = 120
MAX_COURSE_UNITS = 320
MAX_COURSE_CHARS = 2_200_000
CATALOG_SCHEMA = 2
CATALOG_TTL_SECONDS = 24 * 3600
_CATALOG_MEMORY = {}

LEVEL_ORDER = {"beginner": 0, "intermediate": 1, "advanced": 2}
DEFAULT_LEVEL_NAMES = {
    "fr-fr": {"beginner": "Débutant", "intermediate": "Intermédiaire", "advanced": "Avancé"},
    "en-us": {"beginner": "Beginner", "intermediate": "Intermediate", "advanced": "Advanced"},
}


def route(url):
    try:
        target = urlsplit(url)
        if target.scheme != "https" or target.hostname != HOST or target.netloc.lower() not in {HOST, HOST + ":443"}:
            return None
        match = ROUTE.fullmatch(target.path)
        if match and not (match[1] in {"paths", "courses"} and match[3]):
            return match.groups()
    except ValueError:
        pass
    return None


def address(key, locale):
    kind, slug, unit = key
    path = f"{ROOT}/{locale}/training/{kind}/{slug}/"
    return path + unit if unit else path


class LearnPage(HTMLParser):
    def __init__(self, data):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.title = []
        self.content = []
        self.content_locale = ""
        self.depth = 0
        self.heading = False
        self.skip = None
        self.feed(data)
        self.close()

    def handle_starttag(self, tag, attrs):
        if self.skip:
            return
        attributes = dict(attrs)
        if tag in {"script", "style", "noscript", "iframe"}:
            self.skip = tag
        elif tag == "meta" and attributes.get("name") == "ms.contentlocale":
            self.content_locale = (attributes.get("content") or "").lower()
        elif tag == "h1" and not self.title:
            self.heading = True
        elif tag == "div" and (self.depth or attributes.get("id") == "module-unit-content"):
            self.depth += 1
        elif tag == "br" and self.depth:
            self.content.append("\n")
        elif tag == "a" and attributes.get("href"):
            self.links.append(attributes["href"])

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip:
                self.skip = None
            return
        if tag == "h1":
            self.heading = False
        if self.depth and tag in {"p", "li", "h2", "h3", "h4", "pre", "tr", "div"}:
            self.content.append("\n")
        if self.depth and tag == "div":
            self.depth -= 1

    def handle_data(self, data):
        if not self.skip:
            if self.heading:
                self.title.append(data)
            if self.depth:
                self.content.append(data)

    @property
    def name(self):
        return " ".join("".join(self.title).split())

    @property
    def text(self):
        return "\n".join(line.strip() for line in "".join(self.content).splitlines() if line.strip())


def extract_official_quiz_from_html(raw_html: str) -> list[dict]:
    """Extract official multiple-choice questions and options from a Microsoft Learn knowledge-check HTML page."""
    if not raw_html or "quiz-question" not in raw_html:
        return []
    import html as html_lib

    blocks = re.split(r'<div[^>]+class="[^"]*\bquiz-question\b[^"]*"[^>]*>', raw_html)[1:]
    questions: list[dict] = []
    seen: set[str] = set()
    for blk in blocks:
        qm = re.search(r'class="[^"]*\bfield-label\b[^"]*"[^>]*>(.*?)</div>', blk, re.S | re.I)
        if not qm:
            continue
        qtxt = re.sub(r"<[^>]+>", " ", qm.group(1))
        qtxt = " ".join(html_lib.unescape(qtxt).split())
        qtxt = re.sub(r"^\d+\.\s*", "", qtxt).strip()
        if len(qtxt) < 8 or qtxt in seen:
            continue
        choices_raw = re.findall(r'class="[^"]*\bradio-label-text\b[^"]*"[^>]*>(.*?)</div>', blk, re.S | re.I)
        options = []
        for ch in choices_raw:
            ct = " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", ch)).split()).strip()
            if ct and ct not in options:
                options.append(ct)
        if len(options) >= 2:
            seen.add(qtxt)
            questions.append({"question": qtxt[:800], "options": [o[:400] for o in options[:5]]})
    return questions


def children(page, url, predicate):
    keys = (route(urljoin(url, link)) for link in page.links)
    return list(dict.fromkeys(key for key in keys if key and predicate(key)))


def _resolve_course_modules(slug, preferred, fetch_json):
    if fetch_json is None:
        raise HTTPException(422, "Import de cours Microsoft Learn indisponible sans catalogue API.")
    course_data = fetch_json(f"{CATALOG_API}?locale={preferred}&type=courses&uid=course.{slug}")
    courses = course_data.get("courses") or []
    if not courses and preferred != "en-us":
        course_data = fetch_json(f"{CATALOG_API}?locale=en-us&type=courses&uid=course.{slug}")
        courses = course_data.get("courses") or []
    if not courses:
        raise HTTPException(422, "Cours Microsoft Learn introuvable dans le catalogue officiel.")
    course = courses[0]
    course_num = _clean_text(course.get("course_number"))
    raw_title = _clean_text(course.get("title"), 220)
    course_title = f"{course_num} : {raw_title}" if course_num and course_num.lower() not in raw_title.lower() else raw_title
    guide = course.get("study_guide") or []
    lp_uids = [g["uid"] for g in guide if isinstance(g, dict) and g.get("type") == "learningPath" and g.get("uid")]
    direct_mod_uids = [g["uid"] for g in guide if isinstance(g, dict) and g.get("type") == "module" and g.get("uid")]

    mod_uids = []
    if lp_uids:
        lp_map = {}
        for i in range(0, len(lp_uids), 20):
            batch = ",".join(lp_uids[i:i + 20])
            res = fetch_json(f"{CATALOG_API}?locale={preferred}&type=learningPaths&uid={batch}")
            for lp in (res.get("learningPaths") or []):
                if lp.get("uid"):
                    lp_map[lp["uid"]] = lp
        for uid in lp_uids:
            lp = lp_map.get(uid)
            if lp:
                mod_uids.extend(lp.get("modules") or [])
    mod_uids.extend(direct_mod_uids)
    mod_uids = list(dict.fromkeys(mod_uids))[:MAX_COURSE_MODULES]
    if not mod_uids:
        raise HTTPException(422, "Ce cours Microsoft Learn ne contient aucun module public associé.")

    mod_map = {}
    for i in range(0, len(mod_uids), 25):
        batch = ",".join(mod_uids[i:i + 25])
        res = fetch_json(f"{CATALOG_API}?locale={preferred}&type=modules&uid={batch}")
        for m in (res.get("modules") or []):
            if m.get("uid"):
                mod_map[m["uid"]] = m

    module_keys = []
    for uid in mod_uids:
        m = mod_map.get(uid)
        k = route(_clean_url(m.get("url"))) if m else None
        if k and k[0] == "modules" and not k[2]:
            module_keys.append(k)
    if not module_keys:
        raise HTTPException(422, "Aucun module public exploitable trouvé pour ce cours Microsoft Learn.")
    return course_title, module_keys


def import_course(url, language, fetch, save, fetch_json=None):
    key = route(url)
    if key is None:
        raise HTTPException(422, "Choisissez un lien HTTPS vers un cours, un parcours, un module ou une unité Microsoft Learn")
    preferred = "fr-fr" if language == "fr" else "en-us"

    def load(item):
        for locale in dict.fromkeys((preferred, "en-us")):
            target = address(item, locale)
            try:
                page = LearnPage(fetch(target))
            except HTTPException as error:
                if error.status_code != 422 or locale == "en-us":
                    raise
                continue
            if page.name:
                return page, target, page.content_locale or locale
        raise HTTPException(422, "Le contenu Microsoft Learn est indisponible")

    is_cert_course = key[0] == "courses"
    if is_cert_course:
        course_title, modules = _resolve_course_modules(key[1], preferred, fetch_json)
        canonical = address(key, preferred)
        overview = None
        overview_locale = preferred
    else:
        overview, canonical, overview_locale = load(key)
        course_title = overview.name
        modules = children(overview, canonical, lambda child: child[0] == "modules" and not child[2])
        if key[0] == "paths":
            if not modules or len(modules) > MAX_MODULES:
                raise HTTPException(422, "Ce parcours doit contenir de 1 à 20 modules publics")
        elif not key[2]:
            modules = [key]

    def module_units(module):
        try:
            page, target, _ = (overview, canonical, preferred) if (overview is not None and module == key) else load(module)
        except HTTPException:
            if is_cert_course:
                return []
            raise
        units = children(page, target, lambda child: child[:2] == module[:2] and child[2])
        if not units and not is_cert_course:
            raise HTTPException(422, f"Aucune unité publique trouvée dans {page.name}")
        return units

    max_workers = 8 if is_cert_course else 6
    unit_cap = MAX_COURSE_UNITS if is_cert_course else MAX_UNITS
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        units = [key] if key[2] else list(dict.fromkeys(
            unit for group in pool.map(module_units, modules) for unit in group))
        if len(units) > unit_cap:
            if is_cert_course:
                units = units[:unit_cap]
            else:
                raise HTTPException(422, "Ce parcours dépasse 120 unités. Importez ses modules séparément.")
        if key[2]:
            loaded = [(overview, canonical, overview_locale)]
        elif is_cert_course:
            def safe_load(unit_key):
                try:
                    return load(unit_key)
                except HTTPException:
                    return None
            loaded = [row for row in pool.map(safe_load, units) if row is not None]
        else:
            loaded = list(pool.map(load, units))

    pages, entries = [], []
    total_chars = 0
    truncated = False
    for page, target, locale in loaded:
        fallback = ("Cette unité interactive est accessible via son lien officiel." if language == "fr" else
                    "Open this interactive unit via its official link.")
        page_text = f"{page.name}\n\n{page.text or fallback}"
        if is_cert_course and total_chars + len(page_text) > MAX_COURSE_CHARS:
            truncated = True
            break
        total_chars += len(page_text)
        entries.append({"title": page.name, "url": target, "language": locale, "text_available": bool(page.text)})
        pages.append(page_text)
    if not any(entry["text_available"] for entry in entries):
        raise HTTPException(422, "Aucune leçon avec du texte public dans ce cours")
    warnings = []
    if truncated:
        warnings.append("Cours très volumineux : les premières unités principales ont été importées. Vous pouvez aussi importer chaque parcours séparément.")
    if any(not entry["text_available"] for entry in entries):
        warnings.append("Certaines unités interactives s’ouvrent sur Microsoft Learn.")
    if language == "fr" and any(not entry["language"].startswith("fr") for entry in entries):
        warnings.append("Certaines unités sont disponibles en anglais. Le tuteur peut les expliquer en français.")
    source = {"url": canonical, "provider": "microsoft-learn", "units": entries}
    return save(course_title, pages, warnings, ("source", source), preserve_layout=True)


def token_variants(tok):
    """'az900' also matches 'az-900' and 'az-900' also matches 'az900' (exam codes said or typed without the dash)."""
    out = {tok}
    dashed = re.sub(r"^([a-z]{2,})(\d{2,})", r"\1-\2", tok)
    out.add(dashed)
    if "-" in tok:
        out.add(tok.replace("-", ""))
    return out


def token_in(tok, text):
    return any(v in text for v in token_variants(tok))


def _fold(text):
    normalized = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(ch for ch in normalized if not unicodedata.combining(ch)).casefold()


def _clean_text(text, limit=None):
    cleaned = " ".join(str(text or "").split())
    return cleaned[:limit] if limit else cleaned


def _clean_url(url):
    raw = str(url or "").split("?", 1)[0].split("#", 1)[0].strip()
    return raw if route(raw) else ""


def _catalog_cache_file(cache_dir, locale):
    return Path(cache_dir) / f"mslearn_catalog_{locale}.json"


def _normalize_catalog(raw, locale):
    products_map = {
        str(entry["id"]): _clean_text(entry.get("name") or entry["id"])
        for entry in (raw.get("products") or [])
        if isinstance(entry, dict) and entry.get("id")
    }
    roles_map = {
        str(entry["id"]): _clean_text(entry.get("name") or entry["id"])
        for entry in (raw.get("roles") or [])
        if isinstance(entry, dict) and entry.get("id")
    }
    levels_map = dict(DEFAULT_LEVEL_NAMES.get(locale, DEFAULT_LEVEL_NAMES["fr-fr"]))
    for entry in (raw.get("levels") or []):
        if isinstance(entry, dict) and entry.get("id"):
            levels_map[str(entry["id"])] = _clean_text(entry.get("name") or entry["id"])

    items = []
    seen_urls = set()
    product_counts = Counter()
    role_counts = Counter()
    level_counts = Counter()

    def add_group(entries, kind):
        for entry in (entries or []):
            if not isinstance(entry, dict):
                continue
            url = _clean_url(entry.get("url"))
            raw_title = _clean_text(entry.get("title"), 240)
            course_num = _clean_text(entry.get("course_number"), 40) if kind == "course" else ""
            title = f"{course_num} : {raw_title}" if course_num and course_num.lower() not in raw_title.lower() else raw_title
            if not url or not title or url in seen_urls:
                continue
            seen_urls.add(url)
            products = list(dict.fromkeys(str(p) for p in (entry.get("products") or []) if p))
            roles = list(dict.fromkeys(str(r) for r in (entry.get("roles") or []) if r))
            levels = list(dict.fromkeys(str(l) for l in (entry.get("levels") or []) if l))
            for p in products:
                product_counts[p] += 1
            for r in roles:
                role_counts[r] += 1
            for l in levels:
                level_counts[l] += 1
            raw_summary = re.sub(r"<[^>]+>", " ", str(entry.get("summary") or "")) if kind == "course" else entry.get("summary")
            if kind == "course":
                guide_uids = [str(g["uid"]) for g in (entry.get("study_guide") or []) if isinstance(g, dict) and g.get("uid")]
                duration = max(0, int(round(float(entry.get("duration_in_hours") or 0) * 60)))
                children_count = len(guide_uids)
                popularity = round(float(entry.get("popularity") or 0.85), 4)
            else:
                guide_uids = [str(m) for m in (entry.get("modules") or []) if m] if kind == "path" else []
                duration = max(0, int(entry.get("duration_in_minutes") or 0))
                children_count = max(0, int(entry.get("number_of_children") or 0))
                popularity = round(float(entry.get("popularity") or 0.0), 4)
            item = {
                "uid": _clean_text(entry.get("uid") or url, 240),
                "kind": kind,
                "title": title,
                "summary": _clean_text(raw_summary, 360),
                "url": url,
                "duration": duration,
                "children": children_count,
                "levels": levels,
                "products": products,
                "roles": roles,
                "popularity": popularity,
                "last_modified": str(entry.get("last_modified") or "")[:10],
                "modules": guide_uids,
            }
            items.append(item)

    add_group(raw.get("courses"), "course")
    add_group(raw.get("learningPaths"), "path")
    add_group(raw.get("modules"), "module")
    items.sort(key=lambda item: (-item["popularity"], item["title"].casefold()))

    def facet_list(counts, labels, sort_by_level=False):
        rows = [
            {"id": key, "name": labels.get(key, key.replace("-", " ").title()), "count": count}
            for key, count in counts.items()
            if count > 0
        ]
        if sort_by_level:
            rows.sort(key=lambda row: (LEVEL_ORDER.get(row["id"], 99), row["name"].casefold()))
        else:
            rows.sort(key=lambda row: (-row["count"], row["name"].casefold()))
        return rows

    return {
        "schema": CATALOG_SCHEMA,
        "locale": locale,
        "cached_at": int(time.time()),
        "courses_total": sum(1 for item in items if item["kind"] == "course"),
        "paths_total": sum(1 for item in items if item["kind"] == "path"),
        "modules_total": sum(1 for item in items if item["kind"] == "module"),
        "products_map": products_map,
        "roles_map": roles_map,
        "levels_map": levels_map,
        "filters": {
            "products": facet_list(product_counts, products_map),
            "roles": facet_list(role_counts, roles_map),
            "levels": facet_list(level_counts, levels_map, sort_by_level=True),
        },
        "items": items,
    }


def _index_catalog(catalog):
    products_map = catalog.get("products_map") or {}
    roles_map = catalog.get("roles_map") or {}
    uid_index = {}
    search_rows = []
    for item in catalog.get("items") or []:
        uid_index[item["uid"]] = item
        title_fold = _fold(item["title"])
        meta_parts = [
            item["summary"],
            item["url"],
            *(products_map.get(p, p) for p in item.get("products") or []),
            *(roles_map.get(r, r) for r in item.get("roles") or []),
            *(item.get("products") or []),
            *(item.get("roles") or []),
        ]
        search_rows.append((item, title_fold, _fold(" ".join(meta_parts))))
    return {**catalog, "_uid_index": uid_index, "_search_rows": search_rows}


def load_catalog(language, cache_dir, fetch_json, *, refresh=False):
    locale = "fr-fr" if language == "fr" else "en-us"
    cache_file = _catalog_cache_file(cache_dir, locale)
    cache_key = (str(cache_file), locale)
    now = time.time()

    if not refresh:
        cached = _CATALOG_MEMORY.get(cache_key)
        if cached and now - cached.get("cached_at", 0) < CATALOG_TTL_SECONDS:
            return cached, True, False
        if cache_file.exists():
            try:
                disk = json.loads(cache_file.read_text(encoding="utf-8"))
                if (isinstance(disk, dict) and disk.get("items") and disk.get("schema") == CATALOG_SCHEMA
                        and now - disk.get("cached_at", 0) < CATALOG_TTL_SECONDS):
                    indexed = _index_catalog(disk)
                    _CATALOG_MEMORY[cache_key] = indexed
                    return indexed, True, False
            except (OSError, ValueError, TypeError):
                pass

    url = f"{CATALOG_API}?locale={locale}&type=courses,learningPaths,modules,products,roles,levels"
    try:
        raw = fetch_json(url)
        normalized = _normalize_catalog(raw, locale)
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = cache_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(normalized, ensure_ascii=False), encoding="utf-8")
            tmp.replace(cache_file)
        except OSError:
            pass
        indexed = _index_catalog(normalized)
        _CATALOG_MEMORY[cache_key] = indexed
        return indexed, False, False
    except HTTPException:
        if cache_file.exists():
            try:
                disk = json.loads(cache_file.read_text(encoding="utf-8"))
                if isinstance(disk, dict) and disk.get("items"):
                    indexed = _index_catalog(disk)
                    _CATALOG_MEMORY[cache_key] = indexed
                    return indexed, True, True
            except (OSError, ValueError, TypeError):
                pass
        raise


def query_catalog(catalog, *, q="", kind="all", product="", role="", level="",
                  path_uid="", page=1, page_size=24, imported_routes=None):
    imported_routes = imported_routes or {}
    tokens = [tok for tok in _fold(q).split() if tok]
    products_map = catalog.get("products_map") or {}
    roles_map = catalog.get("roles_map") or {}
    levels_map = catalog.get("levels_map") or {}

    selected_path = None
    if path_uid:
        selected_path = (catalog.get("_uid_index") or {}).get(path_uid)
        if not selected_path:
            raise HTTPException(404, "Parcours Microsoft Learn introuvable dans le catalogue.")
        uid_index = catalog.get("_uid_index") or {}
        ordered_modules = [uid_index[uid] for uid in selected_path.get("modules") or [] if uid in uid_index]
        rows = [(item, _fold(item["title"]), _fold(item["summary"])) for item in ordered_modules]
    else:
        rows = catalog.get("_search_rows") or []

    matched = []
    for item, title_fold, meta_fold in rows:
        if not path_uid:
            if kind in {"course", "path", "module"} and item["kind"] != kind:
                continue
            if product and product not in (item.get("products") or []):
                continue
            if role and role not in (item.get("roles") or []):
                continue
            if level and level not in (item.get("levels") or []):
                continue
        if tokens:
            title_hits = sum(1 for tok in tokens if token_in(tok, title_fold))
            if any(not token_in(tok, title_fold) and not token_in(tok, meta_fold) for tok in tokens):
                continue
            rank = (0 if title_hits == len(tokens) else (1 if title_hits else 2), -item["popularity"])
        else:
            rank = (0, -item["popularity"]) if not path_uid else (0, 0)
        matched.append((rank, item))

    if tokens and not path_uid:
        matched.sort(key=lambda pair: pair[0])

    total = len(matched)
    page_size = max(1, min(60, int(page_size)))
    pages = max(1, (total + page_size - 1) // page_size)
    page = max(1, min(pages, int(page)))
    start = (page - 1) * page_size
    slice_items = matched[start:start + page_size]

    def present(item):
        key = route(item["url"])
        return {
            "uid": item["uid"],
            "kind": item["kind"],
            "title": item["title"],
            "summary": item["summary"],
            "url": item["url"],
            "duration": item["duration"],
            "children": item["children"],
            "levels": [levels_map.get(l, l) for l in item.get("levels") or []],
            "products": [products_map.get(p, p) for p in (item.get("products") or [])[:4]],
            "roles": [roles_map.get(r, r) for r in (item.get("roles") or [])[:3]],
            "popularity": item["popularity"],
            "last_modified": item["last_modified"],
            "module_count": len(item.get("modules") or []),
            "imported_id": imported_routes.get(key, "") if key else "",
        }

    return {
        "locale": catalog.get("locale", "fr-fr"),
        "cached_at": catalog.get("cached_at", 0),
        "catalog_total": len(catalog.get("items") or []),
        "courses_total": catalog.get("courses_total", 0),
        "paths_total": catalog.get("paths_total", 0),
        "modules_total": catalog.get("modules_total", 0),
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "selected_path": {"uid": selected_path["uid"], "title": selected_path["title"], "url": selected_path["url"]} if selected_path else None,
        "filters": catalog.get("filters") or {"products": [], "roles": [], "levels": []},
        "items": [present(item) for _, item in slice_items],
    }
