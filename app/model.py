"""Ollama transport. Local requests bypass proxies and redirects."""
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
from contextvars import ContextVar
from urllib.parse import urlsplit

from fastapi import HTTPException

from . import credentials, diagnostics

model_choice = ContextVar("model_choice", default="")
remote_consent = ContextVar("remote_consent", default=False)
remote_provider = ContextVar("remote_provider", default="ollama")
fast_mode = ContextVar("fast_mode", default=False)
max_tokens = ContextVar("max_tokens", default=0)
CHAT_PROVIDERS = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
               "GEMINI_API_KEY", "PROFESSEUR_GEMINI_MODEL", "gemini-3.1-flash-lite"),
    "groq": ("https://api.groq.com/openai/v1/chat/completions",
             "GROQ_API_KEY", "PROFESSEUR_GROQ_MODEL", "openai/gpt-oss-20b"),
    "mistral": ("https://api.mistral.ai/v1/chat/completions",
                "MISTRAL_API_KEY", "PROFESSEUR_MISTRAL_MODEL", "mistral-small-latest"),
}

MODEL_PATTERN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_./:-]{0,99}")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def local_model(name):
    return bool(MODEL_PATTERN.fullmatch(name) and "cloud" not in name.lower())


def endpoint(path):
    base = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/generate")
    url = urlsplit(base)
    if url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost", "::1"} or url.username or url.password:
        raise HTTPException(503, "OLLAMA_URL doit désigner un serveur Ollama local")
    return f"{url.scheme}://{url.netloc}/api/{path}"


def call(url, payload=None, token=None, timeout=120, *, google_key=None):
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "ProfesseurIA-local/1.0",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    if google_key:
        headers["x-goog-api-key"] = google_key
    data = None if payload is None else json.dumps(payload, allow_nan=False).encode()
    try:
        request = urllib.request.Request(url, data, headers)
        with opener.open(request, timeout=timeout) as response:
            return json.loads(response.read(12_000_000))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise HTTPException(429, "Quota ou limite du service atteint. Réessayez plus tard ou utilisez Ollama.") from exc
        if exc.code in (401, 403):
            raise HTTPException(503, "Accès refusé par le service IA. Vérifiez la configuration et les droits de la clé API.") from exc
        raise HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.") from exc
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.") from exc


_GEMINI_CHAT_FALLBACKS = (
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
)
_GEMINI_CHAT_COOLDOWN: dict[str, float] = {}
_GEMINI_PREFERRED_MODEL = ""


def reset_gemini_health():
    global _GEMINI_PREFERRED_MODEL
    _GEMINI_CHAT_COOLDOWN.clear()
    _GEMINI_PREFERRED_MODEL = ""


def active_gemini_chat_model() -> str:
    return _GEMINI_PREFERRED_MODEL or os.getenv("PROFESSEUR_GEMINI_MODEL") or CHAT_PROVIDERS["gemini"][3]


def probe_and_repair_gemini_chat(key: str) -> dict:
    """Clear cooldowns, test Gemini chat models in order, and lock the healthiest model."""
    global _GEMINI_PREFERRED_MODEL
    if not key:
        return {"ok": False, "model": "", "reason": "Aucune clé API Gemini enregistrée."}
    reset_gemini_health()
    url = CHAT_PROVIDERS["gemini"][0]
    primary = os.getenv("PROFESSEUR_GEMINI_MODEL") or CHAT_PROVIDERS["gemini"][3]
    ordered = list(dict.fromkeys([primary, *_GEMINI_CHAT_FALLBACKS]))
    last_reason = "Service Gemini indisponible."
    for candidate in ordered:
        payload = {
            "model": candidate,
            "messages": [{"role": "user", "content": "OK"}],
            "temperature": 0.0,
            "max_tokens": 8,
        }
        try:
            result = call(url, payload, key, timeout=14)
            content = result["choices"][0]["message"]["content"]
            if isinstance(content, str) and content.strip():
                _GEMINI_PREFERRED_MODEL = candidate
                diagnostics.log_event("GEMINI_REPAIR", "Gemini chat repaired", model=candidate)
                return {"ok": True, "model": candidate, "reason": ""}
        except HTTPException as exc:
            last_reason = exc.detail
            if exc.status_code in (429, 503):
                _GEMINI_CHAT_COOLDOWN[candidate] = time.monotonic() + (180 if exc.status_code == 429 else 90)
            diagnostics.log_event("GEMINI_REPAIR", "Gemini chat probe failed", level="WARNING", model=candidate, status=exc.status_code)
            continue
        except (KeyError, IndexError, TypeError):
            last_reason = "Réponse vide de Gemini."
            continue
    return {"ok": False, "model": "", "reason": last_reason}


