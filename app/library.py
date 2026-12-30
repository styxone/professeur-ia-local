"""Library, data portability, model settings and audio study materials."""
import gzip
import http.client
import io
import ipaddress
import json
import os
import re
import socket
import ssl
import threading
import time
from html.parser import HTMLParser
from time import perf_counter
from typing import Literal
from urllib.parse import urljoin, urlsplit

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field, SecretStr, StrictBool

from . import comptia, course_preparation, course_sites, course_source, credentials, core, diagnostics, gemini_live, kokoro_tts, learn_import, learning, media, model, novasavo, open_courses, profile_badges, remote_tts, servicenow, storage, study_store as store, supertonic3_voice, supertonic_voice, updater, voice_consent, voice_fallback, web_study

router = APIRouter()


class Speech(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    language: Literal["fr", "en"] = "fr"
    voice: str = Field(default="", max_length=150)
    rate: float = Field(default=1.0, ge=0.8, le=1.2)
    engine: Literal["local", "kokoro", "edge", "gemini", "openai", "elevenlabs"] = "local"
    # Explicit "strictly local" preference: never fall back to a remote voice.
    local_only: bool = False
    # CL-R8-13: clips of one lesson share a voice session so the voice that answered
    # the first clip keeps speaking (no Vivienne <-> Siwis switch inside a lesson).
    voice_session: str = Field(default="", max_length=80)
    # Owner 23 Dec 2026: the student picks a man's or a woman's voice; the local
    # fallback keeps that choice when such a local voice is installed.
    voice_gender: Literal["", "female", "male"] = ""


# Offline voices the owner chose by ear (24 Dec 2026), best first. Only installed
# voices are used; a missing one is skipped.
# French man: Pierre first for the fallback (about 0.3 s against 2 s for Marc on the PC).
LOCAL_VOICES_BY_GENDER = {
    "fr": {"female": ["Piper Siwis"], "male": ["Piper Pierre", "Supertonic Marc"]},
    "en": {"female": ["Supertonic Claire", ""], "male": ["Supertonic Marc"]},   # "" = Piper lessac
}


def _is_remote_voice_id(voice: str) -> bool:
    """Edge / online voice ids (e.g. fr-FR-RemyMultilingualNeural) are not local voices."""
    return (voice or "").strip().endswith("Neural")


def _installed_local_voices() -> set:
    names = {row["name"] for row in media.piper_voices()}
    try:
        names |= {row["name"] for row in supertonic_voice.available_voices()}
        names |= {row["name"] for row in supertonic3_voice.available_voices()}
    except Exception:  # noqa: BLE001
        pass
    return names


def gendered_local_voice(language: str, gender: str):
    """First installed local voice of this gender, "" for the default, or None if none is installed."""
    code = str(language or "").strip().lower()[:2]
    wanted = LOCAL_VOICES_BY_GENDER.get(code, {}).get(gender or "")
    if not wanted:
        return None
    installed = _installed_local_voices()
    for name in wanted:
        if name == "" or name in installed:
            return name
    return None


class VoiceConsent(BaseModel):
    consent: StrictBool
    providers: list[str] | None = None


class Podcast(learning.StudyRequest):
    format: Literal["podcast", "lesson"] = "podcast"
    duration: Literal["short", "medium", "long"] = "short"
    chapters: list[learning.ChapterRange] = Field(default_factory=list, max_length=30)
    chapter_titles: list[str] = Field(default_factory=list, max_length=30)


class Link(BaseModel):
    url: str = Field(max_length=2048)
    authorized: Literal[True]
    language: Literal["fr", "en"] = "fr"


class UdemyImport(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    chapter_title: str = Field(default="", max_length=160)
    transcript: str = Field(min_length=20, max_length=1_200_000)
    course_url: str = Field(default="", max_length=1000)
    append_document_id: str = Field(default="", max_length=80)


class ServiceNowConfig(BaseModel):
    instance: str = Field(min_length=3, max_length=200)
    auth_mode: Literal["basic", "bearer", "apikey"] = "basic"
    username: str = Field(default="", max_length=120)
    secret: SecretStr


class ServiceNowImport(BaseModel):
    sys_ids: list[str] = Field(min_length=1, max_length=25)
    title: str = Field(default="", max_length=180)


class NovaSavoConfig(BaseModel):
    email: str = Field(min_length=4, max_length=160)
    password: SecretStr


class NovaSavoImport(BaseModel):
    url: str = Field(min_length=8, max_length=600)


class ArticleParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "head", "noscript"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "head", "noscript"}:
            self.hidden = max(0, self.hidden - 1)
        if tag in {"p", "li", "section", "article", "h1", "h2", "h3", "br"} and not self.hidden:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.parts.append(data.strip() + " ")


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address):
        super().__init__(host, timeout=12, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        connection = socket.create_connection((self.address, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(connection, server_hostname=self.host)
        except BaseException:
            connection.close()
            raise


def fetch_web_page(url, allowed, _hops=0, extra_headers=None):
    target = urlsplit(url)
    try:
        valid = (target.scheme == "https" and target.hostname in allowed and
                 not target.username and not target.password and target.port in (None, 443))
    except ValueError:
        valid = False
    if not valid:
        raise HTTPException(422, "Domaine HTTPS non autorisé pour l’import")
    try:
        addresses = {row[4][0] for row in socket.getaddrinfo(target.hostname, 443, type=socket.SOCK_STREAM)}
        if not addresses or any(not ipaddress.ip_address(ip).is_global or ipaddress.ip_address(ip).is_multicast
                                for ip in addresses):
            raise HTTPException(422, "Adresse non publique")
        client = PinnedHTTPS(target.hostname, sorted(addresses)[0])
        try:
            path = target.path or "/"
            if target.query:
                path += "?" + target.query
            req_headers = {
                "Accept": "text/html, text/plain",
                "Accept-Encoding": "identity",
                "User-Agent": "ProfesseurIA-local/1.0",
            }
            if extra_headers:
                req_headers.update(extra_headers)
            client.request("GET", path, headers=req_headers)
            response = client.getresponse()
            if response.status in {301, 302, 303, 307, 308} and _hops < 3:
                location = response.headers.get("Location")
                response.read(0)
                if location:
                    return fetch_web_page(urljoin(url, location), allowed, _hops + 1, extra_headers=extra_headers)
            mime = response.headers.get_content_type()
            if response.status != 200 or mime not in {"text/html", "text/plain"}:
                raise HTTPException(422, "Le lien doit fournir directement une page publique en texte ou HTML")
            data = response.read(2_000_001)
            if len(data) > 2_000_000:
                raise HTTPException(413, "Page web trop volumineuse")
            text = data.decode(response.headers.get_content_charset("utf-8"), errors="replace")
        finally:
            client.close()
    except HTTPException:
        raise
    except (OSError, ValueError, LookupError, http.client.HTTPException) as exc:
        raise HTTPException(502, "Le site est inaccessible") from exc
    return target, mime, text


def fetch_article(url):
    allowed = {host.strip().lower() for host in os.getenv("PROFESSEUR_LINK_HOSTS", "").split(",")}
    target, mime, text = fetch_web_page(url, allowed)
    if mime == "text/html":
        parser = ArticleParser()
        parser.feed(text)
        text = "".join(parser.parts)
    return target.hostname + target.path[:160], text.strip()


def fetch_json_page(url, allowed, max_bytes=25_000_000):
    target = urlsplit(url)
    try:
        valid = (target.scheme == "https" and target.hostname in allowed and
                 not target.username and not target.password and target.port in (None, 443))
    except ValueError:
        valid = False
    if not valid:
        raise HTTPException(422, "Domaine HTTPS non autorisé pour le catalogue")
    try:
        addresses = {row[4][0] for row in socket.getaddrinfo(target.hostname, 443, type=socket.SOCK_STREAM)}
        if not addresses or any(not ipaddress.ip_address(ip).is_global or ipaddress.ip_address(ip).is_multicast
                                for ip in addresses):
            raise HTTPException(422, "Adresse non publique")
        client = PinnedHTTPS(target.hostname, sorted(addresses)[0])
        client.timeout = 25
        try:
            path = target.path or "/"
            if target.query:
                path += "?" + target.query
            client.request("GET", path, headers={
                "Accept": "application/json",
                "Accept-Encoding": "gzip, identity",
                "User-Agent": "ProfesseurIA-local/1.0 (Microsoft Learn catalog)",
            })
            response = client.getresponse()
            if response.status != 200:
                raise HTTPException(502, "Le catalogue Microsoft Learn est momentanément inaccessible.")
            data = response.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise HTTPException(413, "Catalogue trop volumineux")
            encoding = (response.headers.get("Content-Encoding") or "").lower()
            if "gzip" in encoding:
                data = gzip.decompress(data)
            return json.loads(data.decode(response.headers.get_content_charset("utf-8"), errors="replace"))
        finally:
            client.close()
    except HTTPException:
        raise
    except (OSError, ValueError, LookupError, http.client.HTTPException) as exc:
        raise HTTPException(502, "Le catalogue Microsoft Learn est inaccessible.") from exc


def _imported_learn_routes():
    imported = {}
    for row in storage.list_documents():
        doc_id = row["id"]
        for item in store.items(doc_id, "source"):
            source = item["payload"]
            if source.get("provider") == "microsoft-learn" and source.get("url"):
                key = learn_import.route(source["url"])
                if key:
                    imported.setdefault(key, doc_id)
                break
    return imported


@router.get("/learn/catalog")
def learn_catalog(
    language: Literal["fr", "en"] = "fr",
    q: str = Query(default="", max_length=200),
    kind: Literal["all", "course", "path", "module"] = "all",
    product: str = Query(default="", max_length=120),
    role: str = Query(default="", max_length=120),
    level: str = Query(default="", max_length=40),
    path_uid: str = Query(default="", max_length=240),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=24, ge=6, le=60),
    refresh: bool = False,
):
    catalog, from_cache, stale = learn_import.load_catalog(
        language,
        storage.DB_PATH.parent,
        lambda url: fetch_json_page(url, {learn_import.HOST}),
        refresh=refresh,
    )
    result = learn_import.query_catalog(
        catalog,
        q=q,
        kind=kind,
        product=product,
        role=role,
        level=level,
        path_uid=path_uid,
        page=page,
        page_size=page_size,
        imported_routes=_imported_learn_routes(),
    )
    return {**result, "from_cache": from_cache, "stale": stale}


def _imported_open_keys():
    imported = {}
    for row in storage.list_documents():
        doc_id = row["id"]
        for item in store.items(doc_id, "source"):
            source = item["payload"]
            if source.get("provider") == "open-course" and source.get("url"):
                imported.setdefault(open_courses._canonical_key(source["url"]), doc_id)
                break
    return imported


@router.get("/learn/open-courses")
def learn_open_courses(
    provider: Literal["all", "google", "aws", "comptia", "open"] = "all",
    q: str = Query(default="", max_length=200),
    kind: Literal["all", "path", "module"] = "all",
    level: str = Query(default="", max_length=40),
    page: int = Query(default=1, ge=1, le=50),
    page_size: int = Query(default=24, ge=6, le=60),
):
    return open_courses.query_open_courses(
        provider=provider,
        q=q,
        kind=kind,
        level=level,
        page=page,
        page_size=page_size,
        imported_keys=_imported_open_keys(),
    )


@router.get("/learn/sites")
def learn_sites(
    site: Literal["alison", "cursa"],
    q: str = Query(default="", max_length=200),
    language: Literal["fr", "en"] = "fr",
):
    result = course_sites.query_site_courses(site, q, limit=300)
    return {**course_sites.site_info(site, language), **result, "search_url": course_sites.search_link(site, q)}


def _search_all_microsoft(q, language):
    catalog, _, stale = learn_import.load_catalog(
        language,
        storage.DB_PATH.parent,
        lambda url: fetch_json_page(url, {learn_import.HOST}),
    )
    result = learn_import.query_catalog(catalog, q=q, page=1, page_size=30, imported_routes=_imported_learn_routes())
    items = [{**item, "provider": "microsoft", "provider_name": "Microsoft Learn"} for item in result["items"]]
    return {"total": result["total"], "items": items, "stale": stale}


def _search_all_open(q, provider):
    result = open_courses.query_open_courses(provider=provider, q=q, page=1, page_size=30, imported_keys=_imported_open_keys())
    return {"total": result["total"], "items": result["items"]}


def _search_all_novasavo(q):
    result = novasavo.search_catalog(query=q)
    items = [{**item, "provider": "novasavo", "provider_name": "NovaSavo"} for item in (result.get("items") or [])[:30]]
    return {"total": len(result.get("items") or []), "items": items, "source": result.get("source", "")}


def _search_all_sites(q, site, language):
    result = course_sites.query_site_courses(site, q, limit=30)
    info = course_sites.site_info(site, language)
    items = [{**item, "provider": site, "provider_name": info["name"]} for item in result["items"]]
    return {"total": result["total"], "items": items, "home": info["home"], "note": info["note"],
            "search_url": course_sites.search_link(site, q)}


def _search_all_library(q):
    items = [
        {"provider": "library", "provider_name": "Professeur IA", "title": row["name"], "imported_id": row["id"], "pages": row.get("pages")}
        for row in storage.list_documents() if course_sites.matches(row.get("name") or "", q)
    ]
    return {"total": len(items), "items": items[:30]}


_SEARCH_ALL_POOL = None


@router.get("/learn/search-all")
def learn_search_all(
    q: str = Query(min_length=1, max_length=200),
    language: Literal["fr", "en"] = "fr",
):
    """One search over every course source: the user's own courses, Microsoft Learn, Google, AWS,
    CompTIA, open documentation, NovaSavo, Alison and Cursa. A source that fails or is too slow is
    reported in `errors` and the others are still returned."""
    global _SEARCH_ALL_POOL
    from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout

    q = q.strip()
    if not q:
        raise HTTPException(422, "Recherche vide.")
    if _SEARCH_ALL_POOL is None:
        _SEARCH_ALL_POOL = ThreadPoolExecutor(max_workers=6, thread_name_prefix="search-all")
    jobs = {
        "library": lambda: _search_all_library(q),
        "microsoft": lambda: _search_all_microsoft(q, language),
        "google": lambda: _search_all_open(q, "google"),
        "aws": lambda: _search_all_open(q, "aws"),
        "comptia": lambda: _search_all_open(q, "comptia"),
        "open": lambda: _search_all_open(q, "open"),
        "novasavo": lambda: _search_all_novasavo(q),
        "alison": lambda: _search_all_sites(q, "alison", language),
        "cursa": lambda: _search_all_sites(q, "cursa", language),
    }
    futures = {key: _SEARCH_ALL_POOL.submit(job) for key, job in jobs.items()}
    deadline = time.monotonic() + 15
    groups, errors = [], {}
    for key, future in futures.items():
        try:
            groups.append({"platform": key, **future.result(timeout=max(0.1, deadline - time.monotonic()))})
        except FutureTimeout:
            errors[key] = "timeout"
            groups.append({"platform": key, "total": 0, "items": []})
        except Exception as exc:  # one source down must not hide the others
            errors[key] = str(getattr(exc, "detail", "") or exc)[:160]
            groups.append({"platform": key, "total": 0, "items": []})
    return {"query": q, "total": sum(g["total"] for g in groups), "groups": groups, "errors": errors}


@router.get("/learn/videos")
def learn_videos(
    q: str = Query(min_length=2, max_length=160),
    provider: str = Query(default="", max_length=40),
    language: Literal["fr", "en"] = "fr",
):
    yt_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36",
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8" if language == "fr" else "en-US,en;q=0.9",
    }
    videos = open_courses.find_course_videos(
        q,
        language=language,
        provider=provider,
        fetch_html=lambda url: fetch_web_page(url, {open_courses.YOUTUBE_HOST}, extra_headers=yt_headers)[2],
        limit=4,
    )
    return {"query": q, "videos": videos}


def _split_udemy_chapters(raw_text, default_title):
    cleaned = media.clean_subtitle_text(raw_text, ".vtt" if "-->" in raw_text else ".txt")
    heading_re = re.compile(r"^\s*(?:#{1,3}\s+|(?:Chapitre|Section|Le[çc]on|Module|Lecture)\s+\d+[\s:.-]+)(.+)$", re.IGNORECASE)
    chapters = []
    current_title = ""
    current_lines = []
    for line in cleaned.splitlines():
        m = heading_re.match(line)
        if m:
            body = "\n".join(current_lines).strip()
            if body:
                chapters.append((current_title or default_title, body))
            current_title = line.lstrip("#").strip()[:160]
            current_lines = []
        else:
            current_lines.append(line)
    tail = "\n".join(current_lines).strip()
    if tail:
        chapters.append((current_title or default_title, tail))
    if not chapters:
        raise HTTPException(422, "Aucun texte exploitable trouvé dans cette transcription Udemy.")
    if len(chapters) == 1 and len(chapters[0][1]) > 5500:
        title, body = chapters[0]
        parts = media.sections(body, 4200)
        return [(f"{title} — Partie {idx}" if len(parts) > 1 else title, part) for idx, part in enumerate(parts, 1)]
    return chapters


@router.post("/udemy/import")
def import_udemy_course(q: UdemyImport):
    safe_url = "https://www.udemy.com/home/my-courses/"
    if q.course_url.strip():
        parsed = urlsplit(q.course_url.strip())
        if parsed.scheme == "https" and parsed.hostname and (parsed.hostname == "udemy.com" or parsed.hostname.endswith(".udemy.com")):
            safe_url = q.course_url.strip()

    default_chapter = q.chapter_title.strip() or q.title.strip()
    chapters = _split_udemy_chapters(q.transcript, default_chapter)

    if q.append_document_id.strip():
        doc_id = q.append_document_id.strip()
        existing = core.document_or_404(doc_id)
        existing_chunks = list(existing["chunks"])
        base_page = existing["pages"]
        added_pages = [f"{title}\n\n{body}" for title, body in chapters]
        new_chunks = []
        for offset, page_text in enumerate(added_pages, 1):
            for chunk in core.split_pages([page_text], preserve_layout=True):
                new_chunks.append({"page": base_page + offset, "text": chunk["text"]})
        all_chunks = existing_chunks + new_chunks
        total_pages = base_page + len(added_pages)
        total_chars = sum(len(c["text"]) for c in all_chunks)
        if total_chars > media.MAX_TEXT:
            raise HTTPException(413, "Cours Udemy trop volumineux")

        source_items = store.items(doc_id, "source")
        units = list(source_items[0]["payload"].get("units", [])) if source_items else []
        if not units:
            units = [{"title": f"Section {i}", "url": safe_url, "language": "fr-fr", "text_available": True}
                     for i in range(1, base_page + 1)]
        for title, _ in chapters:
            units.append({"title": title, "url": safe_url, "language": "fr-fr", "text_available": True})
        source_payload = {"url": safe_url, "provider": "udemy", "provider_name": "Udemy", "units": units}
        with storage.connect() as db:
            db.execute(
                "UPDATE documents SET pages=?, chunks=? WHERE id=?",
                (total_pages, json.dumps(all_chunks, ensure_ascii=False), doc_id),
            )
            db.execute("DELETE FROM study_items WHERE document_id=? AND kind='source'", (doc_id,))
            store.save_item(db, doc_id, "source", source_payload)
        return {
            "id": doc_id,
            "name": existing["name"],
            "pages": total_pages,
            "added_chapters": len(chapters),
            "characters": total_chars,
            "chunks": len(all_chunks),
            "warnings": [],
        }

    pages = [f"{title}\n\n{body}" for title, body in chapters]
    units = [{"title": title, "url": safe_url, "language": "fr-fr", "text_available": True} for title, _ in chapters]
    course_name = q.title.strip()
    if not course_name.lower().startswith("udemy"):
        course_name = f"Udemy — {course_name}"
    source = {"url": safe_url, "provider": "udemy", "provider_name": "Udemy", "units": units}
    return core.save_extracted(course_name, pages, [], ("source", source), preserve_layout=True)


@router.get("/servicenow/status")
def servicenow_status():
    cfg = credentials.servicenow_config()
    return {
        "configured": bool(cfg),
        "instance": cfg.get("instance", "") if cfg else "",
        "auth_mode": cfg.get("auth_mode", "basic") if cfg else "basic",
        "username": cfg.get("username", "") if cfg else "",
        "tracks": servicenow.SERVICENOW_TRACKS,
    }


@router.post("/servicenow/config")
def configure_servicenow(q: ServiceNowConfig):
    host = servicenow.normalize_instance(q.instance)
    secret = q.secret.get_secret_value().strip()
    username = q.username.strip()
    if not secret or len(secret) > 2048:
        raise HTTPException(422, "Indiquez un mot de passe ou un token OAuth ServiceNow valide.")
    if q.auth_mode == "basic" and not username:
        raise HTTPException(422, "Indiquez votre nom d’utilisateur ServiceNow pour l’authentification Basic.")
    cfg = {"instance": host, "auth_mode": q.auth_mode, "username": username, "secret": secret}
    servicenow.test_connection(cfg)
    try:
        credentials.save_servicenow_config(host, q.auth_mode, username, secret)
    except OSError:
        raise HTTPException(503, "Impossible d’enregistrer les identifiants ServiceNow chiffrés sous Windows.") from None
    return {"configured": True, "instance": host, "auth_mode": q.auth_mode, "username": username}


@router.delete("/servicenow/config", status_code=204)
def disconnect_servicenow():
    credentials.clear_servicenow_config()
    return Response(status_code=204)


@router.get("/servicenow/kb")
def servicenow_kb(q: str = Query(default="", max_length=120), limit: int = Query(default=20, ge=1, le=40)):
    cfg = credentials.servicenow_config()
    if not cfg:
        raise HTTPException(422, "Connectez d’abord votre instance ServiceNow dans l’onglet ServiceNow.")
    return servicenow.search_knowledge(cfg, q=q, limit=limit)


@router.post("/servicenow/import")
def servicenow_import(q: ServiceNowImport):
    cfg = credentials.servicenow_config()
    if not cfg:
        raise HTTPException(422, "Connectez d’abord votre instance ServiceNow dans l’onglet ServiceNow.")
    return servicenow.import_knowledge_articles(cfg, q.sys_ids, core.save_extracted, title=q.title)


def _save_novasavo_course(url):
    parsed = novasavo.fetch_course(url)
    sections = parsed["sections"]
    pages = [f"{sec['title']}\n\n{sec['text']}" for sec in sections]
    units = [
        {"title": sec["title"], "url": parsed["url"], "language": "fr-fr", "text_available": True}
        for sec in sections
    ]
    course_name = parsed["title"]
    if not course_name.lower().startswith("novasavo"):
        course_name = f"NovaSavo — {course_name}"
    source = {
        "url": parsed["url"],
        "exam_url": parsed["exam_url"],
        "provider": "novasavo",
        "provider_name": "NovaSavo",
        "units": units,
    }
    saved = core.save_extracted(course_name, pages, [], ("source", source), preserve_layout=True)
    saved["exam_url"] = parsed["exam_url"]
    saved["authenticated"] = parsed["authenticated"]
    return saved


@router.get("/novasavo/status")
def novasavo_status():
    cfg = credentials.novasavo_config()
    return {
        "configured": bool(cfg),
        "email": cfg.get("email", "") if cfg else "",
        "portals": novasavo.PORTAL_LINKS,
    }


@router.get("/novasavo/catalog")
def novasavo_catalog(q: str = Query(default="", max_length=120), category: str = Query(default="", max_length=60)):
    return novasavo.search_catalog(query=q, category=category)


@router.post("/novasavo/config")
def configure_novasavo(q: NovaSavoConfig):
    email = q.email.strip()
    password = q.password.get_secret_value()
    if not email or "@" not in email or not password:
        raise HTTPException(422, "Indiquez une adresse e-mail et un mot de passe NovaSavo valides.")
    novasavo.login_session(email, password)
    try:
        credentials.save_novasavo_config(email, password)
    except OSError:
        raise HTTPException(503, "Impossible d’enregistrer les identifiants NovaSavo chiffrés sous Windows.") from None
    return {"configured": True, "email": email, "portals": novasavo.PORTAL_LINKS}


@router.delete("/novasavo/config", status_code=204)
def disconnect_novasavo():
    credentials.clear_novasavo_config()
    return Response(status_code=204)


@router.get("/novasavo/certificates")
def novasavo_certificates():
    return novasavo.fetch_certificates()


@router.post("/novasavo/import")
def novasavo_import(q: NovaSavoImport):
    return _save_novasavo_course(q.url)


@router.post("/links")
def import_link(q: Link):
    if novasavo.is_novasavo_url(q.url):
        return _save_novasavo_course(q.url)
    if learn_import.route(q.url):
        return learn_import.import_course(
            q.url,
            q.language,
            lambda url: fetch_web_page(url, {learn_import.HOST})[2],
            core.save_extracted,
            fetch_json=lambda url: fetch_json_page(url, {learn_import.HOST}),
        )
    if comptia.find_comptia_course(q.url):
        return comptia.import_comptia_course(q.url, q.language, core.save_extracted)
    if open_courses.is_open_course_url(q.url):
        return open_courses.import_open_course(q.url, q.language,
                                               lambda url: fetch_web_page(url, open_courses.OPEN_COURSE_HOSTS)[2],
                                               core.save_extracted)
    name, content = fetch_article(q.url)
    return core.save_extracted(name, media.sections(content), [], ("source", {"url": q.url}))

@router.get("/settings")
def settings():
    try:
        models = model.tags()
    except HTTPException:
        models = []
    try:
        voices = media.synthesize("list")
    except HTTPException:
        voices = []
    online = {
        provider: bool(
            credentials.gemini_key() if provider == "gemini"
            else credentials.groq_key() if provider == "groq"
            else credentials.has_named_provider_key(provider) if provider in {"deepseek","qwen"}
            else os.getenv(config[1], "").strip()
        )
        for provider, config in model.CHAT_PROVIDERS.items()
    }
    return {"models": models, "default_model": model._default_local_model() if models else "llama3.2:3b",
            "progressive_lessons": os.getenv("PROFESSEUR_DOCUMENTARY_INTEGRATION") == "1",
            "lesson_images": os.getenv("PROFESSEUR_LESSON_IMAGES") == "1",
            "voices": voices, "online": online, "google_search": web_study.google_enabled(), "gemini_read_aloud": online["gemini"],
            "edge_tts": remote_tts.edge_available(),
            "edge_voices": [{"id": vid, "label": lbl} for vid, lbl in remote_tts.EDGE_VOICES],
            "kokoro_tts": kokoro_tts.kokoro_available(),
            "kokoro_voices": [{"id": vid, "label": lbl} for vid, lbl in kokoro_tts.KOKORO_VOICES],
            "openai_tts": bool(credentials.openai_key()),
            "elevenlabs_tts": bool(credentials.elevenlabs_key()),
            "openai_voices": [{"id": vid, "label": lbl} for vid, lbl in remote_tts.OPENAI_VOICES],
            "elevenlabs_voices": [{"id": vid, "label": lbl} for vid, lbl in remote_tts.ELEVENLABS_VOICES],
            "remote": bool(os.getenv("PROFESSEUR_REMOTE_OLLAMA")),
            "semantic_model": os.getenv("OLLAMA_EMBED_MODEL", ""),
            "links": bool(os.getenv("PROFESSEUR_LINK_HOSTS")),
            "external_voice_consent": voice_consent.load_consent()}


@router.get("/settings/voice-consent")
def get_voice_consent():
    return voice_consent.load_consent()


@router.post("/settings/voice-consent")
def update_voice_consent(q: VoiceConsent):
    return voice_consent.save_consent(q.consent, q.providers)


class GeminiCredential(BaseModel):
    key: SecretStr


@router.post("/settings/gemini-key")
def configure_gemini(q: GeminiCredential):
    key = q.key.get_secret_value().strip().strip("\ufeff\u200b").strip()
    if not 12 <= len(key) <= 2048 or not re.fullmatch(r"[!-~]+", key):
        raise HTTPException(422, "Collez uniquement la clé Gemini, sur une seule ligne, sans espace.")
    try:
        model.call("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
                   timeout=10, google_key=key)
    except HTTPException as error:
        if error.status_code == 503:
            raise HTTPException(422, "Google n’a pas pu valider cette clé. Vérifiez qu’elle est active dans Google AI Studio.") from None
        raise
    try:
        credentials.save_gemini_key(key)
    except OSError:
        raise HTTPException(503, "Impossible d’enregistrer la clé chiffrée pour ce compte Windows.") from None
    return {"configured": True}


@router.post("/settings/groq-key")
def configure_groq(q: GeminiCredential):
    key = q.key.get_secret_value().strip().strip("\ufeff\u200b").strip()
    if not 12 <= len(key) <= 2048 or not re.fullmatch(r"[!-~]+", key):
        raise HTTPException(422, "Collez uniquement la clé Groq, sur une seule ligne, sans espace.")
    try:
        model.call("https://api.groq.com/openai/v1/models", token=key, timeout=10)
    except HTTPException as error:
        if error.status_code == 503:
            raise HTTPException(422, "Groq n’a pas pu valider cette clé. Vérifiez qu’elle est active sur console.groq.com.") from None
        raise
    try:
        credentials.save_groq_key(key)
    except OSError:
        raise HTTPException(503, "Impossible d’enregistrer la clé chiffrée pour ce compte Windows.") from None
    return {"configured": True}


@router.post("/settings/openai-key")
def configure_openai(q: GeminiCredential):
    key = q.key.get_secret_value().strip().strip("\ufeff\u200b").strip()
    if not 12 <= len(key) <= 2048 or not re.fullmatch(r"[!-~]+", key):
        raise HTTPException(422, "Collez uniquement la clé OpenAI, sur une seule ligne, sans espace.")
    remote_tts.validate_openai_key(key)
    try:
        credentials.save_openai_key(key)
    except OSError:
        raise HTTPException(503, "Impossible d’enregistrer la clé OpenAI chiffrée.") from None
    diagnostics.log_event("SETTINGS", "OpenAI TTS key saved (DPAPI)")
    return {"configured": True}


@router.post("/settings/elevenlabs-key")
def configure_elevenlabs(q: GeminiCredential):
    key = q.key.get_secret_value().strip().strip("\ufeff\u200b").strip()
    if not 12 <= len(key) <= 2048 or not re.fullmatch(r"[!-~]+", key):
        raise HTTPException(422, "Collez uniquement la clé ElevenLabs, sur une seule ligne, sans espace.")
    remote_tts.validate_elevenlabs_key(key)
    try:
        credentials.save_elevenlabs_key(key)
    except OSError:
        raise HTTPException(503, "Impossible d’enregistrer la clé ElevenLabs chiffrée.") from None
    diagnostics.log_event("SETTINGS", "ElevenLabs TTS key saved (DPAPI)")
    return {"configured": True}


@router.post("/settings/gemini/repair")
def repair_gemini(language: str = Query(default="fr", pattern="^(fr|en)$")):
    """Reset Gemini chat/TTS cooldowns, select the healthiest Gemini model, and report voice readiness."""
    key = credentials.gemini_key()
    if not key:
        raise HTTPException(422, "Aucune clé API Gemini enregistrée. Saisissez votre clé puis cliquez sur Appliquer.")
    chat_res = model.probe_and_repair_gemini_chat(key)
    tts_res = gemini_live.probe_and_repair_tts(key, language)
    edge_ok = remote_tts.edge_available()
    recommended_voice_engine = "gemini" if tts_res["ok"] else ("edge" if edge_ok else "local")
    if chat_res["ok"] and tts_res["ok"]:
        summary = (
            f"Gemini réparé : Chat ({chat_res['model']}) et Voix ({tts_res['voice']}) sont opérationnels."
            if language == "fr" else
            f"Gemini repaired: Chat ({chat_res['model']}) and Voice ({tts_res['voice']}) are working."
        )
    elif chat_res["ok"]:
        summary = (
            f"Chat Gemini réparé ({chat_res['model']}). La voix Gemini est temporairement saturée chez Google (503/429) : bascule automatique sur Edge Neural (gratuit, synchro exacte)."
            if language == "fr" else
            f"Gemini Chat repaired ({chat_res['model']}). Gemini Voice is currently overloaded at Google (503/429): switched to free Edge Neural (exact sync)."
        )
    else:
        summary = (
            f"Serveurs Google Gemini temporairement saturés ({chat_res['reason']}). Caches réinitialisés — utilisez Groq/Ollama et la voix Edge Neural en attendant."
            if language == "fr" else
            f"Google Gemini servers temporarily unavailable ({chat_res['reason']}). Caches reset — use Groq/Ollama and Edge Neural voice meanwhile."
        )
    diagnostics.log_event(
        "GEMINI_REPAIR", "Repair completed",
        chat_ok=chat_res["ok"], chat_model=chat_res["model"],
        tts_ok=tts_res["ok"], tts_voice=tts_res["voice"],
        recommended_voice_engine=recommended_voice_engine,
    )
    return {
        "repaired": bool(chat_res["ok"] or tts_res["ok"]),
        "chat": chat_res,
        "tts": tts_res,
        "recommended_voice_engine": recommended_voice_engine,
        "summary": summary,
    }


@router.get("/updates/check")
def check_updates():
    return updater.check_for_updates()


@router.post("/updates/apply")
def apply_updates():
    return updater.apply_update()


EDGE_HEDGE_GRACE_S = float(os.getenv("PROFESSEUR_EDGE_HEDGE_GRACE", "0.30"))
# Owner decision 2026-12-21 (video 6): Edge Vivienne is the main voice, Piper the fallback.
# Lesson sentences (200-300 characters) take Edge 1-3 s, so with a 0.30 s grace Piper won
# every race and the lesson was locked to Piper; Vivienne only came back for a new clip
# session at the end. The first clip of a lesson now waits up to 1.5 s for Edge; the
# following clips, fetched while the previous one plays, wait up to 6 s.
EDGE_FIRST_CLIP_WAIT_S = float(os.getenv("PROFESSEUR_EDGE_FIRST_CLIP_WAIT", "1.5"))
# Owner video 13: 6 s left no room to retry a stalled Edge connection; the clip is
# fetched while the previous one plays (10 s and more), so 9 s keeps Vivienne.
EDGE_NEXT_CLIP_WAIT_S = float(os.getenv("PROFESSEUR_EDGE_NEXT_CLIP_WAIT", "9.0"))
# Owner video 7: an answer's first sentence (no lesson session) still had 1.5 s. Once Edge
# has answered recently (warm connection), a first clip may wait a little longer.
EDGE_WARM_FIRST_CLIP_WAIT_S = float(os.getenv("PROFESSEUR_EDGE_WARM_FIRST_CLIP_WAIT", "3.0"))
EDGE_WARM_WINDOW_S = 600.0
EDGE_HEDGE_MAX_WORKERS = max(1, int(os.getenv("PROFESSEUR_EDGE_HEDGE_MAX_WORKERS", "2")))
_EDGE_HEDGE_SLOTS = threading.BoundedSemaphore(EDGE_HEDGE_MAX_WORKERS)
EDGE_HEDGE_WORKER_NAME = "edge-hedge-worker"


_VOICE_SESSION_TTL_S = 1800.0
_VOICE_SESSION_MAX = 256
_voice_sessions: dict = {}
_voice_sessions_lock = threading.Lock()


def voice_session_engine(session: str, language: str) -> str:
    """Engine locked for this lesson voice session ("edge", "local" or "")."""
    if not session:
        return ""
    now = time.monotonic()
    with _voice_sessions_lock:
        item = _voice_sessions.get((session, language))
        if item and now - item[1] <= _VOICE_SESSION_TTL_S:
            _voice_sessions[(session, language)] = (item[0], now)
            return item[0]
        _voice_sessions.pop((session, language), None)
    return ""


def lock_voice_session(session: str, language: str, engine: str) -> None:
    if not session or engine not in {"edge", "local"}:
        return
    with _voice_sessions_lock:
        if (session, language) not in _voice_sessions and len(_voice_sessions) >= _VOICE_SESSION_MAX:
            oldest = min(_voice_sessions, key=lambda key: _voice_sessions[key][1])
            _voice_sessions.pop(oldest, None)
        _voice_sessions.setdefault((session, language), (engine, time.monotonic()))


def hedged_edge_workers() -> int:
    """Live Edge hedge workers (Round 8 AUD-R8-01 lifecycle telemetry)."""
    return sum(1 for row in threading.enumerate() if row.name == EDGE_HEDGE_WORKER_NAME)


def _local_fallback_voice(language: str, requested: str = "", gender: str = "") -> str:
    """Authorized local fallback voice (Round 8 AUD-R8-02 / AUD-R8-04).

    Piper speaks both languages when installed (French Siwis measured at ~160 ms
    warm against ~650 ms for the Windows SAPI subprocess, which the learner pays
    on every first sentence). Windows SAPI stays the emergency engine when Piper
    fails, and remains the identity reported for that path. An explicitly requested
    voice is always honoured (its failure stays a 503, never a silent switch).
    """
    chosen = (requested or "").strip()
    if chosen and not _is_remote_voice_id(chosen):
        return chosen
    if gender:
        picked = gendered_local_voice(language, gender)
        if picked is not None:
            return picked
    code = str(language or "").strip().lower()[:2]
    if code == "fr" and "Piper Siwis" in {row["name"] for row in media.piper_voices()}:
        return "Piper Siwis"
    return ""


def _local_fallback_audio(q: Speech) -> tuple:
    """Local audio plus the identity of the engine that really spoke."""
    # The gender argument is only passed when chosen, so older callers and test doubles
    # with the (language, requested) signature keep working.
    voice = (_local_fallback_voice(q.language, q.voice, q.voice_gender) if q.voice_gender
             else _local_fallback_voice(q.language, q.voice))
    explicit = bool((q.voice or "").strip()) and not _is_remote_voice_id(q.voice)
    try:
        audio = media.synthesize("speak", q.language, q.text, voice, q.rate)
    except HTTPException:
        if not voice or explicit:
            raise
        audio = media.synthesize("speak", q.language, q.text, "", q.rate)
        voice = ""
    return audio, media.local_engine_identity(q.language, voice)


def _hedged_edge_speech(q: Speech) -> dict:
    """Race the authorized Edge voice against the local voice, cancelling the loser.

    Both syntheses start together. The local voice is returned as soon as it is
    ready; Edge wins (and stays the preferred voice) when it finishes inside the
    short grace window after the local audio. When the local audio has already
    been returned, the superseded Edge attempt is cancelled through its synthesis
    scope so its socket, thread and audio buffer are released immediately
    (Round 8 AUD-R8-01). The number of concurrent hedge workers is bounded and a
    cancelled attempt is never counted as an online-provider failure.
    """
    box = {}
    cancel = threading.Event()
    locked = voice_session_engine(q.voice_session, q.language)
    # A clip after the first one of a lesson (any recorded engine) is fetched during the
    # previous clip's playback, so it can afford to wait for Edge.
    later_clip = bool(q.voice_session) and locked in {"edge", "local"}
    if later_clip:
        edge_wait = EDGE_NEXT_CLIP_WAIT_S
    elif voice_fallback.recent_success(q.language, EDGE_WARM_WINDOW_S):
        edge_wait = max(EDGE_FIRST_CLIP_WAIT_S, EDGE_WARM_FIRST_CLIP_WAIT_S)
    else:
        edge_wait = EDGE_FIRST_CLIP_WAIT_S
    slots = _EDGE_HEDGE_SLOTS
    if not slots.acquire(blocking=False):
        return {"engine": "local", "audio": None, "voice": "", "timings": None, "reason": "edge_busy"}

    def edge_worker():
        try:
            with remote_tts.synthesis_scope(cancel):
                remote_tts.set_synthesis_budget(edge_wait)
                audio, voice, timings = remote_tts.edge_read_aloud(q.text, q.voice, q.rate, q.language)
            # CL-R8-12: publish the result in ONE store. Three separate stores let the
            # request thread see "audio" before "voice"/"timings" and raise KeyError.
            box["result"] = (audio, voice, timings)
            voice_fallback.record_success(voice, q.language)
        except remote_tts.EdgeCancelled:
            box["cancelled"] = True
            voice_fallback.record_cancel(q.language)
        except HTTPException as exc:
            box["error"] = exc
            if exc.status_code == 504:
                # Owner video 7: a sentence merely slower than its window is not an Edge
                # outage; it no longer puts Vivienne in an 8 s pause for the next sentences.
                voice_fallback.record_cancel(q.language)
            else:
                voice_fallback.record_failure(f"edge:{exc.status_code}:{exc.detail}", q.language)
            diagnostics.log_event("SPEECH", "Edge Neural TTS failed", level="WARNING",
                                  status=exc.status_code, detail=exc.detail)
        except Exception as exc:  # noqa: BLE001
            box["error"] = HTTPException(502, "Impossible de joindre Microsoft Edge Neural TTS.")
            voice_fallback.record_failure(f"edge:502:{type(exc).__name__}", q.language)
        finally:
            slots.release()

    worker = threading.Thread(target=edge_worker, name=EDGE_HEDGE_WORKER_NAME, daemon=True)
    worker.start()
    local_audio, local_error = None, None
    identity = media.local_engine_identity(q.language, "")
    try:
        local_audio, identity = _local_fallback_audio(q)
    except HTTPException as exc:
        local_error = exc
    # An Edge-locked lesson waits for Edge up to its own synthesis budget (the clip is
    # normally prefetched during playback); otherwise Edge gets the short grace window.
    grace = max(EDGE_HEDGE_GRACE_S, edge_wait)
    worker.join(grace if local_audio is not None else max(grace, 6.0))
    result = box.get("result")
    if result is not None:
        audio, voice, timings = result
        lock_voice_session(q.voice_session, q.language, "edge")
        return {"engine": "edge", "audio": audio, "voice": voice,
                "timings": timings, "reason": "", "voice_engine": "edge",
                "voice_id": voice}
    if local_audio is not None:
        lock_voice_session(q.voice_session, q.language, "local")
        # The learner already has audio: stop the losing Edge attempt now.
        cancel.set()
        error = box.get("error")
        reason = f"edge_error:{error.status_code}" if error is not None else (
            "edge_voice_skipped" if box.get("cancelled") else "edge_slow")
        return {"engine": "local", "audio": local_audio, "timings": None, "reason": reason,
                "voice": identity["label"], "voice_engine": identity["engine"],
                "voice_id": identity["voice_id"]}
    cancel.set()
    return {"engine": "local", "audio": None, "voice": "", "timings": None,
            "reason": "edge_error", "voice_engine": "none", "voice_id": "",
            "error": box.get("error") or local_error}


@router.post("/speech")
def speech(q: Speech):
    started = perf_counter()
    exact_timings = None
    timing_voice = q.voice
    speech_fallback = False
    speech_fallback_reason = ""
    requested_engine = q.engine
    active_engine_id = ""
    if q.engine == "kokoro":
        try:
            audio, active_voice = kokoro_tts.kokoro_read_aloud(q.text, q.voice, q.rate, q.language)
            active_engine = "kokoro"
            active_engine_id = "kokoro"
        except HTTPException as exc:
            diagnostics.log_event("SPEECH", "Kokoro local TTS failed", level="WARNING", status=exc.status_code, detail=exc.detail)
            raise
    elif q.engine == "edge":
        voice_consent.require_external_voice_consent(q, "edge")
        allowed, allow_reason = voice_fallback.edge_allowed(q.language)
        outcome = _hedged_edge_speech(q) if allowed else None
        if outcome is not None and outcome.get("engine") == "edge":
            audio, active_voice = outcome["audio"], outcome["voice"]
            exact_timings = outcome["timings"]
            active_engine = "edge"
            active_engine_id = "edge"
        else:
            # Owner-approved automatic Viviane -> offline Piper/local fallback.
            # Consent was already checked above; local-only mode never reaches here.
            reason = allow_reason if outcome is None else outcome["reason"]
            identity = media.local_engine_identity(q.language, _local_fallback_voice(q.language, "", q.voice_gender) if q.voice_gender
                                                 else _local_fallback_voice(q.language))
            if outcome is not None and outcome.get("audio") is not None:
                audio = outcome["audio"]
                # The hedge already resolved which local engine spoke for this clip.
                identity = {"label": outcome.get("voice") or identity["label"],
                            "engine": outcome.get("voice_engine") or identity["engine"],
                            "voice_id": outcome.get("voice_id") or identity["voice_id"]}
            else:
                try:
                    audio, identity = _local_fallback_audio(q)
                except HTTPException:
                    if outcome is not None and outcome.get("error") is not None:
                        raise outcome["error"]
                    raise HTTPException(503, "Voix locale indisponible pour le repli automatique.")
            active_engine = "local"
            # Round 8 AUD-R8-03: name the engine that actually spoke (SAPI Windows FR
            # for the empty-voice French fallback, Piper lessac for English).
            active_voice = identity["label"]
            active_engine_id = identity["engine"]
            timing_voice = ""
            speech_fallback = True
            speech_fallback_reason = reason
            if reason != "voice_session_local":   # a locked lesson voice is not a fallback event
                voice_fallback.record_fallback(reason, q.language)
            diagnostics.log_event("SPEECH", "Automatic online-to-local voice fallback", level="WARNING",
                                  requested_engine="edge", active_engine="local",
                                  local_engine=identity["engine"], local_voice=identity["voice_id"],
                                  language=q.language, reason=reason)
    elif q.engine == "gemini":
        voice_consent.require_external_voice_consent(q, "gemini")
        key = credentials.gemini_key()
        try:
            gemini_live.validate(key, model.remote_consent.get(), audio_input=False)
            audio = gemini_live.read_aloud(key, q.text, q.rate, q.language)
        except HTTPException as exc:
            diagnostics.log_event("SPEECH", "Gemini TTS failed", level="WARNING", status=exc.status_code, detail=exc.detail)
            raise
        active_engine = "gemini"
        active_engine_id = "gemini"
        active_voice = gemini_live.last_tts_voice_label() or "Gemini"
    elif q.engine == "openai":
        voice_consent.require_external_voice_consent(q, "openai")
        if not model.remote_consent.get():
            raise HTTPException(403, "L’envoi du texte à OpenAI exige votre accord explicite.")
        try:
            audio, active_voice = remote_tts.openai_read_aloud(credentials.openai_key(), q.text, q.voice, q.rate, q.language)
        except HTTPException as exc:
            diagnostics.log_event("SPEECH", "OpenAI TTS failed", level="WARNING", status=exc.status_code, detail=exc.detail)
            raise
        active_engine = "openai"
        active_engine_id = "openai"
    elif q.engine == "elevenlabs":
        voice_consent.require_external_voice_consent(q, "elevenlabs")
        if not model.remote_consent.get():
            raise HTTPException(403, "L’envoi du texte à ElevenLabs exige votre accord explicite.")
        try:
            audio, active_voice = remote_tts.elevenlabs_read_aloud(credentials.elevenlabs_key(), q.text, q.voice, q.language)
        except HTTPException as exc:
            diagnostics.log_event("SPEECH", "ElevenLabs TTS failed", level="WARNING", status=exc.status_code, detail=exc.detail)
            raise
        active_engine = "elevenlabs"
        active_engine_id = "elevenlabs"
    else:
        try:
            audio, identity = _local_fallback_audio(q)
            active_engine = "local"
            # Round 8 AUD-R8-03: the label names the engine that really spoke.
            active_voice = (q.voice or "").strip() or identity["label"]
            active_engine_id = identity["engine"]
        except HTTPException as exc:
            requested_voice = (q.voice or "").strip()
            generic_voice = (not requested_voice
                             or requested_voice.casefold() in {"local", "auto", "voix locale",
                                                               "voix locale (locale)", "local voice"})
            if (exc.status_code != 503 or not generic_voice or q.local_only
                    or not remote_tts.edge_available()):
                diagnostics.log_event("SPEECH", "Local TTS unavailable", level="WARNING", detail=exc.detail,
                                      local_only=bool(q.local_only))
                raise
            # RC-7: local Windows voice missing (common on FR hosts). Fall back to the
            # free Edge neural voice for the requested language, keeping word timings.
            edge_ids = {voice[0] for voice in remote_tts.EDGE_VOICES}
            edge_voice = q.voice if q.voice in edge_ids else ""
            # AUD-CGPT-05: authorization boundary immediately before any outbound transmission.
            try:
                voice_consent.require_external_voice_consent(q, "edge")
            except HTTPException as consent_exc:
                diagnostics.log_event("SPEECH", "Local TTS fallback blocked by voice consent",
                                      level="WARNING", status=consent_exc.status_code)
                raise
            try:
                audio, active_voice, exact_timings = remote_tts.edge_read_aloud(
                    q.text, edge_voice, q.rate, q.language)
            except HTTPException as edge_exc:
                diagnostics.log_event("SPEECH", "Local TTS fallback to Edge failed", level="WARNING",
                                      detail=edge_exc.detail)
                raise exc
            active_engine = "edge"
            active_engine_id = "edge"
            diagnostics.log_event("SPEECH", "Local TTS unavailable; Edge Neural fallback",
                                  level="INFO", lang=q.language, voice=active_voice)
    elapsed = round(1000 * (perf_counter() - started))
    diagnostics.log_event("SPEECH", "Synthesized audio", engine=active_engine, engine_id=active_engine_id,
                          voice=active_voice, lang=q.language, chars=len(q.text), ms=elapsed)
    headers = {
        "X-Speech-Engine": active_engine,
        "X-Speech-Engine-Id": active_engine_id or active_engine,
        "X-Speech-Voice": active_voice.encode("ascii", "ignore").decode("ascii") or active_engine,
        "X-Speech-Ms": str(elapsed),
        "X-Speech-Requested-Engine": str(requested_engine),
        "X-Speech-Fallback": "1" if speech_fallback else "0",
    }
    if speech_fallback:
        headers["X-Speech-Fallback-Reason"] = speech_fallback_reason.encode("ascii", "ignore").decode("ascii") or "edge_unavailable"
    timings = exact_timings if exact_timings else media.compute_word_timings(audio, q.text, q.language, timing_voice)
    if timings:
        headers["X-Word-Timings"] = json.dumps(timings, separators=(",", ":"))
        if exact_timings:
            headers["X-Word-Timings-Exact"] = "1"
    return Response(audio, media_type="audio/wav", headers=headers)


@router.post("/study/podcasts")
def podcast(q: Podcast):
    doc = core.document_or_404(q.document_id)
    if q.chapters:
        selected = [
            chunk for chunk in doc["chunks"]
            if any(ch.start <= chunk["page"] <= ch.end for ch in q.chapters)
        ]
        if not selected:
            raise HTTPException(422, "Les chapitres sélectionnés ne contiennent pas de texte exploitable.")
        passages = learning.materials(selected, 9)
    else:
        passages = learning.materials(doc["chunks"])
    word_budget = {"short": 240, "medium": 480, "long": 760}[q.duration]
    # Owner (27 Dec): the podcast was "pas waouh". Two named hosts, one line each, so the player
    # can give each host its own voice and show the talk as a conversation.
    host_a, host_b = ("Emma", "Leo") if str(q.language).lower().startswith("en") else ("Léa", "Hugo")
    task = (
        f"Écris un dialogue vivant entre deux animateurs de podcast pédagogique, {host_a} et {host_b}. "
        f"Chaque réplique tient sur une seule ligne et commence par le prénom suivi de deux-points "
        f"(« {host_a} : … » puis « {host_b} : … »), en alternant. {host_a} accroche l'auditeur, pose les "
        f"questions qu'un étudiant se pose et relance ; {host_b} explique simplement avec des exemples "
        "concrets tirés du cours. Commence par une accroche qui donne envie d'écouter, avance notion par "
        "notion, et termine par les trois points à retenir. Phrases courtes, ton chaleureux et naturel, "
        "pas de didascalies ni de bruitages, pas de sigles inexpliqués, rien qui ne soit dans le cours."
        if q.format == "podcast"
        else "Écris un cours audio clair avec une introduction, des explications progressives, "
             "des exemples concrets, des pauses naturelles et une récapitulation."
    )
    script = core.generate(learning.prompt_for(q, f"{task} Limite à {word_budget} mots. Pas de Markdown.", passages))[:6000]
    payload = {
        "script": script,
        "language": q.language,
        "format": q.format,
        "duration": q.duration,
        "chapter_titles": [t[:120] for t in q.chapter_titles[:12]],
        "sources": sorted({p["page"] for p in passages}),
    }
    return {"id": store.save(q.document_id, "podcast", payload), **payload}


@router.post("/study/{document_id}/index")
def index_document(document_id: str):
    doc = core.document_or_404(document_id)
    name = os.getenv("OLLAMA_EMBED_MODEL")
    if not name:
        raise HTTPException(503, "Modèle d’indexation non configuré")
    existing = [row for row in store.items(document_id, "embedding") if row["payload"]["model"] == name]
    if existing:
        return {"chunks": len(doc["chunks"]), "model": name}
    vectors = []
    for start in range(0, len(doc["chunks"]), 24):
        vectors.extend(model.embed([c["text"] for c in doc["chunks"][start:start+24]], name))
    key = "embedding:" + document_id + ":" + name
    with store.connect() as db:
        db.execute("INSERT OR IGNORE INTO study_items VALUES (?,?,?,?,?)",
                   (key, document_id, "embedding", json.dumps({"model": name, "vectors": vectors}), store.timestamp()))
    return {"chunks": len(vectors), "model": name}


@router.get("/export")
def export():
    documents = []
    for row in storage.list_documents():
        key = row["id"]
        attachments = {item["kind"]: item["payload"] for item in store.items(key, exclude_embeddings=True)
                       if item["kind"] in {"transcript", "source"}}
        documents.append({"id": key, **storage.get_document(key), "study": learning.dashboard(key), **attachments})
    # Dashboard export deliberately applies the same answer-key visibility as the interactive quiz.
    return {"schema": 1, "documents": documents}


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: str):
    core.document_or_404(document_id)
    store.delete_document(document_id)
    return Response(status_code=204)


