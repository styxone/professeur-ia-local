"""Windows DPAPI storage scoped to the current user and study profile."""
import ctypes
import json
import os
import tempfile
from ctypes import wintypes
from pathlib import Path

from . import study_store


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def protect(data, decrypt=False):
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    operation.argtypes = [ctypes.POINTER(Blob), wintypes.LPCWSTR, ctypes.c_void_p,
                          ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    operation.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source, output = Blob(len(data), buffer), Blob()
    try:
        if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
            raise ctypes.WinError(ctypes.get_last_error())
        return ctypes.string_at(output.data, output.size)
    finally:
        ctypes.memset(buffer, 0, len(data))
        if output.data:
            ctypes.memset(output.data, 0, output.size)
            kernel.LocalFree(output.data)


def key_file():
    base = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData/Local"))
    return base / "ProfesseurIA" / "credentials" / ((study_store.profile.get() or "main") + ".dpapi")


def groq_key_file():
    return key_file().with_suffix(".groq.dpapi")


def servicenow_config_file():
    return key_file().with_suffix(".servicenow.dpapi")


def novasavo_config_file():
    return key_file().with_suffix(".novasavo.dpapi")


def openai_key_file():
    return key_file().with_suffix(".openai.dpapi")


def elevenlabs_key_file():
    return key_file().with_suffix(".elevenlabs.dpapi")


def deepseek_key_file():
    return key_file().with_suffix(".deepseek.dpapi")


def qwen_key_file():
    return key_file().with_suffix(".qwen.dpapi")


def _provider_file(provider: str) -> Path:
    mapping = {
        "gemini": key_file,
        "groq": groq_key_file,
        "deepseek": deepseek_key_file,
        "qwen": qwen_key_file,
    }
    if provider not in mapping:
        raise ValueError(f"Fournisseur non pris en charge : {provider}")
    return mapping[provider]()


def save_named_provider_key(provider: str, secret: str) -> None:
    clean = (secret or "").strip()
    if len(clean) < 8 or len(clean) > 2048 or any(ch in clean for ch in ("\r", "\n")):
        raise ValueError("Format de clé API invalide.")
    target = _provider_file(provider)
    target.parent.mkdir(parents=True, exist_ok=True)
    blob = protect(clean.encode("utf-8"), decrypt=False)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_bytes(blob)
    tmp.replace(target)


def load_named_provider_key(provider: str) -> str:
    env_map = {
        "gemini": "GEMINI_API_KEY",
        "groq": "GROQ_API_KEY",
        "deepseek": "DEEPSEEK_API_KEY",
        "qwen": "QWEN_API_KEY",
    }
    try:
        target = _provider_file(provider)
        if target.is_file():
            raw = protect(target.read_bytes(), decrypt=True).decode("utf-8").strip()
            if raw:
                return raw
    except Exception:
        pass
    return os.getenv(env_map.get(provider, ""), "").strip()


def has_named_provider_key(provider: str) -> bool:
    return bool(load_named_provider_key(provider))


def delete_named_provider_key(provider: str) -> bool:
    target = _provider_file(provider)
    if target.is_file():
        target.unlink()
        return True
    return False


def gemini_key():
    if os.name == "nt":
        path = key_file()
        try:
            return protect(path.read_bytes(), decrypt=True).decode("utf-8")
        except (OSError, ValueError):
            pass
    # The legacy server-level key belongs to the main profile only.
    return "" if study_store.profile.get() else os.getenv("GEMINI_API_KEY", "").strip()


def groq_key():
    if os.name == "nt":
        path = groq_key_file()
        try:
            return protect(path.read_bytes(), decrypt=True).decode("utf-8")
        except (OSError, ValueError):
            pass
    return "" if study_store.profile.get() else os.getenv("GROQ_API_KEY", "").strip()


def openai_key():
    if os.name == "nt":
        path = openai_key_file()
        try:
            return protect(path.read_bytes(), decrypt=True).decode("utf-8")
        except (OSError, ValueError):
            pass
    return "" if study_store.profile.get() else os.getenv("OPENAI_API_KEY", "").strip()


def elevenlabs_key():
    if os.name == "nt":
        path = elevenlabs_key_file()
        try:
            return protect(path.read_bytes(), decrypt=True).decode("utf-8")
        except (OSError, ValueError):
            pass
    return "" if study_store.profile.get() else os.getenv("ELEVENLABS_API_KEY", "").strip()


def save_provider_key(target, key):
    if os.name != "nt":
        raise OSError("Windows DPAPI is unavailable")
    target.parent.mkdir(parents=True, exist_ok=True)
    encrypted = protect(key.encode("utf-8"))
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as output:
            temporary = Path(output.name)
            output.write(encrypted)
        temporary.replace(target)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def save_gemini_key(key):
    save_provider_key(key_file(), key)


def save_groq_key(key):
    save_provider_key(groq_key_file(), key)


def save_openai_key(key):
    save_provider_key(openai_key_file(), key)


def save_elevenlabs_key(key):
    save_provider_key(elevenlabs_key_file(), key)


def servicenow_config():
    if os.name == "nt":
        path = servicenow_config_file()
        try:
            raw = protect(path.read_bytes(), decrypt=True).decode("utf-8")
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and parsed.get("instance") and parsed.get("secret"):
                return parsed
        except (OSError, ValueError, TypeError):
            pass
    return None


def save_servicenow_config(instance, auth_mode, username, secret):
    payload = json.dumps({
        "instance": instance,
        "auth_mode": auth_mode,
        "username": username,
        "secret": secret,
    }, ensure_ascii=False)
    save_provider_key(servicenow_config_file(), payload)


def clear_servicenow_config():
    if os.name == "nt":
        try:
            servicenow_config_file().unlink(missing_ok=True)
        except OSError:
            pass


def novasavo_config():
    if os.name == "nt":
        path = novasavo_config_file()
        try:
            raw = protect(path.read_bytes(), decrypt=True).decode("utf-8")
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and parsed.get("email") and parsed.get("password"):
                return parsed
        except (OSError, ValueError, TypeError):
            pass
    return None


def save_novasavo_config(email, password):
    payload = json.dumps({"email": email, "password": password}, ensure_ascii=False)
    save_provider_key(novasavo_config_file(), payload)


def clear_novasavo_config():
    if os.name == "nt":
        try:
            novasavo_config_file().unlink(missing_ok=True)
        except OSError:
            pass
