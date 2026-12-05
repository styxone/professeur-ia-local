"""Read-only public profile & badge synchronization for Microsoft Learn and Google (Skills Boost, g.dev, Credly)."""
from datetime import datetime, timezone
import html
import json
import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from fastapi import HTTPException

from . import diagnostics, storage, study_store as store

MICROSOFT_HOSTS = {"learn.microsoft.com"}
GOOGLE_BADGE_HOSTS = {
    "cloudskillsboost.google",
    "www.cloudskillsboost.google",
    "skills.google",
    "www.skills.google",
    "g.dev",
    "developers.google.com",
    "credly.com",
    "www.credly.com",
}
USER_AGENT = "ProfesseurIA-local/1.0 (https://127.0.0.1; educational profile reader)"
MAX_BODY_BYTES = 4_000_000


def _store_path():
    path = storage.DB_PATH.parent / "learning_profiles.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _profile_bucket() -> str:
    return (store.profile.get() or "default").strip() or "default"


def _read_all() -> dict:
    path = _store_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_all(data: dict) -> None:
    path = _store_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def get_saved_profiles() -> dict:
    bucket = _read_all().get(_profile_bucket(), {})
    return {
        "microsoft": bucket.get("microsoft"),
        "google": bucket.get("google"),
    }


def _save_provider_profile(provider: str, payload: dict | None) -> dict:
    data = _read_all()
    key = _profile_bucket()
    bucket = data.setdefault(key, {})
    if payload is None:
        bucket.pop(provider, None)
    else:
        bucket[provider] = payload
    _write_all(data)
    return get_saved_profiles()


def disconnect_profile(provider: str) -> dict:
    return _save_provider_profile(provider, None)


def _fetch_allowed(url: str, allowed_hosts: set[str], *, accept: str = "application/json", timeout: int = 18) -> tuple[str, str]:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in allowed_hosts or parsed.username or parsed.password:
        raise HTTPException(400, f"Domaine non autorisé pour la synchronisation ({host or 'invalide'}).")
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": accept,
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final_host = (urlsplit(resp.geturl()).hostname or "").lower()
            if final_host not in allowed_hosts:
                raise HTTPException(400, "Redirection vers un domaine non autorisé.")
            ctype = resp.headers.get("Content-Type", "")
            raw = resp.read(MAX_BODY_BYTES).decode("utf-8", errors="replace")
            return raw, ctype
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise HTTPException(404, "Profil introuvable ou défini en mode privé.") from exc
        if exc.code in (401, 403):
            raise HTTPException(403, "Ce profil est privé. Activez la visibilité publique dans les paramètres de votre compte.") from exc
        raise HTTPException(502, f"Le service distant a répondu avec le code HTTP {exc.code}.") from exc
    except OSError as exc:
        raise HTTPException(503, "Impossible de joindre le service distant. Vérifiez votre connexion Internet.") from exc


def _parse_microsoft_inputs(profile_url: str, transcript_url: str) -> tuple[str, str]:
    raw_profile = (profile_url or "").strip()
    raw_transcript = (transcript_url or "").strip()
    username = ""
    share_id = ""

    for candidate in (raw_transcript, raw_profile):
        if not candidate:
            continue
        m_share = re.search(
            r"learn\.microsoft\.com/(?:[a-z]{2}-[a-z]{2}/)?(?:users/[^/?#]+/transcript/|api/profiles/transcript/share/)([A-Za-z0-9_-]{6,80})",
            candidate,
            re.IGNORECASE,
        )
        if m_share and not share_id:
            share_id = m_share.group(1)

    if raw_profile:
        if raw_profile.startswith(("http://", "https://")):
            parsed = urlsplit(raw_profile)
            if (parsed.hostname or "").lower() not in MICROSOFT_HOSTS:
                raise HTTPException(400, "L’URL doit pointer vers learn.microsoft.com.")
            m_user = re.search(r"/(?:[a-z]{2}-[a-z]{2}/)?users/([A-Za-z0-9._-]{2,80})", parsed.path, re.IGNORECASE)
            if m_user:
                username = m_user.group(1)
        elif re.fullmatch(r"[A-Za-z0-9._-]{2,80}", raw_profile):
            username = raw_profile

    if not username and raw_transcript:
        m_user = re.search(r"/users/([A-Za-z0-9._-]{2,80})", raw_transcript, re.IGNORECASE)
        if m_user:
            username = m_user.group(1)

    if not username and not share_id:
        raise HTTPException(
            400,
            "Indiquez votre pseudo/URL de profil public Microsoft Learn (ex. https://learn.microsoft.com/fr-fr/users/mon-pseudo) ou votre lien de partage de relevé.",
        )
    return username, share_id


