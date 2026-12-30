"""Contextual educational image generation with multi-engine fallback, strict SVG sanitization, and local disk caching."""
import base64
import hashlib
import html
import json
import os
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from . import credentials, diagnostics, model, storage

IMAGE_ID_PATTERN = re.compile(r"^[0-9a-f]{24}\.(?:svg|png|jpg|webp)$")
MAX_CACHED_IMAGES = 140
_GEMINI_RASTER_COOLDOWN_UNTIL = 0.0

SAFE_SVG_TAGS = {
    "svg", "defs", "lineargradient", "radialgradient", "stop",
    "filter", "fegaussianblur", "fedropshadow", "femerge", "femergenode",
    "feoffset", "feblend", "fecolormatrix", "feflood", "fecomposite",
    "clippath", "mask", "pattern", "marker",
    "g", "rect", "circle", "ellipse", "line", "polyline", "polygon",
    "path", "text", "tspan", "title", "desc",
}
SAFE_SVG_ATTRS = {
    "xmlns", "viewbox", "width", "height", "x", "y", "x1", "y1", "x2", "y2",
    "cx", "cy", "r", "rx", "ry", "d", "points", "transform", "fill", "stroke",
    "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-dasharray",
    "stroke-dashoffset", "stroke-opacity", "fill-opacity", "opacity",
    "font-family", "font-size", "font-weight", "font-style", "text-anchor",
    "dominant-baseline", "letter-spacing", "dx", "dy", "id", "class",
    "offset", "stop-color", "stop-opacity", "gradientunits", "gradienttransform",
    "stddeviation", "in", "in2", "result", "mode", "type", "values", "operator",
    "flood-color", "flood-opacity", "filter", "clip-path", "mask",
    "marker-end", "marker-start", "marker-mid", "markerwidth", "markerheight",
    "refx", "refy", "orient", "markerunits", "preserveaspectratio",
    "patternunits", "filterunits", "color-interpolation-filters",
    "role", "aria-label", "aria-hidden",
}
UNSAFE_VALUE = re.compile(r"(?:javascript:|vbscript:|data:|https?:|expression\s*\(|@import|url\(\s*['\"]?\s*(?!#))", re.IGNORECASE)


