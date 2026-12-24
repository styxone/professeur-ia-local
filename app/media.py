"""Bounded import, offline transcription and Windows speech synthesis."""
import io
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore, Lock
from xml.etree import ElementTree

from fastapi import HTTPException
from pypdf import PdfReader

from . import audio_clean, pocket_voice, pronunciation, supertonic3_voice, supertonic_voice, voice_assets

AUDIO = {".wav", ".mp3", ".ogg", ".webm", ".m4a", ".mp4", ".mov", ".mkv", ".flac"}
TEXT_DOCS = {".md", ".srt", ".vtt"}
MAX_MEDIA = 64_000_000
MAX_PDF = 15_000_000
MAX_PAGES = 600
MAX_TEXT = 2_400_000
MAX_OCR_PAGES = 80
whisper_lock = Lock()
pdfium_lock = Lock()
WINDOWS_PS = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"


def ocr_configuration():
    """Resolve process-local OCR dependencies without modifying PATH."""
    binary_override = os.getenv("TESSERACT_CMD")
    if binary_override:
        found = shutil.which(binary_override) or binary_override
        executable = Path(found)
        if not executable.is_file():
            raise RuntimeError("TESSERACT_CMD ne désigne pas un exécutable Tesseract disponible.")
    else:
        found = shutil.which("tesseract")
        windows_locations = [
            Path(os.environ[key]) / "Tesseract-OCR" / "tesseract.exe"
            for key in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)") if os.environ.get(key)
        ] if os.name == "nt" else []
        executable = Path(found) if found else next((path for path in windows_locations if path.is_file()), None)

    languages = os.getenv("OCR_LANGUAGES", "fra+eng")
    requested = languages.split("+")
    if not all(re.fullmatch(r"[A-Za-z0-9_]+", code) for code in requested):
        raise RuntimeError("OCR_LANGUAGES doit contenir des codes séparés par +, par exemple fra+eng.")
    override = os.getenv("TESSDATA_PREFIX")
    app_root = Path(__file__).resolve().parents[1]
    configured_home = Path(os.getenv("PROFESSEUR_HOME", str(Path.home() / ".professeur_ia")))
    candidates = [Path(override)] if override else [
        configured_home / "tessdata", app_root / ".models" / "tessdata",
        *(parent / "tessdata" for parent in (app_root, *list(app_root.parents)[:2])),
        *([executable.parent / "tessdata"] if executable else []),
        Path("/usr/share/tesseract-ocr/5/tessdata"), Path("/usr/share/tessdata"),
    ]
    for directory in candidates:
        if all((directory / (code + ".traineddata")).is_file() for code in requested):
            return executable, directory, languages
    hint = "Vérifiez TESSDATA_PREFIX." if override else "Installez les langues ou renseignez TESSDATA_PREFIX."
    raise RuntimeError(f"Données OCR manquantes pour {languages}. {hint}")


