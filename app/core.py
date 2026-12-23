"""Shared document and model operations for the application routers."""
import os
import re
import unicodedata
import uuid
from collections import Counter

from fastapi import HTTPException

from . import media, model, storage, study_store

STOP = {'avec','dans','pour','quel','quelle','quels','quelles','comment','est','une','les','des','sur','qui','que','quoi','par','aux','the','and','what','this','vous','nous','plus','cours'}

def _fold(text):
    return "".join(ch for ch in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(ch))

def tokens(text):
    return [w for w in re.findall(r'\w+', _fold(text)) if len(w)>2 and w not in STOP]

# Agent 2 (owner decision 2026-12-22, every course): passages follow the structure of the
# course, like a teacher who splits a chapter into parts. They break at headings, then at
# paragraphs, then at sentences; never inside a sentence or a word. Each passage keeps its
# page, its section title and its exact offsets in the page text, so the page is rebuilt
# without loss (page_texts) and the overlap is one whole sentence instead of 180 characters.
CHUNK_TARGET = 1200
CHUNK_MAX = 1600
_HEADING_LINE = re.compile(r"^(#{1,6}\s+\S.*|[^\n.!?:;]{3,90})$")
_INLINE_HEADING = re.compile(r"(?<=[.!?»\s])\s*(?=#{1,6}\s)")
_SENTENCE_END = re.compile(r"(?<=[.!?…])[\"»)\]]*\s+(?=[^\s])")


def _units(text, layout):
    """(start, end, is_heading) spans of headings, paragraphs and sentences in text."""
    spans = []
    if layout:
        blocks, position = [], 0
        for match in re.finditer(r"[^\n]+(?:\n(?!\s*\n)[^\n]+)*", text):
            blocks.append((match.start(), match.end()))
    else:
        cuts = [0] + [m.start() for m in _INLINE_HEADING.finditer(text) if m.start() > 0] + [len(text)]
        blocks = [(a, b) for a, b in zip(cuts, cuts[1:]) if text[a:b].strip()]
    for start, end in blocks:
        block = text[start:end]
        lines = [line for line in block.split("\n") if line.strip()]
        if layout and len(lines) == 1 and _HEADING_LINE.match(lines[0].strip()) and len(lines[0]) <= 90:
            spans.append((start, end, True))
            continue
        heading = re.match(r"#{1,6}\s+[^\n]*?(?=\s{2,}|\n|$)", block)
        if heading and not layout:
            # Inline markdown heading: "## Title Body…" keeps the title as its own unit
            # up to the first sentence-like start of the body.
            title = re.match(r"#{1,6}\s+(?:\S+\s+){0,10}?\S+(?=\s+[A-ZÀ-Ý][a-zà-ÿ]+\s+[a-zà-ÿ])", block)
            if title:
                spans.append((start, start + title.end(), True))
                start = start + title.end()
                while start < end and text[start].isspace():
                    start += 1
        position = start
        for match in _SENTENCE_END.finditer(text, start, end):
            spans.append((position, match.start(), False))
            position = match.end()
        if position < end and text[position:end].strip():
            spans.append((position, end, False))
    # A sentence longer than the hard maximum is cut at a clause, else at a word boundary.
    result = []
    for start, end, heading in spans:
        while end - start > CHUNK_MAX:
            window = text[start:start + CHUNK_MAX]
            cut = max(window.rfind("; "), window.rfind(", "), window.rfind(" : "))
            if cut < CHUNK_MAX // 2:
                cut = window.rfind(" ")
            if cut <= 0:
                cut = CHUNK_MAX
            result.append((start, start + cut + 1, False))
            start += cut + 1
            while start < end and text[start].isspace():
                start += 1
        if end > start:
            result.append((start, end, heading))
    return result


def _section_title(text, start, end):
    return re.sub(r"^#{1,6}\s+", "", text[start:end].strip())[:120]