@router.delete("/documents/{document_id}/podcasts/{key}", status_code=204)
def delete_podcast(document_id: str, key: str):
    core.document_or_404(document_id)
    with store.connect() as db:
        existing = store.read_item(db, document_id, "podcast", key)
        if existing is None:
            raise HTTPException(404, "Podcast introuvable")
        db.execute(
            "DELETE FROM study_items WHERE id=? AND document_id=? AND kind='podcast'",
            (key, document_id),
        )
    return Response(status_code=204)


@router.get("/documents/{document_id}/pages/{page}")
def read_page(document_id: str, page: int):
    doc = core.document_or_404(document_id)
    chunks = [chunk for chunk in doc["chunks"] if chunk["page"] == page]
    if not chunks:
        raise HTTPException(404, "Page ou section indisponible")
    return {"page": page, "text": core.page_texts(chunks).get(page, "")}



@router.get("/documents/{document_id}/preview")
def document_preview(document_id: str):
    doc = core.document_or_404(document_id)
    with storage.connect() as db:
        original = db.execute("SELECT 1 FROM document_pdfs WHERE document_id=?", (document_id,)).fetchone()
    result = {"pages": doc["pages"], "original": original is not None}
    for item in store.items(document_id, "source"):
        source = item["payload"]
        if source.get("provider") in {"microsoft-learn", "open-course", "comptia", "udemy", "servicenow", "novasavo"} and source.get("units"):
            result["units"] = source["units"]
            break
    return result


