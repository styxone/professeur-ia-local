"""Official ServiceNow REST API (Table API / Knowledge Base) connector and learning tracks."""
import base64
from html.parser import HTMLParser
import http.client
import ipaddress
import json
import re
import socket
import ssl
from urllib.parse import quote, urlsplit

from fastapi import HTTPException

INSTANCE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}\.service-now\.com$")
SYS_ID_RE = re.compile(r"^[a-f0-9]{32}$")
MAX_RESPONSE_BYTES = 8_000_000
MAX_IMPORT_ARTICLES = 25

SERVICENOW_TRACKS = [
    {
        "uid": "servicenow.csa",
        "title": "ServiceNow CSA — Administrateur Système Certifié",
        "summary": "Fondamentaux de la plateforme ServiceNow : navigation, tables, formulaires, listes, ACL, utilisateurs/rôles, Knowledge Base, catalogue de services et préparation à la certification CSA.",
        "url": "https://learning.servicenow.com/",
        "video_query": "ServiceNow CSA formation complete",
        "level": "Débutant",
        "tag": "Certification CSA",
    },
    {
        "uid": "servicenow.itsm",
        "title": "ServiceNow ITSM — Incidents, Problèmes, Changements & ITIL",
        "summary": "Gestion des services informatiques sur ServiceNow : cycle de vie Incident, Problem, Change Management, SLA, catalogue de requêtes et portail libre-service.",
        "url": "https://learning.servicenow.com/",
        "video_query": "ServiceNow ITSM tutoriel francais",
        "level": "Débutant",
        "tag": "ITSM / ITIL",
    },
    {
        "uid": "servicenow.cad",
        "title": "ServiceNow CAD — Développeur d’Applications & Scripting",
        "summary": "App Engine Studio, Business Rules, Client Scripts, Script Includes, GlideRecord, UI Actions et développement d’applications métier sur une PDI gratuite.",
        "url": "https://developer.servicenow.com/dev.do#!/learn/learning-plans",
        "video_query": "ServiceNow CAD developer scripting GlideRecord",
        "level": "Intermédiaire",
        "tag": "Certification CAD",
    },
    {
        "uid": "servicenow.rest",
        "title": "ServiceNow REST API, IntegrationHub & Flow Designer",
        "summary": "Table API, Scripted REST APIs, REST API Explorer, authentification OAuth2, automatisation no-code avec Flow Designer et intégrations externes.",
        "url": "https://developer.servicenow.com/dev.do#!/reference/api/latest/rest/",
        "video_query": "ServiceNow REST API developer tutorial",
        "level": "Intermédiaire",
        "tag": "API & Intégrations",
    },
    {
        "uid": "servicenow.cmdb",
        "title": "ServiceNow CMDB, Discovery & ITOM",
        "summary": "Configuration Management Database (CMDB), CI classes, cartes de dépendances, CSDM, Discovery et supervision des infrastructures cloud et hybrides.",
        "url": "https://learning.servicenow.com/",
        "video_query": "ServiceNow CMDB Discovery tutorial",
        "level": "Intermédiaire",
        "tag": "CMDB / ITOM",
    },
    {
        "uid": "servicenow.pdi",
        "title": "Premiers pas avec votre instance PDI gratuite ServiceNow",
        "summary": "Créer et réveiller une Personal Developer Instance (devXXXXXX.service-now.com) gratuite, explorer les tables et connecter son API REST à Professeur IA.",
        "url": "https://developer.servicenow.com/",
        "video_query": "ServiceNow Personal Developer Instance debuter",
        "level": "Débutant",
        "tag": "Instance PDI",
    },
]