# Pages that are not course content (owner video 8, every course): presentation, certificate,
# career, enrolment, exam, pricing, FAQ about the offer. Same rule as study.js
# isAdministrativeHeading; passages of such pages are marked and ranked last.
ADMINISTRATIVE_HEADING = re.compile(
    r"^(?:pr[ée]sentation\s+du\s+(?:cours|programme|module)|caract[ée]ristiques\s+du\s+(?:cours|programme)"
    r"|(?:pourquoi\s+un\s+)?certificats?\s+(?:en\s+\d+\s+langues|de\s+r[ée]ussite|officiel"
    r"|de\s+(?:fin\s+de\s+)?(?:formation|cours))|avantages?\s+(?:de|pour\s+(?:ta|votre))\s+carri[èe]re"
    r"|boost(?:ez|e)\s+(?:votre|ta)\s+carri[èe]re|examen\s+officiel|examen\s*[–—:-]|inscription\b|tarifs?\b"
    r"|t[ée]moignages?\b|mentions\s+l[ée]gales|droits?\s+d.auteur|copyright|remerciements"
    r"|[àa]\s+propos\s+(?:de\s+(?:ce|notre)\s+cours|de\s+nous)|questions\s+fr[ée]quentes\s*\(faq\)|faq$"
    r"|course\s+(?:overview|features)|certificates?\s+(?:of\s+(?:completion|achievement)|in\s+\d+\s+languages)"
    r"|career\s+(?:benefits?|boost)|official\s+exam|enrol(?:l)?ment|pricing|testimonials"
    r"|acknowledg(?:e)?ments|about\s+(?:this\s+course|us))", re.I)


def is_administrative_heading(title):
    heading = re.sub(r"^\d+[.)]\s+|^#{1,6}\s+|\*\*", "", str(title or "").strip())
    return bool(ADMINISTRATIVE_HEADING.match(heading))


def split_pages(pages, chunk_size=CHUNK_TARGET, overlap=None, *, preserve_layout=False):
    chunks = []
    for page_number, raw in enumerate(pages, 1):
        text = raw.strip() if preserve_layout else ' '.join(raw.split())
        if not text:
            continue
        units = _units(text, preserve_layout)
        section, current, carry = "", [], None
        first_line = text.split("\n", 1)[0].strip() if preserve_layout else ""
        page_section = first_line if first_line and len(first_line) <= 120 else ""

        last_end = 0

        def emit():
            nonlocal current, last_end
            if not current:
                return
            start, end = current[0][0], current[-1][1]
            part = text[start:end]
            if part.strip():
                kind = 'administrative' if page_section and is_administrative_heading(page_section) else ''
                # The separator before a passage (blank line, newline) is kept so the
                # page is rebuilt exactly.
                lead = text[last_end:start] if start >= last_end else ''
                chunks.append({'page': page_number, 'text': part, 'start': start, 'end': end,
                               **({'lead': lead} if lead else {}),
                               **({'kind': kind} if kind else {}),
                               **({'section': section} if section else {})})
                last_end = max(last_end, end)
            current = []

        for start, end, heading in units:
            if heading:
                emit()
                section = _section_title(text, start, end)
                page_section = page_section or section
                current = [(start, end)]
                carry = None
                continue
            size = (current[-1][1] - current[0][0]) if current else 0
            body = [unit for unit in current if unit != carry]
            if current and ((body and size + (end - start) + 1 > chunk_size)
                            or size + (end - start) + 1 > CHUNK_MAX):
                last = current[-1]
                emit()
                # One whole sentence of overlap, so a passage never starts mid-thought.
                if last[1] - last[0] <= 300:
                    current, carry = [last], last
            current.append((start, end))
        emit()
    return chunks


