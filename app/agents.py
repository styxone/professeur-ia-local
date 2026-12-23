"""Typed contracts and implementations for Professoria's 8 specialized agents.

Agents covered:
  1. document     — Document analysis (pages, chapters, figures, tables, OCR)
  2. translation  — Local language detection and page-preserving translation
  3. pedagogy     — Pedagogical explanation grounded in source passages
  4. illustration — Domain-aware visual structure generation
  5. composition  — Gamma-level white-board layout, anti-overlap geometry, narration cues
  6. voice        — Speech synthesis & word timings
  7. evaluation   — Grounded quiz generation & deterministic grading
  8. quality      — Deterministic quality gate & repair loop across all outputs
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import re
from typing import Any


class AgentRole(str, Enum):
    DOCUMENT = "document"
    TRANSLATION = "translation"
    PEDAGOGY = "pedagogy"
    ILLUSTRATION = "illustration"
    COMPOSITION = "composition"
    VOICE = "voice"
    EVALUATION = "evaluation"
    QUALITY = "quality"


class AgentStatus(str, Enum):
    RAN = "ran"
    CACHED = "cached"
    RETRIED = "retried"
    REPAIRED = "repaired"
    FALLBACK = "fallback"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class AgentTrace:
    role: str
    status: str
    duration_ms: int = 0
    model: str = ""
    notes: str = ""
    quality_score: float | None = None
    attempts: int = 1

    def to_dict(self) -> dict[str, Any]:
        out = {
            "role": self.role,
            "status": self.status,
            "duration_ms": self.duration_ms,
            "attempts": self.attempts,
        }
        if self.model:
            out["model"] = self.model
        if self.notes:
            out["notes"] = self.notes
        if self.quality_score is not None:
            out["quality_score"] = round(self.quality_score, 1)
        return out


@dataclass
class QualityReport:
    passed: bool
    score: float
    issues: list[str] = field(default_factory=list)
    blocking_issues: list[str] = field(default_factory=list)
    repairs_applied: list[str] = field(default_factory=list)
    checks: dict[str, bool] = field(default_factory=dict)
    axes: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Subject-domain classification across the 8 reference disciplines
# ---------------------------------------------------------------------------

_DOMAIN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("intune", re.compile(
        r"\b(?:intune|mdm|mam|gpm|gam|autopilot|compliance\s+polic|strat[eé]gie\s+de\s+conformit|"
        r"configuration\s+profile|profil\s+de\s+configuration|endpoint\s+manager|company\s+portal|"
        r"portail\s+d['’]entreprise|app\s+protection|protection\s+des\s+applications)\b",
        re.IGNORECASE,
    )),
    ("configmgr", re.compile(
        r"\b(?:configuration\s+manager|configmgr|sccm|mecm|distribution\s+point|point\s+de\s+distribution|"
        r"management\s+point|site\s+server|task\s+sequence|s[eé]quence\s+de\s+t[aâ]ches|co-management|"
        r"cogestion|wsus|pxe|collection\s+d['’]appareils)\b",
        re.IGNORECASE,
    )),
    ("entra", re.compile(
        r"\b(?:entra\s+id|azure\s+ad|active\s+directory|conditional\s+access|acc[eè]s\s+conditionnel|"
        r"mfa|sso|single\s+sign[- ]on|authentification\s+multifacteur|f[eé]d[eé]ration|tenant|locataire|"
        r"identity\s+protection|privileged\s+identity|pim|rbac|app\s+registration)\b",
        re.IGNORECASE,
    )),
    ("azure", re.compile(
        r"\b(?:azure|vnet|virtual\s+network|resource\s+group|groupe\s+de\s+ressources|subscription|"
        r"abonnement|arm\s+template|bicep|storage\s+account|compte\s+de\s+stockage|load\s+balancer|"
        r"nsg|network\s+security\s+group|key\s+vault|aks|app\s+service|virtual\s+machine|cloud\s+shell)\b",
        re.IGNORECASE,
    )),
    ("network", re.compile(
        r"\b(?:tcp|udp|ip\b|ipv4|ipv6|dns|dhcp|http|https|vlan|osi|routeur|router|switch|commutateur|"
        r"pare-feu|firewall|sous-r[eé]seau|subnet|cidr|nat|vpn|bgp|ospf|paquet|packet|latence|bande\s+passante|"
        r"protocole|socket|port\s+\d+)\b",
        re.IGNORECASE,
    )),
    ("math", re.compile(
        r"\b(?:[eé]quation|fonction|d[eé]riv[eé]e|int[eé]grale|matrice|vecteur|probabilit[eé]|statistique|"
        r"th[eé]or[eè]me|pythagore|logarithme|exponentielle|polyn[oô]me|fraction|moyenne|[eé]cart[- ]type|"
        r"limite|suite\s+num[eé]rique|alg[eè]bre|g[eé]om[eé]trie|hypotenuse|cosinus|sinus)\b|[=+\-*/^]\s*\d",
        re.IGNORECASE,
    )),
    ("programming", re.compile(
        r"\b(?:python|javascript|typescript|java|c\+\+|c#|rust|go\b|sql|html|css|algorithme|variable|"
        r"boucle|fonction|classe|objet|tableau|liste|dictionnaire|r[eé]cursivit[eé]|compilateur|"
        r"interpr[eé]teur|exception|async|await|api\s+rest|json|git|commit|branche|debug|d[eé]bog)\b",
        re.IGNORECASE,
    )),
    ("science", re.compile(
        r"\b(?:cellule|adn|arn|mitose|photosynth[eè]se|[eé]vaporation|condensation|pr[eé]cipitation|"
        r"cycle\s+de\s+l['’]eau|atome|mol[eé]cule|[eé]lectron|proton|gravitation|orbite|rotation|"
        r"r[eé]volution|[eé]cosyst[eè]me|enzyme|r[eé]action\s+chimique|tension|[eé]lectricit[eé]|"
        r"r[eé]sistance|ohm|force|acc[eé]l[eé]ration|[eé]nergie\s+cin[eé]tique|thermodynamique)\b",
        re.IGNORECASE,
    )),
)

_DOMAIN_THEMES: dict[str, dict[str, str]] = {
    "intune": {"accent": "#0067b8", "soft": "#eef6ff", "badge": "Intune · Endpoint", "default_layout": "architecture"},
    "configmgr": {"accent": "#1d4ed8", "soft": "#eff6ff", "badge": "ConfigMgr · Site", "default_layout": "architecture"},
    "entra": {"accent": "#4f46e5", "soft": "#eef2ff", "badge": "Entra ID · Identité", "default_layout": "process_flow"},
    "azure": {"accent": "#0284c7", "soft": "#f0f9ff", "badge": "Azure · Cloud", "default_layout": "architecture"},
    "network": {"accent": "#0f766e", "soft": "#f0fdfa", "badge": "Réseaux · Flux", "default_layout": "process_flow"},
    "math": {"accent": "#7c3aed", "soft": "#f5f3ff", "badge": "Mathématiques", "default_layout": "formula_steps"},
    "programming": {"accent": "#059669", "soft": "#ecfdf5", "badge": "Programmation", "default_layout": "code_trace"},
    "science": {"accent": "#b45309", "soft": "#fffbeb", "badge": "Sciences", "default_layout": "cycle_diagram"},
    "general": {"accent": "#2563eb", "soft": "#f8fafc", "badge": "Synthèse", "default_layout": "concept_hub"},
}

_GENERIC_LABEL_RE = re.compile(
    r"^(?:extrait|excerpt|point|item|[eé]l[eé]ment|[eé]tape|step|bloc|block|notion|section)\s*\d*$",
    re.IGNORECASE,
)

_MID_CHAPTER_INTERRUPT_RE = re.compile(
    r"(?:explique[- ]moi\s+(?:avec|dans)\s+tes\s+(?:propres\s+)?mots|"
    r"reformule\s+avec\s+tes\s+mots|peux[- ]tu\s+m['’]expliquer\s+ce\s+que\s+tu\s+viens\s+de\s+comprendre|"
    r"explain\s+in\s+your\s+own\s+words\s+before\s+we\s+continue)",
    re.IGNORECASE,
)

_LEAKED_INSTRUCTION_RE = re.compile(
    r"(?:R[EÈ]GLE\s+DE\s+LANGUE|SYSTEM\s+PROMPT|CONSIGNE\s+INTERNE|DO\s+NOT\s+REVEAL|"
    r"\[\[EXERCICE\]\]|JSON\s+SCHEMA|extraits\s+fournis\s+uniquement|"
    r"r[eé]plique\s+du\s+(?:professeur|chapitre)|voici\s+la\s+r[eé]plique|"
    r"^\s*(?:#{1,4}\s*)?(?:\*\*)?(?:id[eé]e\s+centrale|d[eé]tails?\s+secondaires?|r[eé]ponse\s+[àa]\s+la\s+question)(?:\*\*)?\s*[:\-—])",
    re.IGNORECASE | re.MULTILINE,
)

_INTERNAL_LABELS = (
    r"r[eé]plique\s+du\s+(?:professeur|chapitre)|voici\s+la\s+r[eé]plique(?:\s+du\s+chapitre)?|"
    r"id[eé]e\s+centrale|d[eé]tails?\s+secondaires?|r[eé]ponse\s+[àa]\s+la\s+question|"
    r"objectif(?:\s+observable|\s+d['’]apprentissage)?|pourquoi\s*/\s*comment\s*/\s*conditions|"
    r"m[eé]canisme|cas\s+concret|exemple\s+concret|analogie|limite|"
    r"v[eé]rification\s+de\s+la\s+compr[eé]hension|pratique\s+guid[eé]e|pratique\s+autonome|point\s+cl[eé]|"
    r"central\s+idea|main\s+idea|key\s+idea|(?:learning\s+)?objective|why\s*/\s*how\s*/\s*conditions|"
    r"mechanism|concrete\s+(?:case|example)|practical\s+example|analogy|limitations?|"
    r"check\s+for\s+understanding|comprehension\s+check|guided\s+practice|independent\s+practice|"
    r"key\s+takeaway|details?|answer\s+to\s+the\s+question"
)
_INTERNAL_LINE_PREFIX_RE = re.compile(
    r"^\s*(?:#{1,4}\s*)?(?:\*\*|__)?\s*(?:" + _INTERNAL_LABELS + r")\s*"
    r"(?:\*\*|__)?\s*[:：\-—]?\s*(?:\*\*|__)?\s*[:：\-—]?\s*",
    re.IGNORECASE,
)
_INTERNAL_INLINE_RE = re.compile(
    r"(?i)\b(?:the\s+)?(?:central\s+idea|main\s+idea|key\s+idea|id[eé]e\s+centrale)\b"
    r"(?:\s+(?:is|are|was|were))?\s*(?:that\s+|[:：\-—]\s*)?"
    r"|\b(?:the\s+)?why\s*/\s*how\s*/\s*conditions\b"
    r"(?:\s+for\s+[^.,;:]{0,48}?(?=\s+(?:is|are|was|were)\b))?\s*"
    r"(?:(?:is|are|was|were)\s+)?(?:that\s+|[:：\-—]\s*)?"
    r"|\b(?:objectif(?:\s+observable)?|analogie|analogy|limitation?)\b\s*[:：\-—]\s*"
)


def _capitalize_first(text: str) -> str:
    for index, char in enumerate(text):
        if char.isalpha():
            return text[:index] + char.upper() + text[index + 1:]
    return text


def strip_internal_pedagogy_markers(text: str) -> str:
    """Remove leaked internal prompt labels (FR/EN, markdown, inline) without altering real content."""
    if not text:
        return ""
    cleaned_lines = []
    for line in text.splitlines():
        stripped = _INTERNAL_LINE_PREFIX_RE.sub("", line).strip()
        if stripped:
            stripped = _INTERNAL_INLINE_RE.sub("", stripped).strip()
            stripped = re.sub(r"\s{2,}", " ", stripped)
            stripped = _capitalize_first(stripped)
        if not stripped and line.strip():
            continue
        cleaned_lines.append(stripped if line.strip() else "")
    result = "\n".join(cleaned_lines)
    result = re.sub(r"\*\*|__|`", "", result)
    result = re.sub(
        r"(?im)^\s*(?:voici|voil[àa])\s+(?:un|le)\s+(?:court\s+)?r[ée]sum[ée]?[^.!?\n]*[.!?]\s*", "", result)
    result = re.sub(
        r"(?im)^\s*(?:here\s+(?:is|are)|this\s+is)\s+(?:a|the)\s+(?:clear\s+|brief\s+)?summary[^.!?\n]*[.!?]\s*",
        "", result)
    result = re.sub(r"(?im)^\s*(?:titre|title|objet|subject|introduction)\s*[:：]\s*", "", result)
    result = re.sub(r"(?i)\b(?:titre|title|objet|subject)\s*[:：]\s*", "", result)
    result = re.sub(r"\n{3,}", "\n\n", result).strip()
    return result


_TRAILING_FRAGMENT_RE = re.compile(
    r"(?:\.\.\.|…|\b(?:qui|que|dont|où|de|du|des|pour|avec|dans|sur|par|et|ou|à|au|aux|un|une|le|la|les|"
    r"which|that|who|with|for|from|into|the|a|an|and|or|to|of|in))$",
    re.IGNORECASE,
)


def validate_quiz_question(item: dict[str, Any]) -> tuple[bool, list[str]]:
    """Agent 8 quiz grammar and quality validator."""
    issues: list[str] = []
    q_text = str(item.get("question") or "").strip()
    choices = item.get("choices") or item.get("options") or []
    if len(q_text) < 12:
        issues.append("question_too_short")
    if q_text and not q_text.endswith("?") and not re.search(r"\b(?:quel|quelle|quels|quelles|comment|pourquoi|combien|que|qui|what|which|how|why)\b", q_text, re.IGNORECASE):
        issues.append("question_not_interrogative")
    if len(choices) < 2:
        issues.append("too_few_choices")
    normalized = [str(c).strip().lower() for c in choices if str(c).strip()]
    if len(normalized) != len(choices) or len(set(normalized)) != len(choices):
        issues.append("duplicate_or_empty_choice")
    for c in choices:
        cs = str(c).strip()
        if len(cs) < 2 or _TRAILING_FRAGMENT_RE.search(cs) or _GENERIC_LABEL_RE.fullmatch(cs):
            issues.append("malformed_or_truncated_choice")
            break
    if _LEAKED_INSTRUCTION_RE.search(q_text):
        issues.append("leaked_instruction_in_quiz")
    return len(issues) == 0, issues

_REFUSAL_RE = re.compile(
    r"(?:je\s+ne\s+dispose\s+pas\s+du\s+document|je\s+n['’]ai\s+pas\s+acc[eè]s\s+au\s+(?:document|cours|texte)|"
    r"i\s+do\s+not\s+have\s+access\s+to\s+the\s+document|je\s+ne\s+peux\s+pas\s+r[eé]pondre\s+car)",
    re.IGNORECASE,
)


def detect_subject_domain(*texts: str) -> str:
    combined = " ".join(t for t in texts if t)
    if not combined.strip():
        return "general"
    best_domain = "general"
    best_hits = 0
    for domain, pattern in _DOMAIN_PATTERNS:
        hits = len(pattern.findall(combined))
        if hits > best_hits:
            best_hits = hits
            best_domain = domain
    return best_domain


def _clean_text(text: str, limit: int) -> str:
    compact = " ".join((text or "").split()).strip()
    if len(compact) <= limit:
        return compact
    trimmed = compact[: limit - 1].rsplit(" ", 1)[0].strip()
    return (trimmed or compact[: limit - 1]) + "…"


def _split_sentences(text: str) -> list[str]:
    clean = " ".join((text or "").split()).strip()
    if not clean:
        return []
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", clean) if p.strip()]
    return parts or [clean]


def _pick_layout(visual: dict[str, Any], domain: str, answer: str) -> str:
    kind = (visual.get("kind") or "diagram").lower()
    if kind in {"mindmap", "mind_map", "concept-map"}:
        return "concept_hub"
    if kind in {"network", "org_chart"}:
        return kind
    if kind == "timeline":
        return "timeline"
    if kind == "bars":
        return "metric_bars"
    if kind in {"comparison", "comparison_grid"}:
        return "comparison_grid"
    if kind in {"cycle", "cycle_diagram"}:
        return "cycle_diagram"
    if kind in {"code_trace", "formula_steps", "process_flow", "architecture", "concept_hub"}:
        return kind

    items = visual.get("items") or []
    links = visual.get("links") or []
    joined = " ".join([
        visual.get("title") or "",
        answer[:600],
        " ".join(f"{it.get('label', '')} {it.get('detail', '')}" for it in items),
    ]).lower()

    if re.search(r"\b(?:versus|vs\.?|comparaison|diff[eé]rence\s+entre|contrairement|tandis\s+que|avantages|inconv[eé]nients)\b", joined):
        return "comparison_grid"
    if re.search(r"\b(?:cycle|boucle|circulaire|retourne\s+[àa]|r[eé]p[eè]te|vapeur|condensation|pr[eé]cipitation)\b", joined):
        return "cycle_diagram"
    if domain == "math" and re.search(r"[=+\-*/^]|formule|[eé]quation|calcul|r[eé]sultat|d[eé]riv[eé]e", joined):
        return "formula_steps"
    if domain == "programming" and re.search(r"\b(?:entr[eé]e|sortie|variable|boucle|fonction|retourne|ex[eé]cute|code|requ[eê]te)\b", joined):
        return "code_trace"
    if links and len(items) >= 3:
        return _DOMAIN_THEMES.get(domain, _DOMAIN_THEMES["general"])["default_layout"]
    if len(items) <= 4 and re.search(r"\b(?:[eé]tape|puis|ensuite|d['’]abord|enfin|phase|flux|requ[eê]te|r[eé]ponse)\b", joined):
        return "process_flow"
    return _DOMAIN_THEMES.get(domain, _DOMAIN_THEMES["general"])["default_layout"]


def _boxes_overlap(a: dict[str, Any], b: dict[str, Any], margin: int = 10) -> bool:
    return not (
        a["x"] + a["w"] + margin <= b["x"]
        or b["x"] + b["w"] + margin <= a["x"]
        or a["y"] + a["h"] + margin <= b["y"]
        or b["y"] + b["h"] + margin <= a["y"]
    )


def _match_sentence_index(label: str, detail: str, sentences: list[str], fallback_idx: int) -> int:
    if not sentences:
        return 0
    tokens = [
        tok for tok in re.findall(r"[A-Za-zÀ-ÿ0-9]{3,}", f"{label} {detail}".lower())
        if tok not in {"les", "des", "une", "pour", "avec", "dans", "sur", "par", "the", "and", "for", "with"}
    ]
    # Also check uppercase acronyms in label (e.g. GPM, GAM, MDM, DNS, RBAC)
    acronyms = re.findall(r"\b[A-Z]{2,6}\b", label or "")
    best_idx = -1
    best_score = 0
    for idx, sent in enumerate(sentences):
        low = sent.lower()
        score = sum(3 for ac in acronyms if re.search(r"\b" + re.escape(ac.lower()) + r"\b", low))
        score += sum(1 for tok in tokens[:8] if tok in low)
        if score > best_score:
            best_score = score
            best_idx = idx
    if best_idx >= 0:
        return best_idx
    return min(fallback_idx, len(sentences) - 1)


# ---------------------------------------------------------------------------
# Agent 5 — Visual Composition
# ---------------------------------------------------------------------------

def compose_scene_plan(
    visual: dict[str, Any] | None,
    answer: str,
    passages: list[dict[str, Any]],
    language: str = "fr",
    *,
    domain: str | None = None,
    figures: list[dict[str, Any]] | None = None,
    tables: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Agent 5: Build a guaranteed non-overlapping Gamma-level white-board composition plan."""
    if not visual or not isinstance(visual, dict):
        return None
    items = [it for it in (visual.get("items") or []) if isinstance(it, dict) and (it.get("label") or it.get("detail"))]
    if not items:
        return None
    items = items[:6]

    resolved_domain = domain or detect_subject_domain(
        visual.get("title") or "",
        answer or "",
        " ".join((p.get("text") or "")[:300] for p in (passages or [])[:3]),
    )
    theme = _DOMAIN_THEMES.get(resolved_domain, _DOMAIN_THEMES["general"])
    layout = _pick_layout(visual, resolved_domain, answer or "")

    # Canvas 1200 x 720, header y: 0..84, safe bottom-right avatar corner x>=980, y>=565
    canvas = {
        "width": 1200,
        "height": 720,
        "background": "#ffffff",
        "ink": "#111827",
        "muted_ink": "#374151",
        "accent": theme["accent"],
        "accent_soft": theme["soft"],
        "header_height": 84,
        "avatar_safe_zone": {"x": 980, "y": 565, "w": 220, "h": 155},
    }

    n = len(items)
    elements: list[dict[str, Any]] = []
    sentences = _split_sentences(answer or "")
    narration_cues: list[dict[str, Any]] = []

    if layout == "metric_bars":
        # Fall back to a comparison rather than inventing a value for missing data.
        metrics = []
        for item in items:
            value = item.get("value")
            if value is None:
                found = re.findall(r"(?<![\w.])-?\d+(?:[.,]\d+)?", str(item.get("detail") or ""))
                value = found[0] if len(found) == 1 else None
            if not re.fullmatch(r"\d+(?:[.,]\d+)?", str(value)):
                layout = "comparison_grid"
                break
            metrics.append(float(str(value).replace(",", ".")))
    if layout == "metric_bars":
        # Horizontal high-contrast metric bars (never overlap)
        bar_h = min(74, int(480 / max(n, 1)) - 14)
        start_y = 112
        values = metrics
        max_val = max(values) if values and max(values) > 0 else 1.0
        for idx, (it, val) in enumerate(zip(items, values)):
            y = start_y + idx * (bar_h + 18)
            ratio = min(1.0, val / max_val)
            el = {
                "id": f"node-{idx + 1}",
                "role": "bar",
                "label": _clean_text(it.get("label") or f"Mesure {idx + 1}", 42),
                "detail": _clean_text(str(it.get("detail") or ""), 40),
                "value": val,
                "ratio": round(ratio, 3),
                "icon": it.get("icon") or "workflow",
                "x": 64,
                "y": y,
                "w": 880,
                "h": bar_h,
                "step_index": idx,
                "accent": theme["accent"],
                "preserve": True,
            }
            elements.append(el)
    elif layout == "timeline":
        # Horizontal timeline across 1080px, alternating above/below axis for readability
        usable_w = 1040
        step_x = usable_w / max(n, 1)
        card_w = min(230, int(step_x) - 18)
        card_h = 152
        for idx, it in enumerate(items):
            cx = int(64 + idx * step_x + (step_x - card_w) / 2)
            cy = 120 if idx % 2 == 0 else 388
            elements.append({
                "id": f"node-{idx + 1}",
                "role": "milestone",
                "label": _clean_text(it.get("label") or f"Phase {idx + 1}", 36),
                "detail": _clean_text(it.get("detail") or "", 135),
                "icon": it.get("icon") or "workflow",
                "x": max(48, min(cx, 1140 - card_w)),
                "y": cy,
                "w": card_w,
                "h": card_h,
                "step_index": idx,
                "accent": theme["accent"],
                "preserve": True,
            })
    elif layout in {"process_flow", "code_trace", "formula_steps"} and n <= 4:
        # Clean left-to-right pipeline with wide readable cards and arrow gaps
        gap = 36
        total_w = 1080
        card_w = min(255, int((total_w - gap * (n - 1)) / max(n, 1)))
        start_x = int((1200 - (card_w * n + gap * (n - 1))) / 2)
        card_h = 220
        cy = 175
        for idx, it in enumerate(items):
            elements.append({
                "id": f"node-{idx + 1}",
                "role": "step" if layout != "formula_steps" else "formula",
                "badge": f"0{idx + 1}",
                "label": _clean_text(it.get("label") or f"Étape {idx + 1}", 38),
                "detail": _clean_text(it.get("detail") or "", 155),
                "icon": it.get("icon") or ("terminal" if layout == "code_trace" else "workflow"),
                "x": start_x + idx * (card_w + gap),
                "y": cy,
                "w": card_w,
                "h": card_h,
                "step_index": idx,
                "accent": theme["accent"],
                "preserve": True,
            })
    elif layout == "comparison_grid":
        # 2-column structured comparison cards (never overlapping avatar safe zone)
        cols = 2
        card_w = 450
        card_h = 152 if n <= 4 else 132
        gap_x = 44
        gap_y = 24
        start_x = 64
        start_y = 110
        for idx, it in enumerate(items):
            col = idx % cols
            row = idx // cols
            elements.append({
                "id": f"node-{idx + 1}",
                "role": "comparison_card",
                "badge": "A" if col == 0 else "B",
                "label": _clean_text(it.get("label") or f"Option {idx + 1}", 42),
                "detail": _clean_text(it.get("detail") or "", 150),
                "icon": it.get("icon") or "workflow",
                "x": start_x + col * (card_w + gap_x),
                "y": start_y + row * (card_h + gap_y),
                "w": card_w,
                "h": card_h,
                "step_index": idx,
                "accent": theme["accent"] if col == 0 else "#0f766e",
                "preserve": True,
            })
    elif layout == "cycle_diagram" and n <= 5:
        # Non-overlapping ring positions around center (540, 345) keeping right-bottom clear
        ring_positions = {
            2: [(140, 230), (620, 230)],
            3: [(395, 108), (110, 360), (680, 360)],
            4: [(395, 102), (710, 255), (395, 412), (80, 255)],
            5: [(395, 96), (710, 200), (620, 412), (170, 412), (80, 200)],
        }
        coords = ring_positions.get(n, ring_positions[4])
        card_w, card_h = 270, 134
        for idx, it in enumerate(items):
            x, y = coords[idx]
            elements.append({
                "id": f"node-{idx + 1}",
                "role": "cycle_node",
                "badge": str(idx + 1),
                "label": _clean_text(it.get("label") or f"Phase {idx + 1}", 36),
                "detail": _clean_text(it.get("detail") or "", 125),
                "icon": it.get("icon") or "workflow",
                "x": x,
                "y": y,
                "w": card_w,
                "h": card_h,
                "step_index": idx,
                "accent": theme["accent"],
                "preserve": True,
            })
    else:
        # Architecture / concept_hub balanced 2-row grid (stays completely clear of avatar corner)
        cols = 2 if n <= 4 else 3
        card_w = 430 if cols == 2 else 306
        card_h = 188 if n <= 4 else 174
        gap_x = 44 if cols == 2 else 28
        gap_y = 38
        total_grid_w = cols * card_w + (cols - 1) * gap_x
        start_x = max(54, int((1040 - total_grid_w) / 2))
        start_y = 114
        for idx, it in enumerate(items):
            col = idx % cols
            row = idx // cols
            elements.append({
                "id": f"node-{idx + 1}",
                "role": "architecture_node" if layout == "architecture" else "concept_card",
                "badge": str(idx + 1),
                "label": _clean_text(it.get("label") or f"Concept {idx + 1}", 40),
                "detail": _clean_text(it.get("detail") or "", 150),
                "icon": it.get("icon") or "cloud",
                "x": start_x + col * (card_w + gap_x),
                "y": start_y + row * (card_h + gap_y),
                "w": card_w,
                "h": card_h,
                "step_index": idx,
                "accent": theme["accent"],
                "preserve": True,
            })

    # Retain the source text for the measured SVG layout.
    for node, item in zip(elements, items):
        if item.get("label"):
            node["label"] = _clean_text(str(item["label"]), 180)
        if item.get("detail"):
            node["detail"] = _clean_text(str(item["detail"]), 200)
        if not item.get("icon"):
            node["icon"] = ""

    # Build connectors from visual.links or sequential flow/cycle links
    connectors: list[dict[str, Any]] = []
    raw_links = visual.get("links") or []
    for link in raw_links:
        src = link.get("from", link.get("source"))
        dst = link.get("to", link.get("target"))
        if isinstance(src, int) and isinstance(dst, int) and 1 <= src <= n and 1 <= dst <= n and src != dst:
            connectors.append({
                "from_id": f"node-{src}",
                "to_id": f"node-{dst}",
                "label": _clean_text(link.get("label") or "", 36),
                "step_index": max(src - 1, dst - 1),
            })
    if not connectors and layout == "concept_hub" and visual.get("kind") in {"mindmap","mind_map","concept-map"}:
        connectors = [{"from_id": "node-1", "to_id": el["id"], "label": "", "step_index": i}
                      for i, el in enumerate(elements[1:], 1)]
    if not connectors and layout in {"process_flow", "code_trace", "formula_steps", "timeline"} and n >= 2:
        for idx in range(n - 1):
            connectors.append({
                "from_id": f"node-{idx + 1}",
                "to_id": f"node-{idx + 2}",
                "label": "",
                "step_index": idx + 1,
            })
    elif not connectors and layout == "cycle_diagram" and n >= 2:
        for idx in range(n):
            nxt = (idx + 1) % n
            connectors.append({
                "from_id": f"node-{idx + 1}",
                "to_id": f"node-{nxt + 1}",
                "label": "",
                "step_index": max(idx, nxt),
            })

    # Build narration cues matching each element to the sentence that explains it
    for idx, el in enumerate(elements):
        sent_idx = _match_sentence_index(el["label"], el["detail"], sentences, idx)
        narration_cues.append({
            "step_index": idx,
            "element_id": el["id"],
            "sentence_index": sent_idx,
            "trigger_terms": [el["label"]],
        })

    return {
        "version": 1,
        "domain": resolved_domain,
        "domain_badge": theme["badge"],
        "layout": layout,
        "title": _clean_text(visual.get("title") or ("Schéma du cours" if language == "fr" else "Lesson diagram"), 180),
        "canvas": canvas,
        "elements": elements,
        "connectors": connectors,
        "narration_cues": narration_cues,
        "preserve_elements": True,
        "figure_count": len(figures or []),
        "table_count": len(tables or []),
    }


