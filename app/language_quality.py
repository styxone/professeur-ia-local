"""Final-output bilingual validation for Professoria narrations.

Detects sentences spoken in the wrong language (e.g. French source passages
leaking into an English lesson) while staying silent on technical
terminology, acronyms, product names and short quoted fragments, which carry
no stopword signal and never vote for a language.
"""
import re

WORD = re.compile(r"[A-Za-zÀ-ÿ]+(?:['’-][A-Za-zÀ-ÿ]+)*")
SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
PAGE_REF = re.compile(r"\[(?:Page|p\.)\s*\d+\]", re.I)

FR_STOP = frozenset("""
à au aux avec ce cet cette ces dans de des du elle elles en est et été étaient eux il ils je la le les
leur leurs lui ma mais me même mes moi mon ne nos nous on ou par pas plus pour qu que qui sa sans se
ses son sous sur ta te tes toi ton tu un une vos vous y alors ainsi après avant car comme dont lorsque
où puisque quoique
""".split())

EN_STOP = frozenset("""
a an and are as at be been but by can could did do does for from had has have he her hers him his how i
if in is it its me more my no not of on or our ours she so than that the their theirs them then there
these they this those to too up us was we were what when where which who whom why will with you your yours
""".split())

# A sentence needs at least this many alphabetic tokens before it can be
# classified by stopword density alone; shorter titles/fragments use strong
# markers (interrogatives, article/preposition density) instead of voting.
MIN_TOKENS = 5

# French elisions ("l'affectation", "d'appareils", "qu'est-ce") are strong
# language evidence even when the sentence has few words.
FR_ELISIONS = frozenset({"l", "d", "qu", "s", "n", "j", "m", "t", "c"})
FR_ELISION_RE = re.compile(r"^([a-zà-ÿ]{1,3})['’](.+)$")
FR_ACCENT_RE = re.compile(r"[éèêëàâäçùûüôöîïœæ]", re.I)

FR_MARKERS = frozenset("""
pourquoi comment combien quelle quel quels quelles où quand qui quoi est-ce qu'est-ce qu’est-ce
est ce une un des du le la les et pour avec dans sans ne pas ce cette ces son sa ses il elle ils
elles nous vous je tu on
""".split())

EN_MARKERS = frozenset("""
why how what which who whom whose where when is are was were does do did can could should would
will the and with for of to in on that this these those it its not by from
""".split())

FR_INTERROGATIVE = re.compile(
    r"^(?:pourquoi|comment|qu['’]?est[- ]?ce|est[- ]?ce|combien|quel(?:le)?s?|où|quand|qui|que|quoi)\b", re.I)
EN_INTERROGATIVE = re.compile(
    r"^(?:why|how|what|which|who|whom|whose|where|when|is|are|does|do|did|can|could|should|would|will)\b", re.I)

# Rewrite meta-introductions ("Here is the rewritten lesson in English:",
# "Voici la leçon réécrite en français :", "Lesson:") are not narration.
META_PREAMBLE = re.compile(
    r"^(?:(?:here\s+(?:is|are)|here['’]s|below\s+is|voici|voilà)\b[^\n]{0,140}?"
    r"(?:lesson|answer|text|rewrite|rewritten|translation|réponse|leçon|texte|réécrit(?:e)?|traduction)[^\n]{0,60}?[:：]\s*"
    r"|(?:lesson|leçon)\s*[:：]\s*)",
    re.I,
)
LEADING_OBJECTIVE = re.compile(
    r"^(?:à la fin de (?:cette |ce |l['’])?(?:partie|module|unité|section|leçon|chapitre)\b"
    r"|au terme de (?:cette |ce )?(?:partie|module|unité|section|leçon|chapitre)\b"
    r"|by the end of (?:this |the )?(?:module|unit|section|lesson|chapter|part)\b"
    r"|at the end of (?:this |the )?(?:module|unit|section|lesson|chapter|part)\b)"
    r"[^.!?\n]{0,220}[.!?]\s*",
    re.I,
)