@router.get("/documents/{document_id}/chapters")
def lesson_chapters(document_id: str):
    doc = core.document_or_404(document_id)
    pages = {chunk["page"] for chunk in doc["chunks"]}
    for item in store.items(document_id, "source"):
        source = item["payload"]
        if source.get("provider") in {"microsoft-learn", "open-course", "comptia", "udemy", "servicenow", "novasavo"} and source.get("units"):
            return [{"start": index, "end": index, "title": unit["title"]}
                    for index, unit in enumerate(source["units"], 1)
                    if index in pages and unit.get("text_available", True)]
    starts = {}
    data = storage.get_pdf(document_id)
    if data:
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
            for bookmark in reader.outline:
                if isinstance(bookmark, list):
                    continue
                index = reader.get_destination_page_number(bookmark)
                if index is not None and 0 <= index < doc["pages"]:
                    starts.setdefault(index + 1, str(bookmark.title)[:150])
        except Exception:
            starts.clear()
    boundaries = sorted(starts) if starts else list(range(1, doc["pages"] + 1, 5))
    ends = boundaries[1:] + [doc["pages"] + 1]
    return [{"start": start, "end": stop - 1, "title": starts.get(start, "")}
            for start, stop in zip(boundaries, ends)
            if any(start <= page < stop for page in pages)]