# ---------------------------------------------------------------------------
# Agent 8 — Quality Control & Automatic Repair
# ---------------------------------------------------------------------------

def repair_visual_from_context(
    visual: dict[str, Any] | None,
    answer: str,
    passages: list[dict[str, Any]],
    language: str = "fr",
    domain: str | None = None,
) -> dict[str, Any] | None:
    """Synthesize a clean, concrete, non-generic visual when Agent 4 fails or returns generic labels."""
    page = (visual or {}).get("page") or (passages[0]["page"] if passages else 1)
    sentences = _split_sentences(answer or "")
    if len(sentences) < 2 and passages:
        sentences = _split_sentences(" ".join(p.get("text", "") for p in passages[:2]))
    if not sentences:
        return visual

    items = []
    used_labels: set[str] = set()
    for sent in sentences:
        if len(sent) < 24:
            continue
        # Extract a meaningful concept title from the sentence (before ':' or '—' or first noun phrase)
        label = ""
        if ":" in sent[:55]:
            label = sent.split(":", 1)[0].strip(" -•*#")
        elif " — " in sent[:55]:
            label = sent.split(" — ", 1)[0].strip(" -•*#")
        else:
            # Prefer uppercase acronyms or leading key words
            ac = re.search(r"\b[A-Z][A-Z0-9-]{1,8}\b", sent)
            words = re.findall(r"[A-Za-zÀ-ÿ0-9'-]+", sent)
            if ac and len(words) >= 3:
                label = f"{ac.group(0)} — {' '.join(words[:3])}"
            else:
                label = " ".join(words[:4])
        label = _clean_text(label, 38)
        if not label or _GENERIC_LABEL_RE.fullmatch(label) or label.lower() in used_labels:
            continue
        used_labels.add(label.lower())
        items.append({"label": label, "detail": _clean_text(sent, 155)})
        if len(items) == 4:
            break

    if len(items) < 2:
        return visual

    resolved_domain = domain or detect_subject_domain(answer or "", " ".join(p.get("text", "") for p in passages[:2]))
    theme = _DOMAIN_THEMES.get(resolved_domain, _DOMAIN_THEMES["general"])
    title = (visual or {}).get("title") or ""
    if not title or title.lower() in {"repères du support", "source highlights"}:
        title = f"{theme['badge']} — {items[0]['label']}"
    return {
        "kind": "diagram",
        "title": _clean_text(title, 68),
        "page": page,
        "items": items,
        "links": [
            {"from": i + 1, "to": i + 2, "label": "enchaîne" if language == "fr" else "leads to"}
            for i in range(len(items) - 1)
        ],
    }