def tokens(text):
    raw = [token.casefold() for token in WORD.findall(PAGE_REF.sub(" ", text or ""))]
    expanded: list[str] = []
    for token in raw:
        match = FR_ELISION_RE.match(token)
        if match and match.group(1) in FR_ELISIONS:
            expanded.extend([match.group(1), match.group(2)])
        else:
            expanded.append(token)
    return expanded


def _french_evidence(text, words, base=0):
    """Function-word + elision + accent evidence for French."""
    elisions = sum(1 for word in words if word in FR_ELISIONS)
    accents = min(2, len(FR_ACCENT_RE.findall(text or "")))
    return base + elisions + accents


def detect_language(text):
    """Return 'fr', 'en' or 'unknown' based on function-word density."""
    words = tokens(text)
    if len(words) < MIN_TOKENS:
        return "unknown"
    en = sum(1 for word in words if word in EN_STOP)
    fr = _french_evidence(text, words, sum(1 for word in words if word in FR_STOP))
    if fr >= 3 and fr >= 2 * en:
        return "fr"
    if en >= 3 and en >= 2 * fr:
        return "en"
    return "unknown"


def _marker_language(text):
    """Classify short phrases/titles using strong language markers.

    Technical terms and acronyms (no markers, no interrogative) stay 'unknown',
    so product names are preserved. French elisions and accents count as strong
    evidence so short French sentences cannot slip into an English lesson.
    """
    words = tokens(text)
    if not words:
        return "unknown"
    en = sum(1 for word in words if word in EN_MARKERS)
    fr = _french_evidence(text, words, sum(1 for word in words if word in FR_MARKERS))
    stripped = (text or "").strip()
    if FR_INTERROGATIVE.match(stripped):
        fr += 2
    if EN_INTERROGATIVE.match(stripped):
        en += 2
    if fr >= 2 and fr >= 2 * en:
        return "fr"
    if en >= 2 and en >= 2 * fr:
        return "en"
    return "unknown"


def sentence_language(sentence):
    words = tokens(sentence)
    if not words:
        return "unknown"
    if len(words) < MIN_TOKENS:
        return _marker_language(sentence)
    detected = detect_language(sentence)
    return detected if detected != "unknown" else _marker_language(sentence)


def foreign_passages(text, language):
    """Sentences clearly written in the other language of the narration.

    Acronyms, product names and short fragments without language markers are
    ignored by construction, so legitimate terminology is preserved. Short
    interrogative titles such as "Pourquoi Microsoft Entra ID ... ?" are
    classified through strong markers.
    """
    foreign = []
    for sentence in SENTENCE.split(text or ""):
        sentence = sentence.strip()
        if not tokens(sentence):
            continue
        if sentence_language(sentence) not in (language, "unknown"):
            foreign.append(sentence)
    return foreign


def keep_target_language(text, language):
    """Return only the sentences that are not in the other language."""
    other = "en" if language == "fr" else "fr"
    kept = []
    for sentence in SENTENCE.split(text or ""):
        sentence = sentence.strip()
        if not sentence or sentence_language(sentence) == other:
            continue
        if not tokens(sentence):
            continue  # citation-only fragment, never standalone narration
        kept.append(sentence)
    return " ".join(kept)


def strip_meta_preamble(text):
    """Remove leading rewrite/translation meta-introductions."""
    if not text:
        return text or ""
    cleaned = str(text).lstrip()
    changed = True
    while changed and cleaned:
        changed = False
        match = META_PREAMBLE.match(cleaned)
        if match:
            cleaned = cleaned[match.end():].lstrip()
            changed = True
            continue
        objective = LEADING_OBJECTIVE.match(cleaned)
        if objective:
            remainder = cleaned[objective.end():].lstrip()
            if tokens(remainder):
                cleaned = remainder
                changed = True
    return cleaned


def validate_narration_language(text, language):
    """Return (ok, foreign_sentences) for a final narration."""
    foreign = foreign_passages(text, language)
    return (not foreign), foreign