def online_chat(provider, prompt, schema):
    global _GEMINI_PREFERRED_MODEL
    url, key_name, model_setting, default_model = CHAT_PROVIDERS[provider]
    key = (credentials.gemini_key() if provider == "gemini"
           else credentials.groq_key() if provider == "groq"
           else os.getenv(key_name, "").strip())
    if not key:
        raise HTTPException(503, "Clé API du fournisseur non configurée sur le serveur.")

    user_content = prompt
    if schema:
        user_content += (
            "\nRetourne uniquement un objet JSON respectant ce schéma : "
            + json.dumps(schema, ensure_ascii=False)
        )

    if provider == "gemini":
        primary = _GEMINI_PREFERRED_MODEL or os.getenv(model_setting) or default_model
        all_candidates = list(dict.fromkeys([primary, *_GEMINI_CHAT_FALLBACKS]))
        now = time.monotonic()
        candidates = [m for m in all_candidates if _GEMINI_CHAT_COOLDOWN.get(m, 0) <= now] or all_candidates
    else:
        candidates = [os.getenv(model_setting) or default_model]

    last_exc = None
    for chosen_model in candidates:
        payload = {
            "model": chosen_model,
            "messages": [{"role": "user", "content": user_content}],
            "temperature": 0.15, "max_tokens": 1400 if schema else 900,
        }
        if schema:
            payload["response_format"] = {"type": "json_object"}
        try:
            result = call(url, payload, key, timeout=40)
            answer = result["choices"][0]["message"]["content"]
            if isinstance(answer, str) and answer.strip():
                if provider == "gemini":
                    _GEMINI_PREFERRED_MODEL = chosen_model
                return answer.strip()
            last_exc = HTTPException(502, "Réponse vide ou invalide du fournisseur.")
        except HTTPException as exc:
            last_exc = exc
            if provider == "gemini" and exc.status_code in (429, 502, 503):
                _GEMINI_CHAT_COOLDOWN[chosen_model] = time.monotonic() + (180 if exc.status_code == 429 else 90)
                diagnostics.log_event("GEMINI_FALLBACK", "Gemini chat model unavailable, trying next", level="WARNING", model=chosen_model, status=exc.status_code)
                continue
            raise
        except (KeyError, IndexError, TypeError):
            last_exc = HTTPException(502, "Réponse vide ou invalide du fournisseur.")
            if provider == "gemini":
                continue
            break

    if last_exc is not None:
        raise last_exc
    raise HTTPException(502, "Réponse vide ou invalide du fournisseur.")


def _ollama_payload(name, prompt, schema=None, *, stream=False):
    fast = fast_mode.get()
    ctx = 4096 if (fast or len(prompt) < 10000) else 8192
    predict = max_tokens.get() or (900 if schema else (360 if fast else 560))
    options = {
        "num_ctx": ctx,
        "num_predict": predict,
        "temperature": 0.45 if fast else 0.15,
        "repeat_penalty": 1.18 if fast else 1.08,
    }
    if not fast:
        options["seed"] = 23
    payload = {
        "model": name,
        "prompt": prompt,
        "stream": stream,
        "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "20m"),
        "options": options,
    }
    if os.getenv("OLLAMA_THINK", "").strip() != "1":
        payload["think"] = False
    if schema:
        payload["format"] = schema
    return payload


def _default_local_model():
    configured = os.getenv("OLLAMA_MODEL", "").strip()
    if configured:
        return configured
    available = tags()
    for preferred in ("qwen2.5:1.5b", "llama3.2:1b", "gemma3:4b", "llama3.2:3b", "qwen3:8b"):
        if preferred in available:
            return preferred
    return "llama3.2:3b"


def _resolve_ollama():
    remote_url = os.getenv("PROFESSEUR_REMOTE_OLLAMA", "") if remote_consent.get() else ""
    if remote_consent.get() and not remote_url:
        raise HTTPException(503, "Service distant non configuré")
    if remote_url:
        url = urlsplit(remote_url)
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise HTTPException(503, "Le service distant exige une URL HTTPS administrée")
        name = os.getenv("PROFESSEUR_REMOTE_MODEL", "")
        if not name:
            raise HTTPException(503, "Modèle distant non configuré")
        return remote_url, name, os.getenv("PROFESSEUR_REMOTE_TOKEN")
    name = model_choice.get() or _default_local_model()
    if not local_model(name):
        raise HTTPException(422, "Choisissez un modèle Ollama local")
    if not installed(name):
        raise HTTPException(503, "Le modèle sélectionné doit être installé dans Ollama")
    return endpoint("generate"), name, None