def page_texts(chunks):
    """Full text of each page, rebuilt from its passages without loss.

    Passages made by split_pages carry their offsets. Legacy passages (fixed 1500-character
    windows with a 180-character overlap) are joined by their exact overlap.
    """
    pages = {}
    for chunk in chunks:
        page, part = chunk['page'], chunk.get('text') or ''
        value, end = pages.get(page, ('', 0))
        if 'start' in chunk and 'end' in chunk and len(part) == int(chunk['end']) - int(chunk['start']):
            start = int(chunk['start'])
            if not value and page not in pages:
                pages[page] = (chunk.get('lead', '') + part, int(chunk['end']))
            elif start >= end:
                pages[page] = (value + chunk.get('lead', ' ' * (start - end)) + part, int(chunk['end']))
            else:
                pages[page] = (value + part[end - start:], max(end, int(chunk['end'])))
            continue
        if 'start' in chunk:
            # Offsets no longer match the text (e.g. a translated passage): the passage is
            # appended whole, without its source overlap.
            pages[page] = ((value + ('\n\n' if value else '') + part), int(chunk.get('end', end)))
            continue
        width = next((w for w in range(min(180, len(value), len(part)), 0, -1)
                      if value.endswith(part[:w])), 0)
        pages[page] = (value + part[width:], end)
    return {page: value for page, (value, _) in pages.items()}


def retrieve(chunks, question, limit=5):
    query=Counter(tokens(question))
    scored=[]
    for i, chunk in enumerate(chunks):
        words=Counter(tokens(chunk['text']))
        score=sum(min(words[t], 3)*n for t,n in query.items())
        if score: scored.append((score,i,chunk))
    # Passages of presentation/certificate/exam pages come after course content.
    scored.sort(key=lambda item:(item[2].get('kind') == 'administrative', -item[0], item[1]))
    return [c for _,_,c in scored[:limit]]

def generate(prompt):
    return model.generate(prompt)


_default_generate = generate


def stream_generate(prompt):
    if generate is not _default_generate:
        return iter((generate(prompt),))
    return model.stream_generate(prompt)


_default_stream_generate = stream_generate


def stream_chat(messages, fallback_prompt=""):
    if generate is not _default_generate or stream_generate is not _default_stream_generate:
        return stream_generate(fallback_prompt)
    return model.stream_chat(messages, fallback_prompt)


def generate_json(prompt, schema):
    return model.generate(prompt, schema)


def retrieve_context(doc_id, chunks, question):
    lexical = retrieve(chunks, question)
    name = os.getenv('OLLAMA_EMBED_MODEL')
    if not name:
        return lexical
    indexes = [row for row in study_store.items(doc_id, 'embedding') if row['payload']['model'] == name]
    if not indexes:
        return lexical
    try:
        query = model.embed([question], name)[0]
    except HTTPException:
        return lexical
    vectors = indexes[0]['payload']['vectors']
    if len(vectors) != len(chunks) or any(len(vector) != len(query) for vector in vectors):
        return lexical
    scores = [sum(a*b for a,b in zip(query, vector)) for vector in vectors]
    ranked = sorted(zip(scores, chunks), key=lambda entry: -entry[0])
    semantic = [chunk for score, chunk in ranked[:5] if score >= 0.30]
    return (lexical[:2] + [c for c in semantic if c not in lexical[:2]] + lexical[2:])[:5]

def save_extracted(name, pages, warnings, attachment=None, pdf=None, *, preserve_layout=False):
    if not any(page.strip() for page in pages):
        raise HTTPException(422, 'Aucun texte exploitable')
    characters = sum(map(len, pages))
    if characters > media.MAX_TEXT:
        raise HTTPException(413, 'Texte trop volumineux')
    doc_id = str(uuid.uuid4())
    chunks = split_pages(pages, preserve_layout=preserve_layout)
    storage.save_document(doc_id, {'name':name, 'pages':len(pages), 'chunks':chunks}, attachment, pdf)
    return {'id':doc_id,'name':name,'pages':len(pages),'characters':characters,
            'chunks':len(chunks),'warnings':warnings}


def document_or_404(document_id):
    doc=storage.get_document(document_id)
    if not doc: raise HTTPException(404,'Document introuvable')
    return doc