def ocr_pages(data, indexes):
    import pypdfium2 as pdfium

    executable, path, languages = ocr_configuration()
    with pdfium_lock:
        pdf = pdfium.PdfDocument(data)
        try:
            if executable:
                for index, png in _ocr_page_images(pdf, indexes):
                    result = subprocess.run(
                        [str(executable), "stdin", "stdout", "--tessdata-dir", str(path), "-l", languages],
                        input=png, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=30,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    yield index, result.stdout.decode("utf-8")
            else:
                from PIL import Image
                from tesserocr import PyTessBaseAPI

                with PyTessBaseAPI(path=str(path), lang=languages) as engine:
                    for index, png in _ocr_page_images(pdf, indexes):
                        with Image.open(io.BytesIO(png)) as image:
                            engine.SetImage(image)
                            yield index, engine.GetUTF8Text()
        finally:
            pdf.close()


def _ocr_page_images(pdf, indexes):
    for index in indexes:
        page = pdf[index]
        try:
            scale = min(2.2, 2400 / max(page.get_size()))
            bitmap = page.render(scale=scale)
            try:
                with bitmap.to_pil() as image, io.BytesIO() as buffer:
                    image.save(buffer, format="PNG")
                    yield index, buffer.getvalue()
            finally:
                bitmap.close()
        finally:
            page.close()


def pdf_pages(data):
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise HTTPException(422, "PDF chiffré")
        if len(reader.pages) > MAX_PAGES:
            raise HTTPException(413, "PDF limité à 600 pages")
        pages = []
        total = 0
        for page in reader.pages:
            content = page.get_contents()
            if content is not None and len(content.get_data()) > 16_000_000:
                raise HTTPException(413, "Flux PDF décompressé trop volumineux")
            text = page.extract_text() or ""
            total += len(text)
            if total > MAX_TEXT:
                raise HTTPException(413, "Texte extrait trop volumineux")
            pages.append(text)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, "PDF invalide ou illisible") from exc
    warnings = []
    empty = [i for i, value in enumerate(pages) if not value.strip()]
    if empty and not any(p.strip() for p in pages) and len(empty) > MAX_OCR_PAGES:
        raise HTTPException(413, "Les PDF intégralement scannés sont limités à 80 pages")
    if empty:
        try:
            for index, text in ocr_pages(data, empty[:MAX_OCR_PAGES]):
                pages[index] = text
        except (ImportError, OSError, subprocess.SubprocessError, RuntimeError, ValueError) as exc:
            if not any(p.strip() for p in pages):
                detail = str(exc) if type(exc) is RuntimeError and ("OCR" in str(exc) or "TESSERACT_CMD" in str(exc)) else (
                    "Installez Tesseract et ses langues, puis vérifiez TESSERACT_CMD et TESSDATA_PREFIX.")
                raise HTTPException(422, f"OCR indisponible. {detail}") from exc
        if any(not value.strip() for value in pages):
            warnings.append("Certaines pages n’ont pas de texte exploitable.")
    return pages, warnings