def cache_dir() -> Path:
    path = storage.DB_PATH.parent / "generated_images"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _prune_cache(directory: Path) -> None:
    try:
        files = sorted(
            (p for p in directory.iterdir() if p.is_file() and IMAGE_ID_PATTERN.fullmatch(p.name)),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in files[MAX_CACHED_IMAGES:]:
            old.unlink(missing_ok=True)
    except OSError:
        pass


def get_cached_image(image_id: str) -> tuple[bytes, str] | None:
    if not IMAGE_ID_PATTERN.fullmatch(image_id or ""):
        return None
    path = cache_dir() / image_id
    if not path.is_file():
        return None
    mime = {
        ".svg": "image/svg+xml; charset=utf-8",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".webp": "image/webp",
    }.get(path.suffix.lower(), "application/octet-stream")
    return path.read_bytes(), mime


def _save_image(digest: str, ext: str, data: bytes) -> str:
    directory = cache_dir()
    image_id = f"{digest[:24]}.{ext}"
    target = directory / image_id
    target.write_bytes(data)
    _prune_cache(directory)
    return image_id


def _strip_ns(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def sanitize_svg(raw_text: str) -> str:
    """Strictly sanitize an SVG document: allowlist tags/attrs, strip scripts/events/external refs."""
    if not raw_text:
        return ""
    start = raw_text.find("<svg")
    end = raw_text.rfind("</svg>")
    if start == -1 or end == -1 or end <= start:
        return ""
    snippet = raw_text[start:end + 6]
    # Remove XML comments and processing instructions
    snippet = re.sub(r"<!--.*?-->", "", snippet, flags=re.DOTALL)
    snippet = re.sub(r"<\?.*?\?>", "", snippet, flags=re.DOTALL)
    # Fix bare ampersands that LLMs sometimes emit in French labels (e.g. "Intune & Entra")
    snippet = re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", snippet)
    try:
        ET.register_namespace("", "http://www.w3.org/2000/svg")
        root = ET.fromstring(snippet)
    except ET.ParseError:
        return ""
    if _strip_ns(root.tag).lower() != "svg":
        return ""

    def clean_element(el: ET.Element) -> ET.Element | None:
        local = _strip_ns(el.tag)
        if local.lower() not in SAFE_SVG_TAGS:
            return None
        new_el = ET.Element(local)
        new_el.text = el.text
        new_el.tail = el.tail
        for attr_name, attr_val in list(el.attrib.items()):
            a_local = _strip_ns(attr_name)
            a_low = a_local.lower()
            if a_low.startswith("on") or a_low not in SAFE_SVG_ATTRS:
                continue
            val = str(attr_val or "").strip()
            if UNSAFE_VALUE.search(val):
                continue
            new_el.set(a_local, val)
        for child in list(el):
            cleaned = clean_element(child)
            if cleaned is not None:
                new_el.append(cleaned)
        return new_el

    cleaned_root = clean_element(root)
    if cleaned_root is None:
        return ""
    cleaned_root.set("xmlns", "http://www.w3.org/2000/svg")
    if not cleaned_root.get("viewBox"):
        cleaned_root.set("viewBox", "0 0 1280 720")
    cleaned_root.set("width", "1280")
    cleaned_root.set("height", "720")
    # Ensure it actually has graphical primitives (not empty)
    primitives = sum(
        1 for el in cleaned_root.iter()
        if _strip_ns(el.tag).lower() in {"rect", "circle", "ellipse", "path", "polygon", "line", "polyline"}
    )
    if primitives < 4:
        return ""
    return ET.tostring(cleaned_root, encoding="unicode")


def extract_interactive_items(
    title: str,
    context_text: str,
    items: list[dict] | None,
    language: str = "fr",
    max_items: int = 4,
) -> list[dict]:
    """Guarantee 2..4 distinct, concise, titled interactive items for every generated illustration."""
    cleaned: list[dict] = []
    seen_labels: set[str] = set()
    for raw in (items or []):
        lbl = re.sub(r"\s+", " ", str(raw.get("label") or "")).strip()[:64]
        det = re.sub(r"\s+", " ", str(raw.get("detail") or "")).strip()[:190]
        if not lbl and not det:
            continue
        key = lbl.casefold()
        if key and key in seen_labels:
            continue
        if key:
            seen_labels.add(key)
        cleaned.append({"label": lbl or det[:42], "detail": det or lbl})
        if len(cleaned) >= max_items:
            break
    if len(cleaned) >= 2:
        return cleaned

    # Extract distinct key ideas from context_text (headings, bullets, colon definitions, or sentences)
    text = str(context_text or "").strip()
    candidates: list[tuple[str, str]] = []
    for line in text.splitlines():
        ln = re.sub(r"^[\s•\-\*\d.)]+", "", line).strip()
        if len(ln) < 18:
            continue
        if ":" in ln and 4 <= ln.index(":") <= 58:
            head, rest = ln.split(":", 1)
            head, rest = head.strip(), rest.strip()
            if len(head) >= 3 and len(rest) >= 12:
                candidates.append((head[:56], rest[:180]))
                continue
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", ln) if len(s.strip()) >= 22]
        for s in sentences:
            words = [w for w in re.findall(r"[A-Za-zÀ-ÿ0-9_-]{3,}", s) if len(w) >= 4]
            short_lbl = " ".join(s.split()[:5]).rstrip(".,;:")
            if len(short_lbl) < 6 and words:
                short_lbl = " ".join(words[:3])
            candidates.append((short_lbl[:52], s[:180]))

    for lbl, det in candidates:
        key = lbl.casefold()
        if key in seen_labels or any(det[:40].casefold() in (c["detail"] or "").casefold() for c in cleaned):
            continue
        seen_labels.add(key)
        cleaned.append({"label": lbl, "detail": det})
        if len(cleaned) >= max_items:
            break

    if not cleaned:
        safe_title = (title or ("Illustration du cours" if language == "fr" else "Course Illustration")).strip()[:58]
        cleaned.append({"label": safe_title, "detail": (text or safe_title)[:180]})
    return cleaned[:max_items]


def _svg_prompt(title: str, context_text: str, question: str, items: list[dict] | None, language: str) -> str:
    lang_name = "français" if language == "fr" else "English"
    structured_items = extract_interactive_items(title, context_text, items, language, max_items=4)
    bullet_lines = "\nKey interactive zones to illustrate (MUST each be a distinct clickable zone <g id=\"zone-N\">):\n" + "\n".join(
        f"- zone-{i}: {item.get('label', '')} — {item.get('detail', '')}"
        for i, item in enumerate(structured_items, 1)
    )
    return (
        f"You are an expert studio visual designer and educational illustrator for an AI professor app.\n"
        f"Design a breathtaking, ultra-clean 1280x720 SVG editorial illustration in {lang_name} that visually teaches the concept below.\n\n"
        f"Title: {title[:140]}\n"
        f"Learner request: {question[:240]}\n"
        f"Course excerpt:\n{context_text[:1500]}\n"
        f"{bullet_lines}\n\n"
        "DESIGN & TECHNICAL RULES (STRICT):\n"
        "1. Output ONLY raw <svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 1280 720\" width=\"1280\" height=\"720\">...</svg> with zero markdown fences or commentary.\n"
        "2. Visual palette: deep midnight slate background (#0a1020 to #111c38 radial/linear gradient), subtle blueprint grid or soft ambient glow orbs, crisp luminous accents (sky cyan #38bdf8, indigo #818cf8, emerald #34d399, warm amber #fbbf24).\n"
        "3. INTERACTIVE ZONE STRUCTURE (CRITICAL): Wrap EACH of the numbered key zones above inside its own <g id=\"zone-1\">, <g id=\"zone-2\">, ... group containing a crisp non-overlapping outer <rect> card (with generous spacing between cards), a numbered badge (1, 2, 3...), recognizable vector artwork (laptops, cloud hubs, shields, databases, gears, charts, architecture layers, directional labeled flow arrows), and clear concise text.\n"
        "4. Layout discipline: top header bar (y=36..106), spacious main visual composition (y=130..595) with generous padding and NO overlapping text or clipped labels, and a clean bottom takeaway/workflow ribbon (y=620..682).\n"
        f"5. ALL visible labels must be concise, crisp, properly spelled in {lang_name}, using font-family=\"system-ui, -apple-system, Segoe UI, sans-serif\" and high contrast (#f8fafc / #cbd5e1).\n"
        "6. NEVER use <script>, <foreignObject>, <style>, <image>, <a>, external URLs, or event attributes (onclick/onload). Use inline fill/stroke/font attributes only. Always escape '&' as '&amp;'."
    )


def _call_gemini_svg(prompt: str) -> tuple[str, str]:
    key = credentials.gemini_key()
    if not key:
        return "", ""
    models_to_try = [
        ("gemini-2.5-flash", 1024, 8192, 32),
        ("gemini-3.1-flash-lite", 0, 6144, 24),
        ("gemini-2.5-flash-lite", 0, 6144, 24),
    ]
    for model_name, think_budget, max_out, timeout in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        gen_cfg: dict = {"temperature": 0.35, "maxOutputTokens": max_out}
        if think_budget > 0 and "2.5" in model_name:
            gen_cfg["thinkingConfig"] = {"thinkingBudget": think_budget}
        elif "2.5" in model_name:
            gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}
        body = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": gen_cfg,
        }).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": key,
                "User-Agent": "ProfesseurIA-local/1.0",
            },
        )
        t0 = time.perf_counter()
        try:
            with model.opener.open(req, timeout=timeout) as resp:
                payload = json.loads(resp.read(8_000_000).decode("utf-8"))
            parts = payload.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            raw = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            svg = sanitize_svg(raw)
            if svg:
                ms = int((time.perf_counter() - t0) * 1000)
                diagnostics.log_event("IMAGE_GEN", f"SVG OK via {model_name}", ms=ms, bytes=len(svg))
                return svg, f"Gemini Studio ({model_name})"
        except urllib.error.HTTPError as exc:
            diagnostics.log_event("IMAGE_GEN", f"Gemini SVG {model_name} HTTP {exc.code}", level="WARNING")
            if exc.code in (401, 403):
                break
        except Exception as exc:
            diagnostics.log_event("IMAGE_GEN", f"Gemini SVG {model_name} failed: {type(exc).__name__}", level="WARNING")
    return "", ""