class _PinnedServiceNowHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address, timeout=15):
        super().__init__(host, timeout=timeout, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        conn = socket.create_connection((self.address, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(conn, server_hostname=self.host)
        except BaseException:
            conn.close()
            raise


class _KbHtmlParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "iframe", "svg"}:
            self.skip_depth += 1
        elif tag == "br" and not self.skip_depth:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "iframe", "svg"}:
            self.skip_depth = max(0, self.skip_depth - 1)
        elif tag in {"p", "div", "li", "h1", "h2", "h3", "h4", "tr", "pre", "section"} and not self.skip_depth:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip_depth and data.strip():
            self.parts.append(data.strip() + " ")

    def text(self):
        lines = [" ".join(line.split()) for line in "".join(self.parts).splitlines()]
        return "\n".join(line for line in lines if line)


def html_to_text(raw_html):
    parser = _KbHtmlParser()
    parser.feed(str(raw_html or ""))
    parser.close()
    return parser.text()


def normalize_instance(raw):
    value = (raw or "").strip().lower()
    if not value:
        raise HTTPException(422, "Indiquez le nom ou l’URL de votre instance ServiceNow (ex. dev123456.service-now.com).")
    if "://" in value:
        parsed = urlsplit(value)
        if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None, 443):
            raise HTTPException(422, "Utilisez une URL HTTPS ServiceNow valide (https://votre-instance.service-now.com).")
        host = (parsed.hostname or "").lower()
    else:
        host = value.split("/", 1)[0]
        if "." not in host and re.fullmatch(r"[a-z0-9][a-z0-9-]{1,62}", host):
            host = f"{host}.service-now.com"
    if not INSTANCE_RE.fullmatch(host):
        raise HTTPException(422, "Seules les instances officielles *.service-now.com sont autorisées.")
    return host


def _auth_headers(config):
    mode = (config.get("auth_mode") or "basic").lower()
    secret = config.get("secret") or ""
    if mode == "apikey":
        return {"x-sn-apikey": secret}
    if mode == "bearer":
        return {"Authorization": f"Bearer {secret}"}
    user = config.get("username") or ""
    token = base64.b64encode(f"{user}:{secret}".encode("utf-8")).decode("ascii")
    return {"Authorization": f"Basic {token}"}


