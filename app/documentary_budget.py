"""Conservative local prompt budgets for the documentary teaching path."""
from dataclasses import dataclass
from hashlib import sha256
from math import ceil
import re
import unicodedata


# AUD-P2D-01/04 (R2): only genuine technical exceptions, scope restrictions and numeric
# thresholds are critical. Generic descriptions/examples previously inflated addenda
# ("...sans voir les détails...", "...must protect patient data...", "...they must take
# action...", "...without taking drastic measures...") are no longer critical.
CRITICAL = re.compile(
    r"(?:"
    r"\b(?:sauf|except(?:ion|ions)?|unless|with\s+the\s+exception\s+of|"
    r"[àa]\s+l['’]exception\s+de|hors)\b"
    r"|\b(?:non\s+inscrits?|not\s+enrolled|without\s+(?:device\s+)?enrollment|"
    r"no\s+enrollment\s+required|without\s+being\s+enrolled|"
    r"sans\s+(?:[êe]tre\s+|que\s+[^.!?]{0,24}?\b)?(?:inscri(?:t|te|ts|tes|re|ption)|enr[oô]l\w*)|"
    r"ne\s+(?:n[ée]cessite|requiert|exige|doit)\s+pas\s+(?:d['’])?"
    r"(?:inscription|enr[oô]lement|[êe]tre\s+inscrit)|"
    r"does\s+not\s+require\s+(?:device\s+)?enrollment)\b"
    r"|\b(?:must|doit|exige|requires?|obligatoire)\b[^.!?]{0,45}\b"
    r"(?:[êe]tre\s+inscrit|inscription|enrolled|enrollment|conformit[ée]|compliance)\b"
    r"|\b(?:ne\s+s['’]applique\s+pas|does\s+not\s+apply|doesn['’]t\s+apply|"
    r"not\s+supported|non\s+pris\s+en\s+charge|incompatible)\b"
    r"|\b(?:au\s+moins|at\s+least|au\s+plus|at\s+most|maximum|minimum|seuil|"
    r"threshold|plafond|limit(?:ed)?\s+(?:to|[àa]))\b[^.!?]{0,16}\d"
    r"|\b\d+(?:[.,]\d+)?\s*(?:%|Go|GB|Mo|MB|Gio|Mio|jours?|days?|heures?|hours?|minutes?)\b"
    r")", re.I,
)


def critical_kind(text: str) -> str:
    """Return a coarse reason label when a sentence is a genuine critical constraint."""
    value = str(text or "")
    if not CRITICAL.search(value):
        return ""
    for label, pattern in (
        ("exception", r"\b(?:sauf|except(?:e|é|ion|ions|ing)?|unless|exception|hors)\b"),
        ("scope_negation", r"\b(?:inscri(?:t|te|ts|tes|re|ption)|enrolled|enrollment|enr[oô]l\w*|"
                           r"does\s+not\s+apply|s['’]applique\s+pas|not\s+supported|incompatible)\b"),
        ("threshold", r"\b(?:au\s+moins|at\s+least|au\s+plus|at\s+most|maximum|minimum|seuil|threshold|"
                      r"plafond|limit)\b|\d"),
    ):
        if re.search(pattern, value, re.I):
            return label
    return "constraint"


def normalize_condition(text: str) -> str:
    """Stable NFC whitespace normalization used for condition identity."""
    value = unicodedata.normalize("NFC", str(text or ""))
    return " ".join(value.split())


def make_condition_id(evidence_id: str, revision: str, text: str) -> str:
    """Stable condition identifier scoped to evidence + revision + normalized text."""
    payload = "\x1f".join((str(evidence_id), str(revision), normalize_condition(text)))
    return "cond_" + sha256(payload.encode("utf-8")).hexdigest()


# Clause separators that may introduce another independent technical condition.
_CLAUSE_SPLIT = re.compile(
    r"\s*;\s*|\s*,\s*|\s+\b(?:mais|but|however|toutefois|et|and)\b\s+",
    re.I,
)


def _atomic_clause_texts(text: str) -> list[str]:
    """Extract atomic critical clauses; sentence segmentation alone is not enough.

    A sentence with a single critical constraint is kept whole to preserve context.
    When several independent critical markers share one sentence, clauses are split
    on semicolons, commas and contrast/additive connectors; only marked clauses yield
    conditions. Reordering clauses keeps the same condition identities.
    """
    value = normalize_condition(text)
    markers = list(CRITICAL.finditer(value))
    if len(markers) <= 1:
        return [value] if value else []
    chunks = [part.strip(" ,;.-") for part in _CLAUSE_SPLIT.split(value)]
    chunks = [part for part in chunks if part]
    marked = [part for part in chunks if CRITICAL.search(part)]
    if len(marked) <= 1:
        return [value]
    clauses = []
    for part in marked:
        if part and part not in clauses:
            clauses.append(part)
    return clauses
SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")


@dataclass(frozen=True)
class Budget:
    model: str
    context: int
    output: int

    def estimate(self, text: str) -> int:
        # Local usage does not require a tokenizer download. Account for UTF-8,
        # punctuation, identifiers and the less compact Mistral tokenization.
        divisor = 3.3 if "llama3" in self.model.casefold() else 3.0
        punctuation = len(re.findall(r"[^\w\s]", text))
        words = len(re.findall(r"\S+", text))
        return max(ceil(len(text.encode("utf-8")) / divisor + punctuation * .35),
                   ceil(words * 1.45))

    def fits(self, text: str) -> bool:
        return self.estimate(text) + self.output + 160 <= self.context


def extract_conditions(text: str, *, parent_id: str, revision: str = "",
                       locator=None, method=None, language=None) -> list[dict]:
    """Return atomic critical conditions for one source sentence with provenance.

    Raises on malformed input so callers can distinguish extraction failure from a
    genuinely non-critical sentence (which simply returns an empty list).
    """
    if not isinstance(text, str) or not text.strip():
        return []
    if not CRITICAL.search(text):
        return []
    clauses = _atomic_clause_texts(text)
    if not clauses:
        raise ValueError("No atomic condition extracted from a critical sentence")
    conditions = []
    for clause in clauses:
        normalized = normalize_condition(clause)
        if not normalized:
            raise ValueError("Empty atomic condition")
        kind = critical_kind(clause) or critical_kind(text) or "constraint"
        conditions.append({
            "id": parent_id,
            "parent_evidence_id": parent_id,
            "condition_id": make_condition_id(parent_id, revision, normalized),
            "revision": revision,
            "text": normalized,
            "source_text": normalize_condition(text),
            "critical": True,
            "critical_kind": kind,
            "locator": dict(locator or {}),
            "method": method,
            "language": language,
            "supporting_evidence_ids": [parent_id],
        })
    return conditions


def conditions_from_rows(rows) -> list[dict]:
    """Flatten critical conditions while preserving first occurrence order and ids."""
    result, seen = [], set()
    for row in rows:
        for condition in row.get("conditions") or []:
            identifier = condition.get("condition_id")
            if not identifier or identifier in seen:
                continue
            seen.add(identifier)
            result.append(condition)
    return result


def units(evidence):
    """Split by sentences, globally dedupe exact duplicates and preserve supporting refs."""
    seen = {}
    for item in evidence:
        for raw_text in SENTENCES.split(item.get("text", "")):
            text = raw_text.strip()
            if not text:
                continue
            key = text.casefold()
            if key in seen:
                existing = seen[key]
                item_id = item.get("id")
                supports = existing.setdefault("supporting_evidence_ids", [existing["id"]])
                if item_id and item_id not in supports:
                    supports.append(item_id)
                    for condition in existing.get("conditions", []):
                        cond_supports = condition.setdefault(
                            "supporting_evidence_ids",
                            [condition.get("parent_evidence_id") or condition.get("id")])
                        if item_id not in cond_supports:
                            cond_supports.append(item_id)
                continue
            critical = bool(CRITICAL.search(text))
            row = {**item, "text": text, "critical": critical, "conditions": [],
                   "condition_ids": [], "condition_extraction_failed": False,
                   "supporting_evidence_ids": [item.get("id")]}
            if critical:
                try:
                    row["conditions"] = extract_conditions(
                        text, parent_id=item["id"], revision=item.get("revision", ""),
                        locator=item.get("locator"), method=item.get("method"),
                        language=item.get("language"))
                    if not row["conditions"]:
                        raise ValueError("No condition extracted")
                except Exception:
                    row["condition_extraction_failed"] = True
                    normalized = normalize_condition(text)
                    row["conditions"] = [{
                        "id": item["id"], "parent_evidence_id": item["id"],
                        "condition_id": make_condition_id(item["id"], item.get("revision", ""),
                                                         "extraction-failure:" + normalized),
                        "revision": item.get("revision", ""), "text": normalized,
                        "source_text": normalized, "critical": True,
                        "critical_kind": critical_kind(text) or "constraint",
                        "locator": dict(item.get("locator") or {}),
                        "method": item.get("method"), "language": item.get("language"),
                        "extraction_failed": True,
                        "supporting_evidence_ids": [item.get("id")],
                    }]
                row["condition_ids"] = [condition["condition_id"] for condition in row["conditions"]]
            seen[key] = row
            yield row


def batches(rows, fits):
    """Return whole excerpts in order and explicitly enumerate any oversize excerpt."""
    current, result, oversized = [], [], []
    for row in rows:
        if not fits(current + [row]):
            if current:
                result.append(current)
                current = []
            if not fits([row]):
                oversized.append(row)
                continue
        current.append(row)
    if current:
        result.append(current)
    return result, oversized