def generate(prompt, schema=None):
    provider = remote_provider.get()
    if remote_consent.get() and provider in CHAT_PROVIDERS:
        return online_chat(provider, prompt, schema)
    remote_url, name, token = _resolve_ollama()
    payload = _ollama_payload(name, prompt, schema, stream=False)
    answer = call(remote_url, payload, token).get("response")
    if not isinstance(answer, str) or not answer.strip():
        raise HTTPException(502, "Réponse vide ou invalide du modèle")
    return answer.strip()


def stream_generate(prompt):
    provider = remote_provider.get()
    if remote_consent.get() and provider in CHAT_PROVIDERS:
        reply = online_chat(provider, prompt, None)
        return iter((reply,))
    remote_url, name, token = _resolve_ollama()
    payload = _ollama_payload(name, prompt, None, stream=True)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(payload, allow_nan=False).encode()

    def _iterate():
        try:
            request = urllib.request.Request(remote_url, data, headers)
            emitted = False
            with opener.open(request, timeout=120) as response:
                for raw_line in response:
                    if not raw_line.strip():
                        continue
                    packet = json.loads(raw_line)
                    piece = packet.get("response", "")
                    if piece:
                        emitted = True
                        yield piece
                    if packet.get("done"):
                        break
            if not emitted:
                raise HTTPException(502, "Réponse vide ou invalide du modèle")
        except HTTPException:
            raise
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise HTTPException(429, "Quota ou limite du service atteint. Réessayez plus tard ou utilisez Ollama.") from exc
            if exc.code in (401, 403):
                raise HTTPException(503, "Accès refusé par le service IA. Vérifiez la configuration et les droits de la clé API.") from exc
            raise HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.") from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.") from exc

    return _iterate()


def stream_chat(messages, fallback_prompt=""):
    provider = remote_provider.get()
    if remote_consent.get() and provider in CHAT_PROVIDERS:
        reply = online_chat(provider, fallback_prompt or messages[-1]["content"], None)
        return iter((reply,))
    if remote_consent.get() and os.getenv("PROFESSEUR_REMOTE_OLLAMA", ""):
        return stream_generate(fallback_prompt or messages[-1]["content"])
    _, name, _ = _resolve_ollama()
    chat_url = endpoint("chat")
    fast = fast_mode.get()
    payload = {
        "model": name,
        "messages": messages,
        "stream": True,
        "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "20m"),
        "options": {
            "num_ctx": 4096,
            "num_predict": max_tokens.get() or (420 if fast else 1000),
            "temperature": 0.45 if fast else 0.15,
            "repeat_penalty": 1.15,
        },
    }
    if os.getenv("OLLAMA_THINK", "").strip() != "1":
        payload["think"] = False
    headers = {"Content-Type": "application/json"}
    data = json.dumps(payload, allow_nan=False).encode()

    def _iterate():
        try:
            request = urllib.request.Request(chat_url, data, headers)
            emitted = False
            with opener.open(request, timeout=120) as response:
                for raw_line in response:
                    if not raw_line.strip():
                        continue
                    packet = json.loads(raw_line)
                    piece = (packet.get("message") or {}).get("content", "")
                    if piece:
                        emitted = True
                        yield piece
                    if packet.get("done"):
                        break
            if not emitted:
                raise HTTPException(502, "Réponse vide ou invalide du modèle")
        except HTTPException:
            raise
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise HTTPException(429, "Quota ou limite du service atteint. Réessayez plus tard ou utilisez Ollama.") from exc
            if exc.code in (401, 403):
                raise HTTPException(503, "Accès refusé par le service IA. Vérifiez la configuration et les droits de la clé API.") from exc
            raise HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.") from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(503, "Service IA indisponible. Vérifiez le serveur et le modèle configuré.") from exc

    return _iterate()


def tags():
    return [row["name"] for row in call(endpoint("tags"), timeout=5).get("models", [])
            if local_model(row["name"]) and not row.get("remote_host") and not row.get("remote_model")]


def installed(name):
    final_component = name.rsplit("/", 1)[-1]
    tag = name if ":" in final_component else name + ":latest"
    return tag in tags()

def embed(inputs, name):
    if not local_model(name) or not installed(name):
        raise HTTPException(503, "Le modèle d’indexation doit être installé localement")
    vectors = call(endpoint("embed"), {"model": name, "input": inputs}).get("embeddings")
    if not isinstance(vectors, list) or len(vectors) != len(inputs):
        raise HTTPException(502, "Index vectoriel invalide")
    normalized = []
    for vector in vectors:
        if not isinstance(vector, list) or not vector or any(not isinstance(n, (float, int)) for n in vector):
            raise HTTPException(502, "Index vectoriel invalide")
        norm = math.hypot(*vector)
        if not math.isfinite(norm) or not norm:
            raise HTTPException(502, "Index vectoriel invalide")
        normalized.append([n / norm for n in vector])
    return normalized