def _call_groq_svg(prompt: str) -> tuple[str, str]:
    key = credentials.groq_key()
    if not key:
        return "", ""
    url, _, model_setting, default_model = model.CHAT_PROVIDERS["groq"]
    payload = {
        "model": os.getenv(model_setting) or default_model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        "max_tokens": 5500,
    }
    try:
        res = model.call(url, payload, key, timeout=28)
        raw = res["choices"][0]["message"]["content"]
        svg = sanitize_svg(raw)
        if svg:
            return svg, "Groq Studio SVG"
    except Exception as exc:
        diagnostics.log_event("IMAGE_GEN", f"Groq SVG failed: {type(exc).__name__}", level="WARNING")
    return "", ""


def _call_openai_raster(title: str, context_text: str, language: str) -> tuple[bytes, str, str] | None:
    key = credentials.openai_key()
    if not key:
        return None
    lang_name = "French" if language == "fr" else "English"
    prompt = (
        f"Clean, modern educational editorial illustration explaining: {title}. "
        f"Context: {context_text[:450]}. "
        f"Rich isometric vector-style educational artwork on dark midnight navy background with glowing cyan, indigo and emerald highlights, "
        f"minimal crisp {lang_name} labels if any, crystal clear composition, high visual clarity."
    )
    payload = {
        "model": os.getenv("PROFESSEUR_OPENAI_IMAGE_MODEL", "gpt-image-1"),
        "prompt": prompt[:1500],
        "size": "1536x1024",
        "quality": "medium",
    }
    try:
        res = model.call("https://api.openai.com/v1/images/generations", payload, key, timeout=45)
        b64 = res["data"][0].get("b64_json", "")
        if b64:
            return base64.b64decode(b64), "png", "OpenAI Image"
    except Exception as exc:
        diagnostics.log_event("IMAGE_GEN", f"OpenAI image failed: {type(exc).__name__}", level="WARNING")
    return None


