"""Request boundary for a loopback-only browser application."""
import re

from starlette.responses import JSONResponse

from . import model, study_store

PROFILE = re.compile(r"[0-9a-f]{32}")
LOOPBACK = re.compile(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?")


class LocalAccess:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope["headers"])
        host = headers.get(b"host", b"").decode("latin1")
        origin = headers.get(b"origin", b"").decode("latin1")
        key = headers.get(b"x-study-profile", b"").decode("latin1")
        selected = headers.get(b"x-study-model", b"").decode("latin1")
        provider = headers.get(b"x-study-provider", b"ollama").decode("latin1")
        method = scope["method"]
        length = headers.get(b"content-length", b"0")
        maximum = {"/upload": 66_000_000, "/transcribe": 10_100_000,
                   "/study/tutor/live": 4_100_000, "/udemy/import": 1_500_000}.get(scope["path"], 128_000)
        if not LOOPBACK.fullmatch(host) or (origin and origin != "http://" + host):
            status, detail = 403, "Origine ou hôte interdit"
        elif (headers.get(b"sec-fetch-site") in (b"cross-site", b"same-site")
              and not (method == "GET" and scope["path"] == "/" and headers.get(b"sec-fetch-mode") == b"navigate")):
            status, detail = 403, "Requête provenant d’un autre site"
        elif key and not PROFILE.fullmatch(key):
            status, detail = 400, "Profil invalide"
        elif provider not in {"ollama", *model.CHAT_PROVIDERS}:
            status, detail = 400, "Fournisseur invalide"
        elif selected and not model.local_model(selected):
            status, detail = 400, "Modèle invalide"
        elif not length.isdigit() or len(length) > 9 or int(length) > maximum:
            status, detail = 413, "Requête trop volumineuse"
        elif method == "POST" and (b"content-length" not in headers or b"transfer-encoding" in headers):
            status, detail = 411, "Taille de requête requise"
        else:
            profile_token = study_store.profile.set(key)
            model_token = model.model_choice.set(selected)
            provider_token = model.remote_provider.set(provider)
            remote_token = model.remote_consent.set(headers.get(b"x-study-remote-consent") == b"yes")

            is_cloudbench = scope["path"].startswith("/cloudbench")

            async def secure_send(message):
                if message["type"] == "http.response.start":
                    if is_cloudbench:
                        message["headers"] += [
                            (b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff"),
                            (b"x-frame-options", b"SAMEORIGIN"), (b"referrer-policy", b"strict-origin-when-cross-origin"),
                            (b"content-security-policy", b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                             b"img-src 'self' data: blob:; font-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'self'"),
                        ]
                    else:
                        message["headers"] += [
                            (b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff"),
                            (b"x-frame-options", b"DENY"), (b"referrer-policy", b"strict-origin-when-cross-origin"),
                            (b"content-security-policy", b"default-src 'self'; script-src 'self'; style-src 'self'; "
                             b"img-src 'self' blob: https://i.ytimg.com; media-src 'self' blob:; "
                             b"frame-src 'self' https://www.youtube-nocookie.com https://www.youtube.com; "
                             b"object-src 'none'; base-uri 'none'; frame-ancestors 'none'"),
                        ]
                await send(message)

            try:
                await self.app(scope, receive, secure_send)
            finally:
                model.remote_consent.reset(remote_token)
                model.remote_provider.reset(provider_token)
                model.model_choice.reset(model_token)
                study_store.profile.reset(profile_token)
            return
        await JSONResponse({"detail": detail}, status_code=status)(scope, receive, send)