@router.get("/documents/{document_id}/pdf")
def original_pdf(document_id: str):
    data = storage.get_pdf(document_id)
    if data is None:
        raise HTTPException(404, "PDF original indisponible")
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=support.pdf"})


@router.get("/documents/{document_id}/preview/{page}")
def preview_page(document_id: str, page: int):
    import pypdfium2 as pdfium

    data = storage.get_pdf(document_id)
    if data is None:
        raise HTTPException(404, "PDF original indisponible")
    with media.pdfium_lock, pdfium.PdfDocument(data) as pdf:
        if not 1 <= page <= len(pdf):
            raise HTTPException(404, "Page indisponible")
        original = pdf[page - 1]
        try:
            width, height = original.get_size()
            scale = min(2.3, 1600 / max(width, height, 1))
            bitmap = original.render(scale=scale)
            try:
                output = io.BytesIO()
                bitmap.to_pil().save(output, format="PNG")
                return Response(output.getvalue(), media_type="image/png")
            finally:
                bitmap.close()
        finally:
            original.close()


@router.get("/documents/{document_id}/find")
def search_document(document_id: str, q: str = Query(min_length=2, max_length=100)):
    doc = core.document_or_404(document_id)
    term = " ".join(q.casefold().split())
    if not term:
        return {"pages": []}
    return {"pages": sorted({chunk["page"] for chunk in doc["chunks"]
                             if term in chunk["text"].casefold()})}