def _call_gemini_raster(title: str, context_text: str, language: str) -> tuple[bytes, str, str] | None:
    global _GEMINI_RASTER_COOLDOWN_UNTIL
    if time.monotonic() < _GEMINI_RASTER_COOLDOWN_UNTIL:
        return None
    key = credentials.gemini_key()
    if not key:
        return None
    lang_name = "French" if language == "fr" else "English"
    prompt = (
        f"Clean, modern educational illustration explaining {title}. Context: {context_text[:420]}. "
        f"Editorial vector infographic style, dark midnight slate palette with glowing cyan and emerald accents, crisp {lang_name} title."
    )
    for model_name in ("gemini-2.5-flash-image", "gemini-3.1-flash-image"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        body = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"]},
        }).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json", "x-goog-api-key": key},
        )
        try:
            with model.opener.open(req, timeout=22) as resp:
                data = json.loads(resp.read(14_000_000).decode("utf-8"))
            for part in data.get("candidates", [{}])[0].get("content", {}).get("parts", []):
                inline = part.get("inlineData") or part.get("inline_data")
                if inline and inline.get("data"):
                    mime = inline.get("mimeType") or inline.get("mime_type") or "image/png"
                    ext = "jpg" if "jpeg" in mime else "webp" if "webp" in mime else "png"
                    return base64.b64decode(inline["data"]), ext, f"Gemini Image ({model_name})"
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                # Free tier reports limit: 0 -> avoid wasting latency for 30 minutes
                _GEMINI_RASTER_COOLDOWN_UNTIL = time.monotonic() + 1800
                diagnostics.log_event("IMAGE_GEN", f"{model_name} quota 429; switching to free Studio SVG", level="INFO")
                break
        except Exception:
            continue
    return None


def _wrap_lines(text: str, max_chars: int, max_lines: int) -> list[str]:
    words = " ".join(str(text or "").split()).split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_chars or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur[:max_chars + 4])
    return lines or [""]