def sync_microsoft_profile(profile_url: str = "", transcript_url: str = "", language: str = "fr") -> dict:
    username, share_id = _parse_microsoft_inputs(profile_url, transcript_url)
    locale = "fr-fr" if language == "fr" else "en-us"
    display_name = username
    user_id = ""
    level = 0
    xp = 0
    badges: list[dict] = []
    certifications: list[dict] = []
    completed_uids: set[str] = set()
    completed_titles: set[str] = set()

    if username:
        raw_prof, _ = _fetch_allowed(f"https://learn.microsoft.com/api/profiles/{username}", MICROSOFT_HOSTS)
        try:
            prof = json.loads(raw_prof)
        except ValueError as exc:
            raise HTTPException(502, "Réponse inattendue du profil Microsoft Learn.") from exc
        if prof.get("isPrivate"):
            raise HTTPException(
                403,
                "Votre profil Microsoft Learn est en mode Privé. Désactivez le mode privé dans vos paramètres Microsoft Learn puis réessayez.",
            )
        user_id = str(prof.get("userId") or "")
        display_name = str(prof.get("displayName") or username)

        if user_id:
            # Fetch XP & Level
            try:
                raw_xp, _ = _fetch_allowed(f"https://learn.microsoft.com/api/achievements/xp/{user_id}", MICROSOFT_HOSTS)
                xp_data = json.loads(raw_xp)
                xp = int(xp_data.get("totalPoints") or xp_data.get("total") or 0)
                level = int(xp_data.get("level", {}).get("levelNumber") if isinstance(xp_data.get("level"), dict) else (xp_data.get("level") or 0))
            except Exception:
                pass

            # Fetch Achievements (badges & trophies)
            try:
                raw_ach, _ = _fetch_allowed(
                    f"https://learn.microsoft.com/api/achievements/user/{user_id}?locale={locale}",
                    MICROSOFT_HOSTS,
                )
                ach_data = json.loads(raw_ach)
                rows = ach_data.get("achievements") if isinstance(ach_data, dict) else (ach_data if isinstance(ach_data, list) else [])
                for row in (rows or [])[:120]:
                    if not isinstance(row, dict):
                        continue
                    title = str(row.get("title") or row.get("name") or "").strip()
                    uid = str(row.get("typeId") or row.get("uid") or row.get("id") or "").strip()
                    kind = str(row.get("category") or row.get("type") or "badge").strip()
                    granted = str(row.get("grantedOn") or row.get("earnedOn") or "")[:10]
                    item_url = str(row.get("url") or row.get("learnUrl") or "")
                    if item_url.startswith("/"):
                        item_url = "https://learn.microsoft.com" + item_url
                    if title:
                        badges.append({
                            "title": title,
                            "kind": kind,
                            "earned_at": granted,
                            "uid": uid,
                            "url": item_url or f"https://learn.microsoft.com/{locale}/users/{username}/achievements",
                        })
                        completed_titles.add(title.casefold())
                    if uid:
                        completed_uids.add(uid.casefold())
            except Exception as exc:
                diagnostics.log_event("PROFILE_SYNC", f"MS Learn achievements fetch warning: {type(exc).__name__}", level="WARNING")

    if share_id:
        raw_tr, _ = _fetch_allowed(
            f"https://learn.microsoft.com/api/profiles/transcript/share/{share_id}?locale={locale}",
            MICROSOFT_HOSTS,
        )
        try:
            tr = json.loads(raw_tr)
        except ValueError as exc:
            raise HTTPException(502, "Impossible de lire le relevé partagé Microsoft Learn.") from exc
        if not display_name and isinstance(tr, dict):
            display_name = str(tr.get("userName") or tr.get("displayName") or "Microsoft Learn")
        # Certifications & Passed Exams
        for cert in (tr.get("certificationData", {}).get("activeCertifications") or tr.get("certifications") or []):
            if not isinstance(cert, dict):
                continue
            title = str(cert.get("name") or cert.get("title") or "").strip()
            if title:
                certifications.append({
                    "title": title,
                    "issuer": "Microsoft",
                    "earned_at": str(cert.get("dateEarned") or cert.get("earnedOn") or "")[:10],
                    "expires_at": str(cert.get("expiration") or "")[:10],
                    "url": str(cert.get("credentialUrl") or cert.get("url") or f"https://learn.microsoft.com/{locale}/users/{username}/transcript/{share_id}"),
                })
        for exam in (tr.get("certificationData", {}).get("passedExams") or tr.get("passedExams") or []):
            if not isinstance(exam, dict):
                continue
            title = str(exam.get("name") or exam.get("examNumber") or "").strip()
            if title and not any(c["title"] == title for c in certifications):
                certifications.append({
                    "title": title,
                    "issuer": "Microsoft Exam",
                    "earned_at": str(exam.get("datePassed") or "")[:10],
                    "url": f"https://learn.microsoft.com/{locale}/users/{username}/transcript/{share_id}" if username else "",
                })
        # Completed modules / learning paths from transcript
        for section_key in ("modules", "learningPaths", "completedModules", "training"):
            entries = tr.get(section_key) or []
            if isinstance(entries, dict):
                entries = entries.get("modules") or entries.get("items") or []
            for mod in (entries or []):
                if not isinstance(mod, dict):
                    continue
                t = str(mod.get("title") or mod.get("name") or "").strip()
                u = str(mod.get("uid") or mod.get("id") or "").strip()
                if t:
                    completed_titles.add(t.casefold())
                if u:
                    completed_uids.add(u.casefold())

    canonical_profile = (
        f"https://learn.microsoft.com/{locale}/users/{username}"
        if username else
        f"https://learn.microsoft.com/{locale}/users/me/transcript/{share_id}"
    )
    canonical_transcript = (
        f"https://learn.microsoft.com/{locale}/users/{username}/transcript/{share_id}"
        if (username and share_id) else (transcript_url.strip() if share_id else "")
    )
    record = {
        "connected": True,
        "username": username,
        "display_name": display_name or username or "Profil Microsoft Learn",
        "profile_url": canonical_profile,
        "transcript_url": canonical_transcript,
        "level": level,
        "xp": xp,
        "badges": badges[:100],
        "badge_count": len(badges),
        "certifications": certifications[:50],
        "certification_count": len(certifications),
        "completed_uids": sorted(completed_uids)[:400],
        "completed_titles": sorted(completed_titles)[:400],
        "synced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    _save_provider_profile("microsoft", record)
    diagnostics.log_event("PROFILE_SYNC", "Microsoft Learn synced", badges=len(badges), certs=len(certifications))
    return record


def _clean_html_text(snippet: str) -> str:
    text = re.sub(r"<[^>]+>", " ", snippet or "")
    return " ".join(html.unescape(text).split()).strip()


def _parse_skills_boost_html(page_html: str, profile_url: str) -> tuple[str, list[dict]]:
    name_match = re.search(r"<h1[^>]*>(.*?)</h1>", page_html, re.IGNORECASE | re.DOTALL)
    display_name = _clean_html_text(name_match.group(1)) if name_match else "Profil Google Cloud Skills Boost"
    badges: list[dict] = []
    seen = set()

    # Skills Boost public profile badge cards
    for block in re.findall(r'<div[^>]+class="[^"]*profile-badge[^"]*"[^>]*>(.*?)</div>\s*</div>', page_html, re.IGNORECASE | re.DOTALL):
        title_m = re.search(r'<span[^>]+class="[^"]*ql-title-medium[^"]*"[^>]*>(.*?)</span>', block, re.IGNORECASE | re.DOTALL)
        if not title_m:
            title_m = re.search(r'alt="([^"]{4,140})"', block, re.IGNORECASE)
        date_m = re.search(r'<span[^>]+class="[^"]*ql-body-medium[^"]*"[^>]*>(.*?)</span>', block, re.IGNORECASE | re.DOTALL)
        href_m = re.search(r'href="([^"]+/badges/[^"]+)"', block, re.IGNORECASE)
        title = _clean_html_text(title_m.group(1)) if title_m else ""
        if title and title.casefold() not in seen:
            seen.add(title.casefold())
            badge_url = href_m.group(1) if href_m else profile_url
            if badge_url.startswith("/"):
                badge_url = "https://www.cloudskillsboost.google" + badge_url
            badges.append({
                "title": title,
                "issuer": "Google Cloud Skills Boost",
                "earned_at": _clean_html_text(date_m.group(1)) if date_m else "",
                "url": badge_url,
            })

    # Generic fallback for badge links in Skills Boost / Google Skills HTML
    if not badges:
        for m in re.finditer(r'href="([^"]*/public_profiles/[^"]+/badges/\d+[^"]*)"[^>]*>.*?alt="([^"]{4,140})"', page_html, re.IGNORECASE | re.DOTALL):
            href, alt = m.group(1), html.unescape(m.group(2)).strip()
            if alt and alt.casefold() not in seen:
                seen.add(alt.casefold())
                if href.startswith("/"):
                    href = "https://www.cloudskillsboost.google" + href
                badges.append({
                    "title": alt,
                    "issuer": "Google Cloud Skills Boost",
                    "earned_at": "",
                    "url": href,
                })
    return display_name, badges[:100]


def _parse_gdev_html(page_html: str, profile_url: str) -> tuple[str, list[dict]]:
    title_m = re.search(r"<title>(.*?)</title>", page_html, re.IGNORECASE | re.DOTALL)
    display_name = _clean_html_text(title_m.group(1)).split("|")[0].strip() if title_m else "Google Developer Profile"
    badges: list[dict] = []
    seen = set()
    # Look for structured badge titles in g.dev / developers.google.com profile pages
    for m in re.finditer(r'"badgeTitle"\s*:\s*"([^"]{3,140})"|"title"\s*:\s*"([^"]{4,120})"\s*,\s*"badge', page_html):
        t = html.unescape((m.group(1) or m.group(2) or "").strip())
        if t and t.casefold() not in seen:
            seen.add(t.casefold())
            badges.append({
                "title": t,
                "issuer": "Google Developers",
                "earned_at": "",
                "url": profile_url,
            })
    return display_name or "Google Developer Profile", badges[:100]


def sync_google_profile(profile_url: str) -> dict:
    raw_url = (profile_url or "").strip()
    if not raw_url:
        raise HTTPException(
            400,
            "Collez l’URL de votre profil public Google Cloud Skills Boost (cloudskillsboost.google/public_profiles/…), Google Developer Profile (g.dev/…) ou Credly (credly.com/users/…).",
        )
    if not raw_url.startswith("https://"):
        if raw_url.startswith("http://"):
            raw_url = "https://" + raw_url[len("http://"):]
        else:
            raw_url = "https://" + raw_url
    parsed = urlsplit(raw_url)
    host = (parsed.hostname or "").lower()
    if host not in GOOGLE_BADGE_HOSTS:
        raise HTTPException(
            400,
            "URL non reconnue. Utilisez un profil public cloudskillsboost.google, skills.google, g.dev, developers.google.com/profile ou credly.com/users/…",
        )

    display_name = "Profil Google"
    source_label = "Google"
    badges: list[dict] = []
    certifications: list[dict] = []

    if host in {"credly.com", "www.credly.com"}:
        m = re.search(r"/users/([A-Za-z0-9._-]+)", parsed.path)
        if not m:
            raise HTTPException(400, "URL Credly invalide (format attendu : https://www.credly.com/users/votre-identifiant).")
        handle = m.group(1)
        source_label = "Credly (Badges Google & Cloud)"
        display_name = handle
        raw_json, _ = _fetch_allowed(f"https://www.credly.com/users/{handle}/badges.json", GOOGLE_BADGE_HOSTS)
        try:
            payload = json.loads(raw_json)
        except ValueError as exc:
            raise HTTPException(502, "Impossible de lire les badges Credly.") from exc
        rows = payload.get("data") if isinstance(payload, dict) else []
        for row in (rows or [])[:120]:
            if not isinstance(row, dict):
                continue
            tmpl = row.get("badge_template") or {}
            title = str(tmpl.get("name") or "").strip()
            issuer = ""
            entities = (tmpl.get("issuer") or {}).get("entities") or []
            if entities and isinstance(entities[0], dict):
                issuer = str((entities[0].get("entity") or {}).get("name") or "")
            issued_at = str(row.get("issued_at_date") or row.get("issued_at") or "")[:10]
            badge_id = str(row.get("id") or "")
            verify_url = f"https://www.credly.com/badges/{badge_id}/public_url" if badge_id else raw_url
            entry = {
                "title": title,
                "issuer": issuer or "Credly",
                "earned_at": issued_at,
                "url": verify_url,
            }
            if title:
                if "certif" in title.lower() or "associate" in title.lower() or "professional" in title.lower():
                    certifications.append(entry)
                badges.append(entry)
    elif host in {"cloudskillsboost.google", "www.cloudskillsboost.google", "skills.google", "www.skills.google"}:
        source_label = "Google Cloud Skills Boost"
        page_html, _ = _fetch_allowed(raw_url, GOOGLE_BADGE_HOSTS, accept="text/html,application/xhtml+xml")
        display_name, badges = _parse_skills_boost_html(page_html, raw_url)
    else:
        source_label = "Google Developer Profile"
        page_html, _ = _fetch_allowed(raw_url, GOOGLE_BADGE_HOSTS, accept="text/html,application/xhtml+xml")
        display_name, badges = _parse_gdev_html(page_html, raw_url)

    completed_titles = sorted({b["title"].casefold() for b in badges if b.get("title")})[:400]
    record = {
        "connected": True,
        "source": source_label,
        "display_name": display_name,
        "profile_url": raw_url,
        "badges": badges[:100],
        "badge_count": len(badges),
        "certifications": certifications[:50],
        "certification_count": len(certifications),
        "completed_titles": completed_titles,
        "synced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    _save_provider_profile("google", record)
    diagnostics.log_event("PROFILE_SYNC", f"Google profile synced ({source_label})", badges=len(badges))
    return record