def _extract_pdf_figures(document_id, doc):
    cached = store.items(document_id, "figures_cache")
    if cached:
        return cached[0]["payload"].get("figures", [])
    data = storage.get_pdf(document_id)
    if data is None:
        return []
    from pypdf import PdfReader

    page_text = {}
    for chunk in doc["chunks"]:
        page_text.setdefault(chunk["page"], []).append(chunk["text"])
    figures = []
    try:
        reader = PdfReader(io.BytesIO(data))
        for pno, page in enumerate(reader.pages, 1):
            text = " ".join(page_text.get(pno, []))
            captions = [
                " ".join(m.split())[:140]
                for m in re.findall(r"(?:Figure|Fig\.?|Schéma)\s+\d+(?:[-–.]\d+)?[^\n.]{0,110}", text, flags=re.IGNORECASE)
            ]
            imgs = []
            try:
                imgs = list(page.images)
            except Exception:
                imgs = []
            added_for_page = 0
            for img_idx, img in enumerate(imgs):
                try:
                    raw = img.data
                    if len(raw) < 1500:
                        continue
                except Exception:
                    continue
                cap = captions[added_for_page] if added_for_page < len(captions) else f"Figure · Page {pno}"
                figures.append({"index": len(figures), "page": pno, "image_index": img_idx, "caption": cap})
                added_for_page += 1
                if len(figures) >= 60:
                    break
            if not added_for_page and captions:
                figures.append({"index": len(figures), "page": pno, "image_index": -1, "caption": captions[0]})
            if len(figures) >= 60:
                break
    except Exception:
        figures = []
    store.save(document_id, "figures_cache", {"figures": figures})
    return figures