def fallback_editorial_svg(title: str, context_text: str, items: list[dict] | None, language: str = "fr") -> str:
    """Guaranteed offline deterministic studio-grade contextual SVG illustration."""
    safe_title = html.escape((title or ("Illustration du cours" if language == "fr" else "Course illustration"))[:86])
    badge = "ILLUSTRATION CONTEXTUELLE IA" if language == "fr" else "CONTEXTUAL AI ILLUSTRATION"
    cards = list(items or [])[:4]
    if len(cards) < 2:
        sentences = [
            " ".join(s.split())
            for s in re.split(r"(?<=[.!?])\s+", context_text or "")
            if 24 <= len(s.strip()) <= 200
        ][:3]
        cards = [
            {"label": f"{'Point clé' if language == 'fr' else 'Key point'} {i}", "detail": s}
            for i, s in enumerate(sentences, 1)
        ] or [{"label": safe_title[:40], "detail": (context_text or safe_title)[:150]}]

    palettes = [
        ("#38bdf8", "#0c4a6e", "#7dd3fc"),
        ("#818cf8", "#312e81", "#c7d2fe"),
        ("#34d399", "#064e3b", "#a7f3d0"),
        ("#fbbf24", "#78350f", "#fde68a"),
    ]
    n = len(cards)
    card_w = min(360, int((1140 - (n - 1) * 28) / max(1, n)))
    total_w = n * card_w + (n - 1) * 28
    start_x = int((1280 - total_w) / 2)

    card_svg = []
    flow_svg = []
    for idx, item in enumerate(cards):
        accent, tint, soft = palettes[idx % len(palettes)]
        cx = start_x + idx * (card_w + 28)
        cy = 185
        ch = 385
        lbl_lines = _wrap_lines(item.get("label", ""), max(16, int(card_w / 14)), 2)
        det_lines = _wrap_lines(item.get("detail", ""), max(22, int(card_w / 10.5)), 6)
        lbl_y = cy + 128
        det_y = lbl_y + len(lbl_lines) * 28 + 18

        # Simple geometric domain emblem
        emblem_cx = cx + card_w / 2
        emblem_cy = cy + 56
        card_svg.append(
            f'<g id="zone-{idx + 1}">'
            f'<rect x="{cx}" y="{cy}" width="{card_w}" height="{ch}" rx="22" fill="#101b36" fill-opacity="0.92" stroke="{accent}" stroke-opacity="0.55" stroke-width="1.8"/>'
            f'<rect x="{cx}" y="{cy}" width="{card_w}" height="6" rx="3" fill="{accent}"/>'
            f'<circle cx="{emblem_cx:.1f}" cy="{emblem_cy}" r="34" fill="{tint}" fill-opacity="0.7" stroke="{accent}" stroke-width="2"/>'
            f'<text x="{emblem_cx:.1f}" y="{emblem_cy + 9}" text-anchor="middle" fill="{soft}" font-family="system-ui, sans-serif" font-size="24" font-weight="800">{idx + 1}</text>'
            + "".join(
                f'<text x="{cx + 22}" y="{lbl_y + i * 28}" fill="#f8fafc" font-family="system-ui, sans-serif" font-size="21" font-weight="700">{html.escape(ln)}</text>'
                for i, ln in enumerate(lbl_lines)
            )
            + "".join(
                f'<text x="{cx + 22}" y="{det_y + i * 25}" fill="#cbd5e1" font-family="system-ui, sans-serif" font-size="16">{html.escape(ln)}</text>'
                for i, ln in enumerate(det_lines)
            )
            + "</g>"
        )
        if idx < n - 1:
            ax1 = cx + card_w + 4
            ax2 = cx + card_w + 24
            ay = cy + ch / 2
            flow_svg.append(
                f'<line x1="{ax1}" y1="{ay:.1f}" x2="{ax2}" y2="{ay:.1f}" stroke="#38bdf8" stroke-width="3" stroke-dasharray="4 3"/>'
                f'<polygon points="{ax2},{ay:.1f} {ax2 - 7},{ay - 5:.1f} {ax2 - 7},{ay + 5:.1f}" fill="#38bdf8"/>'
            )

    footer_txt = html.escape(
        "Synthèse visuelle générée localement par Professeur IA"
        if language == "fr" else
        "Visual synthesis generated locally by Professeur IA"
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720">'
        '<defs>'
        '<linearGradient id="bgGrad" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#070d1d"/><stop offset="55%" stop-color="#0e1933"/><stop offset="100%" stop-color="#091326"/>'
        '</linearGradient>'
        '<radialGradient id="orbA" cx="20%" cy="25%" r="45%">'
        '<stop offset="0%" stop-color="#38bdf8" stop-opacity="0.22"/><stop offset="100%" stop-color="#38bdf8" stop-opacity="0"/>'
        '</radialGradient>'
        '<radialGradient id="orbB" cx="82%" cy="72%" r="48%">'
        '<stop offset="0%" stop-color="#818cf8" stop-opacity="0.22"/><stop offset="100%" stop-color="#818cf8" stop-opacity="0"/>'
        '</radialGradient>'
        '</defs>'
        '<rect width="1280" height="720" fill="url(#bgGrad)"/>'
        '<rect width="1280" height="720" fill="url(#orbA)"/>'
        '<rect width="1280" height="720" fill="url(#orbB)"/>'
        '<rect x="48" y="36" width="1184" height="96" rx="20" fill="#101b36" fill-opacity="0.9" stroke="#38bdf8" stroke-opacity="0.35" stroke-width="1.5"/>'
        f'<text x="76" y="72" fill="#38bdf8" font-family="system-ui, sans-serif" font-size="14" font-weight="800" letter-spacing="1.6">{badge}</text>'
        f'<text x="76" y="110" fill="#f8fafc" font-family="system-ui, sans-serif" font-size="28" font-weight="800">{safe_title}</text>'
        + "".join(flow_svg)
        + "".join(card_svg)
        + '<rect x="48" y="618" width="1184" height="58" rx="16" fill="#0d172e" stroke="#334155" stroke-width="1.2"/>'
        + f'<text x="76" y="653" fill="#94a3b8" font-family="system-ui, sans-serif" font-size="16" font-weight="600">{footer_txt}</text>'
        + "</svg>"
    )