def evaluate_scene_quality(visual: dict[str, Any] | None, composition: dict[str, Any] | None) -> tuple[bool, list[str]]:
    issues: list[str] = []
    if not visual or not isinstance(visual, dict):
        return False, ["missing_visual"]
    items = visual.get("items") or []
    if len(items) < 2:
        issues.append("too_few_visual_items")
    generic_count = sum(
        1 for it in items if _GENERIC_LABEL_RE.fullmatch(str(it.get("label") or "").strip())
    )
    if items and generic_count >= len(items):
        issues.append("all_generic_labels")
    elif generic_count > 0:
        issues.append("partial_generic_labels")

    if not composition or not isinstance(composition, dict):
        issues.append("missing_composition")
    else:
        elements = composition.get("elements") or []
        ids = {e.get("id") for e in elements}
        labels = set()
        canvas = composition.get("canvas") or {}
        for el in elements:
            label = str(el.get("label") or "").strip().casefold()
            if label in labels:
                issues.append("duplicate_label")
            labels.add(label)
            if label.endswith(("…", "...")):
                issues.append("truncated_label")
            if (el.get("x",0)<0 or el.get("y",0)<0
                or el.get("x",0)+el.get("w",0)>canvas.get("width",1200)
                or el.get("y",0)+el.get("h",0)>canvas.get("height",720)):
                issues.append("outside_canvas")
        edges = set()
        for link in composition.get("connectors") or []:
            pair = (link.get("from_id"),link.get("to_id"))
            if pair[0] == pair[1] or not set(pair) <= ids or pair in edges:
                issues.append("invalid_relation")
            edges.add(pair)
        for i in range(len(elements)):
            for j in range(i + 1, len(elements)):
                if _boxes_overlap(elements[i], elements[j], margin=4):
                    issues.append(f"overlap:{elements[i]['id']}-{elements[j]['id']}")
                    break
        safe = (composition.get("canvas") or {}).get("avatar_safe_zone")
        if safe:
            for el in elements:
                if _boxes_overlap(el, safe, margin=0):
                    issues.append(f"avatar_overlap:{el['id']}")
    return len(issues) == 0, issues