def request_json(config, path, *, timeout=15):
    host = normalize_instance(config.get("instance"))
    try:
        addresses = {row[4][0] for row in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
        if not addresses or any(not ipaddress.ip_address(ip).is_global or ipaddress.ip_address(ip).is_multicast
                                for ip in addresses):
            raise HTTPException(422, "Adresse ServiceNow non publique.")
        client = _PinnedServiceNowHTTPS(host, sorted(addresses)[0], timeout=timeout)
        try:
            req_headers = {
                "Accept": "application/json",
                "Accept-Encoding": "identity",
                "User-Agent": "ProfesseurIA-local/1.0 (ServiceNow REST)",
                **_auth_headers(config),
            }
            client.request("GET", path, headers=req_headers)
            response = client.getresponse()
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise HTTPException(413, "Réponse ServiceNow trop volumineuse.")
            if response.status in {401, 403}:
                detail = ""
                try:
                    err_json = json.loads(raw.decode("utf-8", errors="ignore"))
                    err_obj = err_json.get("error") if isinstance(err_json, dict) else None
                    if isinstance(err_obj, dict):
                        detail = " — ".join(p for p in (err_obj.get("message"), err_obj.get("detail")) if p)
                except ValueError:
                    pass
                hint = (
                    " (Astuce PDI neuve : cliquez d’abord sur « Start Building » sur developer.servicenow.com "
                    "pour activer votre mot de passe admin.)"
                )
                extra = f" [{detail[:140]}]" if detail else ""
                raise HTTPException(422, f"Authentification ServiceNow refusée{extra}.{hint}")
            if response.status == 404:
                raise HTTPException(422, "Instance ou table ServiceNow introuvable.")
            if response.status >= 500 or response.status in {302, 503}:
                raise HTTPException(502, "L’instance ServiceNow est indisponible ou en veille (réveillez votre PDI sur developer.servicenow.com).")
            if response.status != 200:
                raise HTTPException(502, f"Réponse ServiceNow inattendue (HTTP {response.status}).")
            decoded = raw.decode(response.headers.get_content_charset("utf-8"), errors="replace")
            return json.loads(decoded)
        finally:
            client.close()
    except HTTPException:
        raise
    except (OSError, ValueError, LookupError, http.client.HTTPException) as exc:
        raise HTTPException(502, "Impossible de joindre votre instance ServiceNow. Vérifiez l’adresse et qu’elle n’est pas en veille.") from exc


def test_connection(config, requester=None):
    call = requester or request_json
    data = call(config, "/api/now/table/kb_knowledge?sysparm_limit=1&sysparm_fields=sys_id,number")
    if not isinstance(data, dict) or "result" not in data:
        raise HTTPException(502, "Réponse inattendue de l’API ServiceNow (vérifiez que votre instance PDI est réveillée).")
    return {"connected": True, "instance": normalize_instance(config.get("instance"))}


def _display_val(field):
    if isinstance(field, dict):
        return str(field.get("display_value") or field.get("value") or "").strip()
    return str(field or "").strip()


def search_knowledge(config, q="", limit=20, requester=None):
    call = requester or request_json
    limit = max(1, min(40, int(limit)))
    clauses = ["workflow_state=published"]
    clean_q = " ".join((q or "").split())[:120].replace("^", " ")
    if clean_q:
        clauses.append(f"short_descriptionLIKE{clean_q}^ORtextLIKE{clean_q}^ORnumberLIKE{clean_q}")
    query = "^".join(clauses) + "^ORDERBYDESCsys_updated_on"
    fields = "sys_id,number,short_description,kb_knowledge_base,kb_category,sys_updated_on"
    path = (
        f"/api/now/table/kb_knowledge?sysparm_display_value=all"
        f"&sysparm_limit={limit}&sysparm_fields={fields}&sysparm_query={quote(query, safe='=^_,')}"
    )
    data = call(config, path)
    host = normalize_instance(config.get("instance"))
    items = []
    for row in (data.get("result") or []):
        if not isinstance(row, dict):
            continue
        sid = row.get("sys_id")
        if isinstance(sid, dict):
            sid = sid.get("value") or sid.get("display_value")
        sid = str(sid or "").strip()
        if not sid:
            continue
        number = _display_val(row.get("number"))
        title = _display_val(row.get("short_description")) or number or "Article KB"
        items.append({
            "sys_id": sid,
            "number": number,
            "title": title[:200],
            "knowledge_base": _display_val(row.get("kb_knowledge_base")),
            "category": _display_val(row.get("kb_category")),
            "updated_on": _display_val(row.get("sys_updated_on"))[:19],
            "url": f"https://{host}/kb_view.do?sys_kb_id={sid}",
        })
    return {"instance": host, "total": len(items), "items": items}


def import_knowledge_articles(config, sys_ids, save, *, title="", requester=None):
    call = requester or request_json
    cleaned_ids = [s.strip().lower() for s in (sys_ids or []) if isinstance(s, str) and SYS_ID_RE.fullmatch(s.strip().lower())]
    cleaned_ids = list(dict.fromkeys(cleaned_ids))[:MAX_IMPORT_ARTICLES]
    if not cleaned_ids:
        raise HTTPException(422, "Sélectionnez au moins un article ServiceNow valide à importer.")
    host = normalize_instance(config.get("instance"))
    query = "sys_idIN" + ",".join(cleaned_ids)
    fields = "sys_id,number,short_description,text,kb_knowledge_base,kb_category"
    path = (
        f"/api/now/table/kb_knowledge?sysparm_display_value=all"
        f"&sysparm_limit={len(cleaned_ids)}&sysparm_fields={fields}&sysparm_query={quote(query, safe='=_,')}"
    )
    data = call(config, path)
    rows = data.get("result") or []
    pages = []
    units = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        sid = row.get("sys_id")
        if isinstance(sid, dict):
            sid = sid.get("value") or sid.get("display_value")
        sid = str(sid or "").strip()
        number = _display_val(row.get("number"))
        short_desc = _display_val(row.get("short_description")) or number or "Article ServiceNow"
        raw_text = row.get("text")
        if isinstance(raw_text, dict):
            raw_text = raw_text.get("value") or raw_text.get("display_value") or ""
        body = html_to_text(raw_text)
        if not body:
            body = short_desc
        header = f"{number} — {short_desc}" if number and number not in short_desc else short_desc
        pages.append(f"{header}\n\n{body}")
        units.append({
            "title": header[:180],
            "url": f"https://{host}/kb_view.do?sys_kb_id={sid}" if sid else f"https://{host}/",
            "language": "fr-fr",
            "text_available": True,
        })
    if not pages:
        raise HTTPException(422, "Aucun article ServiceNow exploitable n’a été retourné par l’instance.")
    course_title = title.strip() if title.strip() else (
        f"ServiceNow — {units[0]['title']}" if len(units) == 1 else f"ServiceNow ({host}) — {len(units)} articles KB"
    )
    source = {
        "url": f"https://{host}/",
        "provider": "servicenow",
        "provider_name": f"ServiceNow ({host})",
        "units": units,
    }
    return save(course_title[:200], pages, [], ("source", source), preserve_layout=True)