def generate_contextual_image(
    *,
    title: str,
    context_text: str,
    question: str = "",
    items: list[dict] | None = None,
    language: str = "fr",
    style: str = "editorial",
    allow_remote: bool = True,
    force_refresh: bool = False,
) -> dict:
    """Generate (or retrieve cached) contextual educational image and return metadata + local URL + interactive items."""
    rich_items = extract_interactive_items(title, context_text, items, language, max_items=4)
    key_material = json.dumps(
        {
            "v": 3,
            "title": (title or "").strip()[:140],
            "context": (context_text or "").strip()[:1200],
            "question": (question or "").strip()[:240],
            "items": [(i.get("label", ""), i.get("detail", "")[:120]) for i in rich_items[:6]],
            "language": language,
            "style": style,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    digest = hashlib.sha256(key_material.encode("utf-8")).hexdigest()
    directory = cache_dir()

    if not force_refresh:
        for ext in ("png", "jpg", "webp", "svg"):
            cand_name = f"{digest[:24]}.{ext}"
            cand = directory / cand_name
            if cand.is_file():
                return {
                    "image_id": cand_name,
                    "image_url": f"/study/images/{cand_name}",
                    "image_engine": "Cache local",
                    "image_format": ext,
                    "cached": True,
                    "items": rich_items,
                }

    # 1. Local ComfyUI + SDXL-Lightning 4-step photorealistic engine ($0.00, loopback-only)
    if style == "photo":
        try:
            from . import lesson_images
            local_photo = lesson_images.draw_request(title, context_text or question or title)
            if local_photo:
                return {**local_photo, "items": rich_items}
        except Exception:
            pass

    # 1b. Optional remote raster photo/art engines when explicitly requested or configured with paid keys
    if allow_remote and style == "photo":
        raster = _call_openai_raster(title, context_text, language) or _call_gemini_raster(title, context_text, language)
        if raster:
            data, ext, engine = raster
            image_id = _save_image(digest, ext, data)
            return {
                "image_id": image_id,
                "image_url": f"/study/images/{image_id}",
                "image_engine": engine,
                "image_format": ext,
                "cached": False,
                "items": rich_items,
            }

    # 2. Primary 100%-free Studio AI Contextual SVG Illustration (Gemini -> Groq)
    svg = ""
    engine = ""
    if allow_remote:
        prompt = _svg_prompt(title, context_text, question, rich_items, language)
        svg, engine = _call_gemini_svg(prompt)
        if not svg:
            svg, engine = _call_groq_svg(prompt)

    # 3. Deterministic offline fallback (never fails)
    if not svg:
        svg = fallback_editorial_svg(title, context_text, rich_items, language)
        engine = "Studio local (hors ligne)" if language == "fr" else "Local Studio (offline)"

    image_id = _save_image(digest, "svg", svg.encode("utf-8"))
    return {
        "image_id": image_id,
        "image_url": f"/study/images/{image_id}",
        "image_engine": engine,
        "image_format": "svg",
        "cached": False,
        "items": rich_items,
    }