def word_pages(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as document:
            info = document.getinfo("word/document.xml")
            if info.file_size > 8_000_000:
                raise HTTPException(413, "Document Word décompressé trop volumineux")
            raw = document.read(info)
        decoded = raw.decode("utf-8-sig")
        if "<!DOCTYPE" in decoded or "<!ENTITY" in decoded:
            raise ValueError("DTD")
        root = ElementTree.fromstring(decoded)
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        paragraphs = ["".join(node.text or "" for node in paragraph.iter(ns + "t")) for paragraph in root.iter(ns + "p")]
        # Word layout is not available without rendering. Split by paragraphs into numbered sections.
        return sections("\n".join(p for p in paragraphs if p.strip()))
    except (ValueError, KeyError, OSError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
        raise HTTPException(400, "Document Word illisible") from exc


def sections(text, size=3500):
    """Split a long text into pages of at most ~size characters, at natural boundaries.

    Agent 2 (owner decision 2026-12-22): fixed 3500-character slices cut words in two
    ("…L'organ" / "isation de la gestion…"), so a page and its first passage started
    mid-word. A page now ends before a heading, else at a paragraph, else after a sentence,
    else at a space. The pages are contiguous slices: "".join(pages) == text.
    """
    pages, start, length = [], 0, len(text)
    while start < length:
        end = start + size
        if end >= length:
            pages.append(text[start:])
            break
        window = text[start:end]
        floor = size // 2
        cut = -1
        for pattern in (r"\n(?=#{1,6}\s)", r"\n\s*\n", r"\n", r"(?<=[.!?…])\s+"):
            matches = [m.end() for m in re.finditer(pattern, window) if m.end() >= floor]
            if matches:
                cut = matches[-1]
                break
        if cut <= 0:
            space = window.rfind(" ")
            cut = space + 1 if space >= floor else size
        pages.append(text[start:start + cut])
        start += cut
    return pages


def clean_subtitle_text(raw_text, suffix):
    lines = []
    if suffix in {".vtt", ".srt"}:
        for raw_line in raw_text.splitlines():
            line = raw_line.strip()
            if not line or line.upper().startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
                continue
            if re.fullmatch(r"\d+", line):
                continue
            if "-->" in line:
                continue
            cleaned = re.sub(r"<[^>]+>", "", line).strip()
            if cleaned and (not lines or lines[-1] != cleaned):
                lines.append(cleaned)
        merged = []
        buf = []
        for piece in lines:
            buf.append(piece)
            if len(" ".join(buf)) >= 420 or piece.endswith((".", "?", "!")):
                if len(" ".join(buf)) >= 180:
                    merged.append(" ".join(buf))
                    buf = []
        if buf:
            merged.append(" ".join(buf))
        return "\n\n".join(merged)
    return raw_text.strip()


def text_doc_pages(data, suffix):
    try:
        decoded = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = data.decode("latin-1", errors="replace")
    cleaned = clean_subtitle_text(decoded, suffix)
    if not cleaned.strip():
        raise HTTPException(422, "Fichier texte ou sous-titres vide")
    return sections(cleaned)


def _default_whisper_model():
    configured = os.getenv("WHISPER_MODEL", "").strip()
    if configured:
        return configured
    cache = Path.home() / ".cache" / "huggingface" / "hub"
    if (cache / "models--Systran--faster-whisper-small").exists():
        return "small"
    if (cache / "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo").exists():
        return "turbo"
    return "base"


def _load_whisper(device_override=None):
    from faster_whisper import WhisperModel

    model_name = _default_whisper_model()
    requested = (device_override or os.getenv("WHISPER_DEVICE", "cpu")).strip().lower()
    if requested == "cuda":
        return WhisperModel(model_name, device="cuda", compute_type="int8", local_files_only=True)
    threads = min(8, os.cpu_count() or 4)
    return WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=threads, local_files_only=True)


@lru_cache(maxsize=1)
def whisper():
    return _load_whisper()


def _whisper_prompt(language, hint=""):
    clean_hint = " ".join(str(hint or "").split())[:220]
    base = (
        "Bonjour professeur, explique-moi les fondamentaux de ce cours en français."
        if language == "fr" else
        "Hello tutor, explain the fundamentals of this course clearly."
    )
    return f"{clean_hint}. {base}".strip(". ") if clean_hint else base


def transcribe(data, suffix, language, hint=""):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / ("media" + suffix)
        path.write_bytes(data)
        try:
            with whisper_lock:
                engine = whisper()
                fast_clip = len(data) < 2_000_000
                kwargs = {"language": language, "vad_filter": True}
                if fast_clip:
                    kwargs.update(
                        beam_size=1,
                        best_of=1,
                        without_timestamps=True,
                        condition_on_previous_text=False,
                        initial_prompt=_whisper_prompt(language, hint),
                    )
                try:
                    segments, _ = engine.transcribe(str(path), **kwargs)
                    result = []
                    for segment in segments:
                        if segment.end > 7200:
                            raise HTTPException(413, "Média limité à deux heures")
                        value = segment.text.strip()
                        if value:
                            result.append({"start": round(segment.start, 2), "end": round(segment.end, 2), "text": value})
                    return result
                except HTTPException:
                    raise
                except Exception:
                    # Fallback seamlessly to CPU int8 if CUDA runtime/cuDNN or VRAM fails at inference time
                    if getattr(engine.model, "device", "cpu") != "cpu":
                        whisper.cache_clear()
                        os.environ["WHISPER_DEVICE"] = "cpu"
                        engine = whisper()
                        segments, _ = engine.transcribe(str(path), **kwargs)
                        result = []
                        for segment in segments:
                            if segment.end > 7200:
                                raise HTTPException(413, "Média limité à deux heures")
                            value = segment.text.strip()
                            if value:
                                result.append({"start": round(segment.start, 2), "end": round(segment.end, 2), "text": value})
                        return result
                    raise
        except ImportError as exc:
            raise HTTPException(503, "Transcription locale non installée. Lancez install.ps1 -Voice.") from exc
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(422, "Transcription impossible. Vérifiez le fichier et le modèle Whisper local.") from exc


PIPER_EN_MODEL = "en_US-lessac-medium"


def _manifest_files():
    try:
        return {item["file"] for item in voice_assets.load_manifest()["models"]}
    except (OSError, ValueError, KeyError):
        return set()


def _piper_model_ready(stem):
    """A Piper model is usable when both files exist and, if the manifest pins it, both verify.

    Pinned models (Siwis, Lessac) are checked against their SHA256 once per process
    (CL-R8-01): a corrupt or substituted model is never loaded.
    """
    onnx, cfg = PIPER_DIR / (stem + ".onnx"), PIPER_DIR / (stem + ".onnx.json")
    if not (onnx.is_file() and cfg.is_file()):
        return False
    if importlib.util.find_spec("piper_tts") is None and importlib.util.find_spec("piper") is None:
        return False
    pinned = _manifest_files()
    if onnx.name not in pinned:
        return True
    if PIPER_DIR.resolve() != voice_assets.MODELS_DIR.resolve():
        return True  # tests may point PIPER_DIR elsewhere; the manifest governs .models/piper only
    states = {row["file"]: row["state"] for row in voice_assets.provisioning_status()["models"]}
    return states.get(onnx.name) == "verified" and states.get(cfg.name) == "verified"


def _piper_en_available():
    return _piper_model_ready(PIPER_EN_MODEL)


def piper_unavailable_detail(language="fr"):
    status = voice_assets.provisioning_status()
    reason = status.get("reason") or "piper_model_missing"
    return (f"Voix locale Piper non provisionnée ({reason}). "
            "Exécutez scripts/install_voices.py pour l'installer et la vérifier.")


def local_engine_identity(language: str = "fr", voice: str = "") -> dict:
    """Name the local engine that `synthesize` will really use (Round 8 AUD-R8-03).

    An empty voice falls back to Windows SAPI for French and to the installed
    English Piper model for English; reporting both as "Piper" misled the audit
    and the learner. Every label below mirrors one branch of `synthesize`.
    """
    code = str(language or "fr").strip().lower()[:2]
    requested = (voice or "").strip()
    if not requested and code == "en" and _piper_en_available():
        return {"engine": "piper", "model": PIPER_EN_MODEL, "voice_id": PIPER_EN_MODEL,
                "label": "Piper EN lessac (fallback)", "fallback": True}
    if requested in PIPER_VOICES:
        return {"engine": "piper", "model": PIPER_VOICES[requested], "voice_id": PIPER_VOICES[requested],
                "label": requested, "fallback": False}
    if requested in supertonic3_voice.VOICES:
        return {"engine": "supertonic3", "model": "supertonic-3-int8", "voice_id": requested,
                "label": requested.replace("Supertonic ", "") + " (Supertonic)", "fallback": False}
    if requested in supertonic_voice.VOICES:
        return {"engine": "supertonic", "model": requested, "voice_id": requested,
                "label": requested, "fallback": False}
    if requested == pocket_voice.ESTELLE:
        return {"engine": "pocket", "model": requested, "voice_id": requested,
                "label": requested, "fallback": False}
    return {"engine": "windows_sapi", "model": "windows-sapi", "voice_id": requested or f"windows-{code}",
            "label": "SAPI Windows " + code.upper(), "fallback": not requested}


PIPER_VOICES = {
    "Piper Gilles": "fr_FR-gilles-low",
    "Piper Siwis": "fr_FR-siwis-medium",
    "Piper Pierre": "fr_FR-upmc-medium",
    "Piper Jessica": "fr_FR-upmc-medium",
    "Piper MLS": "fr_FR-mls_1840-low",
    "Piper Tom": "fr_FR-tom-medium",
}
PIPER_SPEAKERS = {
    "Piper Jessica": 0,
    "Piper Pierre": 1,
}
PIPER_PACE = {
    "Piper Siwis": 1.20,
    "Piper Jessica": 1.15,
    "Piper Gilles": 1.12,
    "Piper Pierre": 1.12,
    "Piper MLS": 1.12,
    "Piper Tom": 1.08,
}
# Preferred pace per voice. Synthesis caps it at PIPER_PACE_CEILING: above 1.06 the
# teaching voice became sluggish in listening tests, so the ceiling is the live value
# (CL-R8-24: the cap is now explicit instead of silently overriding this table).
PIPER_PACE_CEILING = 1.06


def effective_piper_pace(voice):
    return min(PIPER_PACE_CEILING, PIPER_PACE.get(voice, 1.04))


PIPER_DIR = Path(__file__).parents[1] / ".models" / "piper"
# CL-R8-24: piper_tts serialises espeak-ng internally and onnxruntime sessions are
# thread-safe, so a process-wide lock only made question audio wait behind lesson
# prefetch. Each model admits two concurrent syntheses (one interactive + one prefetch).
PIPER_CONCURRENCY_PER_MODEL = 2
_piper_slots: dict = {}
_piper_slots_lock = Lock()


def piper_slot(stem):
    with _piper_slots_lock:
        slot = _piper_slots.get(stem)
        if slot is None:
            slot = _piper_slots[stem] = BoundedSemaphore(PIPER_CONCURRENCY_PER_MODEL)
        return slot


piper_lock = Lock()  # retained for phonemize-only callers (word timings); not used around synthesis

# Pure-French phonetic lexicon so French Piper VITS voices pronounce IT/Cloud anglicisms cleanly.
_FR_TTS_LEXICON = (
    ("Defender for Endpoint", "Défènndeur for Ènne-poïnte"),
    ("ServiceNow University", "Sèrvisse-Naou Younivèrsiti"),
    ("Flow Designer", "Flo Dizaïneur"),
    ("Now Learning", "Naou Leur-ninngue"),
    ("ServiceNow", "Sèrvisse-Naou"),
    ("GlideRecord", "Glaïde-Rékorde"),
    ("Reinforcement Learning", "Rine-forse-mènnte leur-ninngue"),
    ("Active Directory", "Aktive Daïrektori"),
    ("Feature Engineering", "Fitchèr enn-djini-rinngue"),
    ("Machine Learning", "Machine leur-ninngue"),
    ("Deep Learning", "Dipe leur-ninngue"),
    ("Virtual Desktop", "Virtchoual Dèsktope"),
    ("Load Balancer", "Lode Balanseur"),
    ("Open Source", "Opène Sourse"),
    ("Zero Trust", "Zéro Treuste"),
    ("Entra ID", "Entra i-dé"),
    ("PowerShell", "Paoueur-chèle"),
    ("Troubleshooting", "Treubeul-choutinngue"),
    ("Ransomware", "Ran-some-ouère"),
    ("Middleware", "Mideul-ouère"),
    ("JavaScript", "JavaSkripte"),
    ("TypeScript", "TaïpeSkripte"),
    ("Kubernetes", "Koubernetèsse"),
    ("Serverless", "Sèrveur-lèsse"),
    ("Networking", "Nète-ouorkinngue"),
    ("Monitoring", "Monitorinngue"),
    ("Onboarding", "On-bordinngue"),
    ("Offboarding", "Offe-bordinngue"),
    ("Overfitting", "Oveur-fitinngue"),
    ("Clustering", "Kleusteur-inngue"),
    ("Compliance", "Komplaï-ènse"),
    ("Embeddings", "Èmbédinngues"),
    ("Embedding", "Èmbédinngue"),
    ("Streaming", "Striminngue"),
    ("Autopilot", "Autopaïlote"),
    ("BitLocker", "Bite-lokeur"),
    ("Dashboards", "Dache-bordes"),
    ("Dashboard", "Dache-borde"),
    ("Frameworks", "Frème-weurques"),
    ("Framework", "Frème-weurque"),
    ("Firewalls", "Faïeur-ouoles"),
    ("Firewall", "Faïeur-ouole"),
    ("Workflows", "Weurque-flos"),
    ("Workflow", "Weurque-flo"),
    ("Workloads", "Weurque-lodes"),
    ("Workload", "Weurque-lode"),
    ("Endpoints", "Ènne-poïntes"),
    ("Endpoint", "Ènne-poïnte"),
    ("Containers", "Konténeurs"),
    ("Container", "Konténeur"),
    ("Pipelines", "Païpe-laïnes"),
    ("Pipeline", "Païpe-laïne"),
    ("Baselines", "Bèze-laïnes"),
    ("Baseline", "Bèze-laïne"),
    ("Webhooks", "Ouèbe-ouques"),
    ("Webhook", "Ouèbe-ouque"),
    ("Password", "Passe-ouorde"),
    ("Software", "Soft-ouère"),
    ("Hardware", "Arde-ouère"),
    ("Fullstack", "Foule-stak"),
    ("Frontend", "Fronte-ènnde"),
    ("Backend", "Bak-ènnde"),
    ("Defender", "Défènndeur"),
    ("Copilot", "Copaïlote"),
    ("Windows", "Ouine-doze"),
    ("Browsers", "Braouzeurs"),
    ("Browser", "Braouzeur"),
    ("Clusters", "Kleusteurs"),
    ("Cluster", "Kleusteur"),
    ("Patching", "Patchinngue"),
    ("Phishing", "Fichinngue"),
    ("Rollback", "Role-bak"),
    ("Gateway", "Guète-ouè"),
    ("Malware", "Mal-ouère"),
    ("Storage", "Storèdje"),
    ("Compute", "Kompioute"),
    ("Upgrade", "Eup-grède"),
    ("Updates", "Eup-dètes"),
    ("Update", "Eup-dète"),
    ("Backups", "Bak-eupes"),
    ("Backup", "Bak-eupe"),
    ("Tenants", "Ténènntes"),
    ("Tenant", "Ténènnte"),
    ("Intune", "Inntioune"),
    ("Clouds", "Claoudes"),
    ("Cloud", "Claoude"),
    ("GitHub", "Guite-heube"),
    ("GitLab", "Guite-labe"),
    ("Docker", "Dokeur"),
    ("DevOps", "Dév-opse"),
    ("Prompts", "Pronmptes"),
    ("Prompt", "Pronmpte"),
    ("Tokens", "Tokènes"),
    ("Token", "Tokène"),
    ("Login", "Loguine"),
    ("Patch", "Patche"),
    ("Wi-Fi", "Oui-fi"),
    ("BYOD", "bi-ouaï-o-di"),
    ("SaaS", "sasse"),
    ("PaaS", "passe"),
    ("IaaS", "i-asse"),
    ("Git", "Guite"),
)
_FR_TTS_MAP = {k.lower(): v for k, v in _FR_TTS_LEXICON}
_FR_TTS_RE = re.compile(
    r"(?<![A-Za-zÀ-ÖØ-öø-ÿ0-9])("
    + "|".join(re.escape(k) for k, _ in sorted(_FR_TTS_LEXICON, key=lambda pair: -len(pair[0])))
    + r")(?![A-Za-zÀ-ÖØ-öø-ÿ0-9])",
    re.IGNORECASE,
)


def prepare_french_tts(text):
    if not text:
        return text
    adjusted = _FR_TTS_RE.sub(lambda m: _FR_TTS_MAP.get(m.group(0).lower(), m.group(0)), text)
    # Spell out certification codes cleanly (e.g. MD-102 -> M D 102, AZ-900 -> A Z 900)
    adjusted = re.sub(r"\b([A-Z]{2})-(\d{3})\b", lambda m: f"{m.group(1)[0]} {m.group(1)[1]} {m.group(2)}", adjusted)
    return adjusted


def piper_path(name):
    return PIPER_DIR / (PIPER_VOICES[name] + ".onnx")


RETIRED_PIPER_VOICES = {
    "Piper Gilles": "Modèle low (16 kHz) au timbre métallique et robotique en écoute prolongée.",
    "Piper MLS": "Modèle low (16 kHz) présentant des artefacts de prosodie et une fatigue auditive.",
    "Piper Tom": "Intonation mécanique et coupures phonétiques sur les acronymes techniques.",
}

def piper_voices(*, include_retired=False):
    return [
        {"name": name, "language": "fr-FR"}
        for name in PIPER_VOICES
        if (include_retired or name not in RETIRED_PIPER_VOICES)
        and _piper_model_ready(PIPER_VOICES[name])
    ]


@lru_cache(maxsize=6)
def piper_model(stem):
    try:
        from piper_tts import PiperVoice  # piper-tts >= 1.9 (the `piper` alias goes away in 2.0)
    except ImportError:  # pragma: no cover - older pinned runtimes
        from piper import PiperVoice

    return PiperVoice.load(str(PIPER_DIR / (stem + ".onnx")))


def _synthesis_config_class():
    try:
        from piper_tts.config import SynthesisConfig
    except ImportError:  # pragma: no cover
        from piper.config import SynthesisConfig
    return SynthesisConfig


def synthesize(action, language="fr", text="", voice="", rate=1.0):
    if action == "list":
        voices = piper_voices() + supertonic3_voice.available_voices() + supertonic_voice.available_voices()
        if pocket_voice.runtime():
            voices.append({"name": pocket_voice.ESTELLE, "language": "fr-FR"})
        try:
            return voices + windows_speech(action)
        except HTTPException:
            return voices
    if voice in supertonic3_voice.VOICES:
        # Marc / Claire prepare their own text (French respelling tuned for them).
        return supertonic3_voice.speak(language, text, voice, rate)
    text = pronunciation.prepare_speech_text(text, language, "local")
    if not voice and language == "en" and _piper_en_available():
        # Round 8 Loop 1: the installed English Piper voice is the authorized fast
        # local fallback for English (the Windows SAPI path costs ~3.1 s cold).
        try:
            import wave
            SynthesisConfig = _synthesis_config_class()

            output = io.BytesIO()
            with piper_slot(PIPER_EN_MODEL), wave.open(output, "wb") as audio:
                engine = piper_model(PIPER_EN_MODEL)
                config = SynthesisConfig(
                    volume=0.95, length_scale=engine.config.length_scale / max(0.5, float(rate or 1.0)),
                    noise_scale=0.667, noise_w_scale=0.8)
                engine.synthesize_wav(text, audio, syn_config=config)
            return audio_clean.clean_wav_bytes(output.getvalue(), neural_local=True)
        except Exception as exc:
            raise HTTPException(503, "La synthèse Piper anglaise locale a échoué.") from exc
    if voice in supertonic_voice.VOICES:
        return supertonic_voice.speak(language, text, voice, rate)
    if voice == pocket_voice.ESTELLE:
        return pocket_voice.speak(language, text)
    if voice not in PIPER_VOICES:
        return windows_speech(action, language, text, voice, rate)
    if language != "fr" or voice not in {row["name"] for row in piper_voices()}:
        raise HTTPException(503, piper_unavailable_detail(language))
    try:
        import wave
        SynthesisConfig = _synthesis_config_class()

        output = io.BytesIO()
        spoken = prepare_french_tts(text)
        with piper_slot(PIPER_VOICES[voice]), wave.open(output, "wb") as audio:
            engine = piper_model(PIPER_VOICES[voice])
            speaker_id = PIPER_SPEAKERS.get(voice)
            pace = effective_piper_pace(voice)
            config = SynthesisConfig(
                speaker_id=speaker_id,
                volume=0.95,
                length_scale=(engine.config.length_scale * pace) / rate,
                noise_scale=0.667,
                noise_w_scale=0.8,
            )
            engine.synthesize_wav(spoken, audio, syn_config=config)
        return audio_clean.clean_wav_bytes(output.getvalue(), neural_local=True)
    except Exception as exc:
        raise HTTPException(503, "La synthèse Piper locale a échoué.") from exc


_IPA_VOWELS = set("aeiouyɑɛɔøœəɪʊʌæɐɒɜɝɨʉɯɤɵɶ")


def _fallback_word_weight(token):
    clean = re.sub(r"^[^\w]+|[^\w]+$", "", token, flags=re.UNICODE)
    if not clean:
        return 0.6
    parts = [p for p in re.split(r"[-/’']", clean) if p]
    if len(parts) > 1 and not re.fullmatch(r"\d+(?:[.,/-]\d+)*", clean):
        return sum(_fallback_word_weight(p) for p in parts)
    if re.fullmatch(r"\d+(?:[.,/-]\d+)*", clean):
        return max(1.2, len(re.sub(r"\D", "", clean)) * 1.15)
    if re.fullmatch(r"[A-Z]{2,6}\d*", clean):
        letters = len(re.findall(r"[A-Z]", clean))
        digits = len(re.findall(r"\d", clean))
        return max(1.8, letters * 1.15 + digits * 1.1)
    low = clean.lower()
    vowels = re.findall(r"[aeiouyàâäéèêëîïôöùûüœæ]+", low)
    syl = float(len(vowels) or 1)
    if syl > 1 and re.search(r"(?:e|es|ent)$", low) and not re.search(r"[éèêë]s?$", low):
        syl -= 0.75
    return max(0.85, syl + 0.35 + max(0.0, len(low) - syl * 2.4) * 0.08)


def compute_word_timings(wav_bytes, text, language="fr", voice=""):
    """Compute exact per-word [start, end] seconds aligned to the real PCM voiced curve + Piper IPA weights."""
    if not wav_bytes or not text:
        return []
    words = re.findall(r"\S+", str(text))
    if not words or len(words) > 650:
        return []
    try:
        import array
        import bisect
        import math
        import wave

        with wave.open(io.BytesIO(wav_bytes), "rb") as reader:
            sr = reader.getframerate()
            ch = reader.getnchannels()
            sw = reader.getsampwidth()
            nf = reader.getnframes()
            if sw != 2 or sr <= 0 or nf <= 0:
                return []
            raw = reader.readframes(nf)
        samples = array.array("h")
        samples.frombytes(raw)
        frame_sec = 0.02
        step = max(1, int(sr * frame_sec)) * ch
        n_frames = (len(samples) + step - 1) // step
        if n_frames < 3:
            return []
        rms = [0.0] * n_frames
        peak = 0.0
        for f in range(n_frames):
            s0 = f * step
            s1 = min(len(samples), s0 + step)
            chunk = samples[s0:s1]
            if not chunk:
                continue
            val = math.sqrt(sum(x * x for x in chunk) / len(chunk)) / 32768.0
            rms[f] = val
            if val > peak:
                peak = val
        if peak <= 0.001:
            return []
        thr = max(peak * 0.052, 0.004)
        voiced = [1 if r >= thr else 0 for r in rms]
        for i in range(1, n_frames - 1):
            if not voiced[i] and voiced[i - 1] and voiced[i + 1]:
                voiced[i] = 1
        first_v = next((i for i, v in enumerate(voiced) if v), 0)
        last_v = n_frames - 1 - next((i for i, v in enumerate(reversed(voiced)) if v), 0)
        if first_v >= last_v:
            return []

        cum = [0.0] * (n_frames + 1)
        for i in range(n_frames):
            inc = 1.0 if (first_v <= i <= last_v and voiced[i]) else 0.0
            cum[i + 1] = cum[i] + inc
        v_total = cum[last_v + 1] - cum[first_v]
        if v_total <= 0.5:
            return []

        engine = None
        if language == "fr" and voice in PIPER_VOICES and piper_path(voice).is_file():
            try:
                engine = piper_model(PIPER_VOICES[voice])
            except Exception:
                engine = None

        weights = []
        for tok in words:
            wt = 0.0
            if engine is not None:
                try:
                    clean = re.sub(r"^[^\w'-]+|[^\w'-]+$", "", tok, flags=re.UNICODE)
                    spoken_tok = prepare_french_tts(clean) if clean else ""
                    if spoken_tok:
                        with piper_lock:
                            ph_sents = engine.phonemize(spoken_tok)
                        phs = [p for s in ph_sents for p in s if p.strip()]
                        wt = sum(1.45 if p in _IPA_VOWELS else 0.78 for p in phs)
                except Exception:
                    wt = 0.0
            weights.append(wt if wt > 0 else _fallback_word_weight(tok))

        total_w = sum(weights) or 1.0
        v0 = cum[first_v]
        duration = nf / sr
        acc = 0.0
        result = []
        for idx, wt in enumerate(weights):
            t_start_target = v0 + (acc / total_w) * v_total
            acc += wt
            t_end_target = v0 + (acc / total_w) * v_total
            if idx == 0:
                f_start = first_v
            else:
                f_start = max(first_v, bisect.bisect_right(cum, t_start_target, first_v, last_v + 1) - 1)
                # Never start a word inside silence; if previous word had punctuation, snap past nearby pause
                if re.search(r"[,;:.!?…]$", words[idx - 1]):
                    for probe in range(max(first_v, f_start - 3), min(last_v, f_start + 5)):
                        if not voiced[probe]:
                            f_start = probe
                            break
                while f_start < last_v and not voiced[f_start]:
                    f_start += 1
            f_end = max(f_start + 1, bisect.bisect_left(cum, t_end_target, first_v, last_v + 1))
            start_s = round(min(duration, f_start * frame_sec), 3)
            end_s = round(min(duration, max(start_s + 0.03, f_end * frame_sec)), 3)
            if result and start_s < result[-1][1]:
                result[-1][1] = max(result[-1][0] + 0.02, start_s)
            result.append([start_s, end_s])
        return result
    except Exception:
        return []


def windows_speech(action, language="fr", text="", voice="", rate=1.0):
    if os.name != "nt" or not WINDOWS_PS.exists():
        raise HTTPException(503, "La synthèse Windows locale est indisponible")
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        (folder / "input.json").write_text(json.dumps({"text": text, "voice": voice, "language": language, "rate": rate}),
                                          encoding="utf-8")
        try:
            result = subprocess.run(
                [str(WINDOWS_PS), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", str(Path(__file__).with_name("speech.ps1")), action, str(folder)],
                capture_output=True, timeout=65, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if action == "list":
                return json.loads(result.stdout.decode("utf-8-sig"))
            return (folder / "speech.wav").read_bytes()
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise HTTPException(503, "Voix Windows indisponible. Installez une voix locale pour cette langue.") from exc