class CoursePreparationRequest(BaseModel):
    language: Literal["fr", "en"] = "fr"
    source_language: Literal["fr", "en"] | None = None


@router.post("/documents/{document_id}/prepare")
def prepare_document(document_id: str, request: CoursePreparationRequest):
    doc = core.document_or_404(document_id)

    timings = {}

    def prepare():
        figures = course_preparation.measure(
            timings, "figures", lambda: _extract_pdf_figures(document_id, doc))
        result = course_preparation.measure(timings, "source", lambda: course_source.prepare_document(
            document_id, doc["chunks"], request.language, request.source_language, figures=figures))
        return {**result, "pages": doc["pages"], "figures": figures}

    result = course_preparation.measure(
        timings, "total", lambda: course_preparation.prepare_document(prepare))
    diagnostics.log_event("COURSE_PREPARATION", "Document prepared",
                          cached=result["cached"], pages=doc["pages"], timings_ms=timings)
    return {**result, "timings_ms": timings}


@router.get("/documents/{document_id}/figures")
def list_figures(document_id: str):
    doc = core.document_or_404(document_id)
    figures = _extract_pdf_figures(document_id, doc)
    return {"figures": figures, "total": len(figures)}


@router.get("/documents/{document_id}/figures/{index}")
def figure_image(document_id: str, index: int):
    doc = core.document_or_404(document_id)
    figures = _extract_pdf_figures(document_id, doc)
    if not 0 <= index < len(figures):
        raise HTTPException(404, "Figure introuvable")
    entry = figures[index]
    data = storage.get_pdf(document_id)
    if data is None:
        raise HTTPException(404, "PDF original indisponible")
    if entry.get("image_index", -1) >= 0:
        from PIL import Image
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
            page = reader.pages[entry["page"] - 1]
            img_obj = list(page.images)[entry["image_index"]]
            with Image.open(io.BytesIO(img_obj.data)) as pil_img:
                rgb = pil_img.convert("RGBA") if pil_img.mode in {"RGBA", "LA", "P"} else pil_img.convert("RGB")
                rgb.thumbnail((1200, 1200))
                out = io.BytesIO()
                rgb.save(out, format="PNG")
                return Response(out.getvalue(), media_type="image/png")
        except Exception:
            pass
    return preview_page(document_id, entry["page"])