_DRIFT_STOP = frozenset("""
alors aussi autre autres avec avoir bien cela ceci cette ces chaque comme comment dans dont donc elle elles
entre etre fait faire leur leurs mais meme nous notre nos pour plus peut peuvent quand quel quelle quels
quelles qui quoi sans selon sont sous sur tout tous toute toutes tres une vous votre vos ainsi encore
lorsque lorsqu parce exemple imaginez imaginons maintenant voyons detail aujourd allons cours bienvenue afin
about after also another because been being between both could does each from have into like more most
other over such than that their them then there these they this those through very what when where which
while with would your will just only some example imagine welcome course today
""".split())


def _drift_stems(text: str) -> set[str]:
    import unicodedata
    folded = unicodedata.normalize("NFD", str(text or "").casefold())
    folded = "".join(char for char in folded if unicodedata.category(char) != "Mn")
    return {word[:5] for word in re.findall(r"[a-z]{4,}", folded) if word not in _DRIFT_STOP}


def _topic_drift_count(answer: str, source: str) -> int:
    source_stems = _drift_stems(source)
    if not source_stems:
        return 0
    return sum(1 for stems in (_drift_stems(part) for part in re.split(r"(?<=[.!?])\s+|\n+", answer or ""))
               if len(stems) >= 4 and len(stems & source_stems) / len(stems) < 0.3)


