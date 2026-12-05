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

def split_pages(pages, chunk_size=1500, overlap=180, *, preserve_layout=False):
    chunks=[]
    for page_number, text in enumerate(pages, 1):
        text = text.strip() if preserve_layout else ' '.join(text.split())
        if not text: continue
        step=chunk_size-overlap
        for start in range(0,len(text),step):
            part=text[start:start+chunk_size]
            if part: chunks.append({'page':page_number,'text':part})
    return chunks

def retrieve(chunks, question, limit=5):
    query=Counter(tokens(question))
    scored=[]
    for i, chunk in enumerate(chunks):
        words=Counter(tokens(chunk['text']))
        score=sum(min(words[t], 3)*n for t,n in query.items())
        if score: scored.append((score,i,chunk))
    scored.sort(key=lambda item:(-item[0],item[1]))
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