class MicrosoftProfileSync(BaseModel):
    profile_url: str = Field(default="", max_length=500)
    transcript_url: str = Field(default="", max_length=500)
    language: Literal["fr", "en"] = "fr"


class GoogleProfileSync(BaseModel):
    profile_url: str = Field(min_length=5, max_length=500)


@router.get("/profiles/badges")
def get_learning_profile_badges():
    return profile_badges.get_saved_profiles()


@router.post("/profiles/microsoft/sync")
def sync_microsoft_profile_badges(body: MicrosoftProfileSync):
    record = profile_badges.sync_microsoft_profile(
        profile_url=body.profile_url,
        transcript_url=body.transcript_url,
        language=body.language,
    )
    return {"microsoft": record, **profile_badges.get_saved_profiles()}


@router.delete("/profiles/microsoft")
def delete_microsoft_profile_badges():
    return profile_badges.disconnect_profile("microsoft")


@router.post("/profiles/google/sync")
def sync_google_profile_badges(body: GoogleProfileSync):
    record = profile_badges.sync_google_profile(body.profile_url)
    return {"google": record, **profile_badges.get_saved_profiles()}


@router.delete("/profiles/google")
def delete_google_profile_badges():
    return profile_badges.disconnect_profile("google")


class ResourceProfileBody(BaseModel):
    profile: Literal["performance", "balanced", "max_quality"]


@router.get("/resources/status")
def get_resource_status():
    from . import resource_manager
    try:
        installed_models = model.tags()
    except Exception:
        installed_models = None
    return resource_manager.get_resource_manager().diagnostics(installed_models=installed_models)


@router.post("/resources/profile")
def set_resource_profile(body: ResourceProfileBody):
    from . import resource_manager
    try:
        installed_models = model.tags()
    except Exception:
        installed_models = None
    res = resource_manager.get_resource_manager().set_profile(
        resource_manager.ProfileName(body.profile),
        installed_models=installed_models,
    )
    if not res.get("accepted"):
        raise HTTPException(409, res.get("reason") or "Profil refusé par la politique matérielle")
    return res