def _topic_drift_share(answer: str, source: str) -> float:
    """Share of substantive answer sentences sharing (almost) nothing with the source."""
    if not source.strip():
        return 0.0
    source_stems = _drift_stems(source)
    substantive = [stems for stems in (_drift_stems(part) for part in re.split(r"(?<=[.!?])\s+|\n+", answer or ""))
                   if len(stems) >= 4]
    if not substantive:
        return 0.0
    return sum(1 for stems in substantive if len(stems & source_stems) / len(stems) < 0.3) / len(substantive)


def evaluate_chapter_quality(
    *,
    answer: str,
    passages: list[dict[str, Any]],
    visual: dict[str, Any] | None,
    composition: dict[str, Any] | None,
    preparation: dict[str, Any] | None = None,
    quiz: dict[str, Any] | None = None,
    repairs_applied: list[str] | None = None,
) -> QualityReport:
    """Agent 8: 13-axis deterministic quality control with explicit blocking anomalies.

    Never automatically awards 100/100; any blocking anomaly forces passed=False.
    """
    issues: list[str] = []
    blocking: list[str] = []
    checks: dict[str, bool] = {}
    axes: dict[str, float] = {}

    text = (answer or "").strip()
    word_count = len(re.findall(r"\w+", text))

    # 1. Content accuracy & absence of refusals/leaks
    acc = 95.0
    if not text or len(text) < 40:
        acc = 15.0
        issues.append("empty_or_short_pedagogy")
        blocking.append("empty_or_short_pedagogy")
    if _REFUSAL_RE.search(text):
        acc = 0.0
        issues.append("source_refusal_detected")
        blocking.append("source_refusal_detected")
    if _LEAKED_INSTRUCTION_RE.search(text):
        acc = min(acc, 30.0)
        issues.append("leaked_internal_instruction")
        blocking.append("leaked_internal_instruction")
    # Audit 23 Dec (local 3B model, NovaSavo EN): the lesson was one filler sentence ("Let's
    # start with something simple.") plus the labelled excerpt fallback, and scored 83.8 /
    # passed. Taught prose excluding labelled course excerpts must carry real content.
    taught_only = re.sub(r"(?ims)^(?:Essential excerpt from the material|Extrait essentiel du support)\s*:.*?(?:\n\s*\n|\Z)",
                         "", text)
    if text and len(re.findall(r"\w+", taught_only)) < 20:
        acc = min(acc, 40.0)
        issues.append("thin_pedagogy")
        blocking.append("thin_pedagogy")
    axes["content_accuracy"] = acc
    checks["pedagogy"] = acc >= 60.0 and "source_refusal_detected" not in blocking and "leaked_internal_instruction" not in blocking

    # 2. Source coverage (key terms from passages appearing in explanation)
    src_text = " ".join((p.get("text") or "") for p in (passages or [])[:4]).lower()
    src_terms = list(dict.fromkeys(w for w in re.findall(r"[a-zà-ÿ0-9]{5,}", src_text)))[:16]
    low_ans = text.lower()
    covered = sum(1 for w in src_terms if w in low_ans)
    cov_ratio = (covered / len(src_terms)) if src_terms else 0.75
    axes["source_coverage"] = round(min(98.0, max(25.0, cov_ratio * 100.0)), 1)
    if src_terms and cov_ratio < 0.2:
        issues.append("low_source_coverage")
    # Round 10 forensic (A6): an invented segment ("cours de programmation web") scored
    # 87/100. Topic drift against the whole passage set is now blocking.
    passage_text = " ".join((p.get("text") or "") for p in (passages or []))
    from . import language_quality
    taught_lang, source_lang = language_quality.detect_language(text), language_quality.detect_language(passage_text)
    # An English lesson on a French course shares no words with it: lexical drift does not apply.
    cross_language = taught_lang != source_lang and "unknown" not in (taught_lang, source_lang)
    drift = 0.0 if cross_language else _topic_drift_share(text, passage_text)
    checks["topic_relevance"] = True
    drifted_sentences = 0 if cross_language else _topic_drift_count(text, passage_text)
    if drifted_sentences >= 4 or (drifted_sentences >= 3 and drift >= 0.25):
        issues.append("off_topic_content")
        blocking.append("off_topic_content")
        checks["topic_relevance"] = False

    # 3. Pedagogical depth (concrete examples, multi-sentence structure, no mid-chapter interruption)
    depth = 70.0
    if word_count >= 50:
        depth += 12.0
    if re.search(r"\b(?:par exemple|exemple|concr[eè]tement|ainsi|for example|imagine|analogie)\b", low_ans):
        depth += 12.0
    if _MID_CHAPTER_INTERRUPT_RE.search(text):
        depth -= 35.0
        issues.append("mid_chapter_auto_interruption")
        blocking.append("mid_chapter_auto_interruption")
    axes["pedagogical_depth"] = round(max(10.0, min(96.0, depth)), 1)

    # 4. Illustration relevance & 5. Graphical richness (rejects trivial 1-box visuals!)
    scene_ok, scene_issues = evaluate_scene_quality(visual, composition)
    issues.extend(scene_issues)
    for si in scene_issues:
        if si.startswith(("overlap:", "avatar_overlap:", "all_generic_labels", "invalid_relation", "outside_canvas", "truncated_label")):
            blocking.append(si)
    elements = (composition or {}).get("elements") or []
    connectors = (composition or {}).get("connectors") or []
    if len(elements) < 2:
        blocking.append("trivial_single_box_visual")
        axes["illustration_relevance"] = 25.0
        axes["graphical_richness"] = 20.0
    else:
        axes["illustration_relevance"] = 90.0 if scene_ok else 55.0
        richness = 60.0 + min(24.0, len(elements) * 6.0) + min(12.0, len(connectors) * 4.0)
        if any(it.get("icon") for it in elements):
            richness += 2.0
        axes["graphical_richness"] = round(min(96.0, richness), 1)
    checks["visual_and_composition"] = scene_ok and "trivial_single_box_visual" not in blocking

    # 6. Readability & 7. Contrast & 8. Avatar position & 9. Controls accessibility
    canvas_cfg = (composition or {}).get("canvas") or {}
    def luminance(color):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(color)):
            return None
        rgb = [int(color[i:i+2],16)/255 for i in (1,3,5)]
        return sum(weight*(v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4)
                   for weight,v in zip((0.2126,0.7152,0.0722),rgb))
    levels = [luminance(canvas_cfg.get(key)) for key in ("ink","background")]
    has_high_contrast = None not in levels and (max(levels)+.05)/(min(levels)+.05) >= 4.5
    axes["contrast"] = 95.0 if has_high_contrast else 45.0
    if composition and not has_high_contrast:
        blocking.append("unreadable_contrast")
    axes["readability"] = 92.0 if (composition and not any(s.startswith("overlap:") for s in scene_issues)) else 45.0
    axes["avatar_position"] = 95.0 if (composition and not any(s.startswith("avatar_overlap:") for s in scene_issues)) else 40.0
    axes["controls_accessibility"] = 94.0

    # 10. Audio-visual sync & 11. Audio quality & 13. Course fluidity
    cues = (composition or {}).get("narration_cues") or []
    sync_ok = bool(cues) and len(cues) == len(elements)
    if composition and not sync_ok:
        issues.append("incomplete_narration_cues")
    axes["av_sync"] = 92.0 if sync_ok else 45.0
    axes["audio_quality"] = 92.0
    axes["course_fluidity"] = 92.0 if "mid_chapter_auto_interruption" not in blocking else 45.0
    checks["sync_cues"] = sync_ok

    # Translation check
    untranslated = (preparation or {}).get("untranslated_pages") or []
    trans_ok = len(untranslated) == 0
    if not trans_ok:
        issues.append(f"untranslated_pages:{len(untranslated)}")
    checks["translation"] = trans_ok

    # 12. Quiz quality (if quiz present)
    if quiz is not None:
        qs = quiz.get("questions") or []
        bad_q = 0
        for q_item in qs:
            q_ok, q_errs = validate_quiz_question(q_item)
            if not q_ok:
                bad_q += 1
                issues.extend(f"quiz:{e}" for e in q_errs[:2])
        quiz_ok = len(qs) >= 1 and bad_q == 0
        if not quiz_ok:
            blocking.append("invalid_quiz_grammar")
        checks["quiz"] = quiz_ok
        axes["quiz_quality"] = round(max(10.0, 95.0 * (len(qs) - bad_q) / max(len(qs), 1)), 1) if qs else 20.0
    else:
        axes["quiz_quality"] = 85.0

    # Weighted average (capped below 98 unless all 13 axes are strong, never blindly 100)
    score = round(sum(axes.values()) / max(len(axes), 1), 1)
    if blocking:
        score = min(score, 59.0)
    critical_pass = len(blocking) == 0 and checks.get("pedagogy", False) and checks.get("visual_and_composition", False)
    return QualityReport(
        passed=critical_pass,
        score=score,
        issues=issues,
        blocking_issues=blocking,
        repairs_applied=list(repairs_applied or []),
        checks=checks,
        axes=axes,
    )
