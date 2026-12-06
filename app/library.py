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
from html.parser import HTMLParser
from typing import Literal
from urllib.parse import urljoin, urlsplit

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field, SecretStr

from . import comptia, credentials, core, diagnostics, gemini_live, kokoro_tts, learn_import, learning, media, model, novasavo, open_courses, profile_badges, remote_tts, servicenow, storage, study_store as store, updater, web_study

router = APIRouter()


class Speech(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    language: Literal["fr", "en"] = "fr"
    voice: str = Field(default="", max_length=150)
    rate: float = Field(default=1.0, ge=0.8, le=1.2)
    engine: Literal["local", "kokoro", "edge", "gemini", "openai", "elevenlabs"] = "local"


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
            else os.getenv(config[1], "").strip()
        )
        for provider, config in model.CHAT_PROVIDERS.items()
    }
    return {"models": models, "default_model": model._default_local_model() if models else "llama3.2:3b",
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
            "links": bool(os.getenv("PROFESSEUR_LINK_HOSTS"))}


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


@router.post("/speech")
def speech(q: Speech):
    exact_timings = None
    if q.engine == "kokoro":
        try:
            audio, active_voice = kokoro_tts.kokoro_read_aloud(q.text, q.voice, q.rate, q.language)
            active_engine = "kokoro"
        except HTTPException as exc:
            diagnostics.log_event("SPEECH", "Kokoro local TTS failed", level="WARNING", status=exc.status_code, detail=exc.detail)
            raise
    elif q.engine == "edge":
        try:
            audio, active_voice, exact_timings = remote_tts.edge_read_aloud(q.text, q.voice, q.rate, q.language)
        except HTTPException as exc:
            diagnostics.log_event("SPEECH", "Edge Neural TTS failed", level="WARNING", status=exc.status_code, detail=exc.detail)
            raise
        active_engine = "edge"
    elif q.engine == "gemini":
        key = credentials.gemini_key()
        try:
            gemini_live.validate(key, model.remote_consent.get(), audio_input=False)
            audio = gemini_live.read_aloud(key, q.text, q.rate, q.language)
        except HTTPException as exc:
            diagnostics.log_event("SPEECH", "Gemini TTS failed", level="WARNING", status=exc.status_code, detail=exc.detail)
            raise
        active_engine = "gemini"
        active_voice = gemini_live.last_tts_voice_label() or "Gemini"
    elif q.engine == "openai":
        if not model.remote_consent.get():
            raise HTTPException(403, "L’envoi du texte à OpenAI exige votre accord explicite.")
        try:
            audio, active_voice = remote_tts.openai_read_aloud(credentials.openai_key(), q.text, q.voice, q.rate, q.language)
        except HTTPException as exc:
            diagnostics.log_event("SPEECH", "OpenAI TTS failed", level="WARNING", status=exc.status_code, detail=exc.detail)
            raise
        active_engine = "openai"
    elif q.engine == "elevenlabs":
        if not model.remote_consent.get():
            raise HTTPException(403, "L’envoi du texte à ElevenLabs exige votre accord explicite.")
        try:
            audio, active_voice = remote_tts.elevenlabs_read_aloud(credentials.elevenlabs_key(), q.text, q.voice, q.language)
        except HTTPException as exc:
            diagnostics.log_event("SPEECH", "ElevenLabs TTS failed", level="WARNING", status=exc.status_code, detail=exc.detail)
            raise
        active_engine = "elevenlabs"
    else:
        audio = media.synthesize("speak", q.language, q.text, q.voice, q.rate)
        active_engine = "local"
        active_voice = (q.voice or "").strip() or ("Piper FR" if q.language == "fr" else "Local Voice")
    diagnostics.log_event("SPEECH", "Synthesized audio", engine=active_engine, voice=active_voice, lang=q.language, chars=len(q.text))
    headers = {
        "X-Speech-Engine": active_engine,
        "X-Speech-Voice": active_voice.encode("ascii", "ignore").decode("ascii") or active_engine,
    }
    timings = exact_timings if exact_timings else media.compute_word_timings(audio, q.text, q.language, q.voice)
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
    task = ("Écris un dialogue vivant à deux intervenants pour un podcast pédagogique."
            if q.format == "podcast" else "Écris un cours audio clair avec une introduction et une récapitulation.")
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


@router.get("/documents/{document_id}/pages/{page}")
def read_page(document_id: str, page: int):
    doc = core.document_or_404(document_id)
    chunks = [chunk["text"] for chunk in doc["chunks"] if chunk["page"] == page]
    if not chunks:
        raise HTTPException(404, "Page ou section indisponible")
    return {"page": page, "text": chunks[0] + "".join(chunk[180:] for chunk in chunks[1:])}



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
