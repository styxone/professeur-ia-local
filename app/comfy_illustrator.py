"""Client of the local ComfyUI server that draws Agent 3's pictures (SDXL-Lightning, 4 steps).

- Loopback only (127.0.0.1:8188 by default); nothing leaves the computer.
- Finished pictures are kept on disk, one file per written scene and settings.
- Scenes, passages and scheduling live in app.lesson_images; pictures never hold a fact:
  names, numbers and arrows stay in the board's verified labels.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import diagnostics, resource_manager, storage

DEFAULT_COMFYUI_URL = "http://127.0.0.1:8188"
DEFAULT_CHECKPOINT = "sdxl_lightning_4step.safetensors"
DEFAULT_STEPS = 4
DEFAULT_CFG = 1.0
DEFAULT_SAMPLER = "euler"
DEFAULT_SCHEDULER = "sgm_uniform"
DEFAULT_WIDTH = 1024  # SDXL's own size: at 768x432 hands and devices came out deformed
DEFAULT_HEIGHT = 576
BRIEF_SCHEMA_VERSION = "a3-comfy-v2"

NEGATIVE_PROMPT = (
    "text, words, letters, typography, watermark, logo, signature, labels, numbers, "
    "caption, diagram text, blurry, low quality, distorted, ugly, deformed"
)
_AVAIL_LOCK = threading.Lock()
_AVAIL_CACHE: tuple[float, bool] = (0.0, False)


def comfyui_url() -> str:
    raw = (os.getenv("PROFESSEUR_COMFYUI_URL") or DEFAULT_COMFYUI_URL).strip().rstrip("/")
    # Enforce loopback-only safety
    return raw if re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):\d{2,5}", raw) else DEFAULT_COMFYUI_URL


def comfyui_config() -> dict:
    ckpt = (os.getenv("PROFESSEUR_COMFYUI_CHECKPOINT") or DEFAULT_CHECKPOINT).strip() or DEFAULT_CHECKPOINT
    steps = max(1, min(16, int(os.getenv("PROFESSEUR_COMFYUI_STEPS") or DEFAULT_STEPS)))
    size = (os.getenv("PROFESSEUR_COMFYUI_SIZE") or f"{DEFAULT_WIDTH}x{DEFAULT_HEIGHT}").lower()
    m = re.fullmatch(r"(\d{3,4})x(\d{3,4})", size)
    w, h = (int(m.group(1)), int(m.group(2))) if m else (DEFAULT_WIDTH, DEFAULT_HEIGHT)
    w = max(256, min(1024, (w // 8) * 8))
    h = max(256, min(1024, (h // 8) * 8))
    return {"url": comfyui_url(), "ckpt": ckpt, "steps": steps, "width": w, "height": h}


def cache_dir() -> Path:
    path = storage.DB_PATH.parent / "generated_images"
    path.mkdir(parents=True, exist_ok=True)
    return path


def is_comfyui_available(force: bool = False) -> bool:
    """Fast loopback health check (< 0.4s) cached for 10 seconds so P0 never stalls."""
    global _AVAIL_CACHE
    now = time.monotonic()
    with _AVAIL_LOCK:
        ts, val = _AVAIL_CACHE
        if not force and (now - ts) < 10.0:
            return val
    ok = False
    try:
        req = urllib.request.Request(f"{comfyui_url()}/system_stats", method="GET")
        with urllib.request.urlopen(req, timeout=0.45) as resp:
            ok = resp.status == 200
    except Exception:
        ok = False
    with _AVAIL_LOCK:
        _AVAIL_CACHE = (now, ok)
    return ok


def _post(path: str, payload: dict | None = None, timeout: float = 10) -> bool:
    try:
        req = urllib.request.Request(
            f"{comfyui_url()}{path}",
            data=json.dumps(payload or {}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def interrupt() -> bool:
    """Stop the picture being drawn."""
    return _post("/interrupt", timeout=2)


def holds_vram() -> bool:
    """True when ComfyUI keeps a model on the graphics card."""
    try:
        device = _comfy_api_json("/system_stats", timeout=1)["devices"][0]
        return float(device.get("torch_vram_total") or 0) > 600 * 1024 * 1024
    except Exception:
        return False


def free_comfyui_vram(*, keep_in_ram: bool = False, wait_s: float = 0) -> bool:
    """Give the video memory back to Ollama. keep_in_ram: the next picture starts sooner."""
    ok = _post("/free", {"unload_models": True, "free_memory": not keep_in_ram})
    deadline = time.monotonic() + wait_s
    while ok and time.monotonic() < deadline and holds_vram():
        time.sleep(0.1)
    return ok


def cache_key(brief: str, cfg: dict | None = None) -> str:
    c = cfg or comfyui_config()
    material = json.dumps(
        {
            "v": BRIEF_SCHEMA_VERSION,
            "ckpt": c["ckpt"],
            "steps": c["steps"],
            "w": c["width"],
            "h": c["height"],
            "brief": re.sub(r"\s+", " ", (brief or "").strip()),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:24]


def lookup_cached(brief: str) -> dict | None:
    """The finished picture of a scene, from the disk. Never calls ComfyUI."""
    c = comfyui_config()
    fname = f"{cache_key(brief, c)}.png"
    target = cache_dir() / fname
    if not target.is_file() or target.stat().st_size <= 1024:
        return None
    return _picture(fname, brief, c, cached=True)


def _picture(fname: str, brief: str, c: dict, **extra) -> dict:
    return {"image_id": fname, "image_url": f"/study/images/{fname}",
            "image_engine": f"ComfyUI · {c['ckpt']} ({c['steps']}-step local)", "image_format": "png",
            "brief": brief, "width": c["width"], "height": c["height"], **extra}


def _build_workflow(ckpt: str, prompt: str, steps: int, width: int, height: int, seed: int) -> dict:
    return {
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "seed": seed,
                "steps": steps,
                "cfg": DEFAULT_CFG,
                "sampler_name": DEFAULT_SAMPLER,
                "scheduler": DEFAULT_SCHEDULER,
                "denoise": 1.0,
                "model": ["4", 0],
                "positive": ["6", 0],
                "negative": ["7", 0],
                "latent_image": ["5", 0],
            },
        },
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEGATIVE_PROMPT, "clip": ["4", 1]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "PreviewImage", "inputs": {"images": ["8", 0]}},
    }


def _comfy_api_json(path: str, payload: dict | None = None, timeout: int = 30) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        f"{comfyui_url()}{path}",
        data=data,
        headers={"Content-Type": "application/json"} if data else {},
        method="POST" if data else "GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _comfy_fetch_image(filename: str, subfolder: str = "", folder_type: str = "output") -> bytes:
    from urllib.parse import urlencode
    qs = urlencode({"filename": filename, "subfolder": subfolder, "type": folder_type})
    with urllib.request.urlopen(f"{comfyui_url()}/view?{qs}", timeout=20) as resp:
        return resp.read()


def render_brief(brief: str, *, release_vram_after: bool = False, timeout_s: int = 180) -> dict | None:
    """Draw one written scene (or return it from the cache)."""
    c = comfyui_config()
    cached = lookup_cached(brief)
    if cached:
        return cached

    # Coordinate GPU VRAM with Ollama via ResourceManager (never starve P0!)
    rm = resource_manager.get_resource_manager()
    try:
        rm.unload_idle_models(keep=set())
    except Exception:
        pass

    digest = cache_key(brief, c)
    seed = int(digest[:8], 16) % (2**31 - 1)
    wf = _build_workflow(c["ckpt"], brief, c["steps"], c["width"], c["height"], seed)

    t0 = time.perf_counter()
    try:
        res = _comfy_api_json("/prompt", {"prompt": wf}, timeout=15)
        pid = res["prompt_id"]
        img_info = None
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            hist = _comfy_api_json(f"/history/{pid}", timeout=10)
            if pid in hist:
                status = hist[pid].get("status") or {}
                if status.get("status_str") == "error":
                    diagnostics.log_event("AGENT3_COMFY", "ComfyUI job error", level="WARNING", digest=digest)
                    return None
                for node_out in (hist[pid].get("outputs") or {}).values():
                    if node_out.get("images"):
                        img_info = node_out["images"][0]
                        break
                break
            time.sleep(0.3)
        if not img_info:
            return None

        png_bytes = _comfy_fetch_image(
            img_info["filename"],
            img_info.get("subfolder", ""),
            img_info.get("type", "output"),
        )
        if len(png_bytes) < 1024:
            return None

        fname = f"{digest}.png"
        partial = cache_dir() / f"{digest}.part"
        partial.write_bytes(png_bytes)
        partial.replace(cache_dir() / fname)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        diagnostics.log_event(
            "AGENT3_COMFY",
            "Image rendered and cached",
            digest=digest,
            ms=elapsed_ms,
            bytes=len(png_bytes),
        )
        return _picture(fname, brief, c, cached=False, elapsed_ms=elapsed_ms)
    except Exception as exc:
        diagnostics.log_event("AGENT3_COMFY", "ComfyUI render failed", level="WARNING", error=type(exc).__name__)
        return None
    finally:
        if release_vram_after:
            free_comfyui_vram()
