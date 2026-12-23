import json, os
from pathlib import Path

HOME = Path(os.getenv('PROFESSEUR_HOME', str(Path.home()/'.professeur_ia')))
DB_PATH = Path(os.getenv('PROFESSEUR_DB', str(HOME/'data.sqlite3')))

def connect():
    from .study_store import connect as study_connection
    return study_connection()

def save_document(doc_id, doc, attachment=None, pdf=None):
    from .study_store import save_item

    with connect() as db:
        db.execute(
            'INSERT INTO documents VALUES (?,?,?,?)',
            (doc_id, doc['name'], doc['pages'], json.dumps(doc['chunks'], ensure_ascii=False)),
        )
        if pdf is not None:
            db.execute("INSERT INTO document_pdfs VALUES (?, ?)", (doc_id, pdf))
        if attachment is not None:
            kind, payload = attachment
            save_item(db, doc_id, kind, payload)

def get_document(doc_id):
    with connect() as db:
        row=db.execute('SELECT * FROM documents WHERE id=?',(doc_id,)).fetchone()
    return {'name':row['name'],'pages':row['pages'],'chunks':json.loads(row['chunks'])} if row else None

def list_documents():
    with connect() as db:
        return [dict(row) for row in db.execute('SELECT id,name,pages FROM documents ORDER BY rowid DESC')]

def record_attempt(doc_id, correct):
    with connect() as db:
        db.execute('INSERT INTO progress(document_id,correct,attempts) VALUES (?,?,1) ON CONFLICT(document_id) DO UPDATE SET correct=correct+excluded.correct, attempts=attempts+1',(doc_id,int(correct)))
        row=db.execute('SELECT correct,attempts FROM progress WHERE document_id=?',(doc_id,)).fetchone()
    return dict(row)

def get_progress(doc_id):
    with connect() as db:
        row=db.execute('SELECT correct,attempts FROM progress WHERE document_id=?',(doc_id,)).fetchone()
    return dict(row) if row else {'correct':0,'attempts':0}


def get_pdf(doc_id):
    with connect() as db:
        row = db.execute("SELECT content FROM document_pdfs WHERE document_id=?", (doc_id,)).fetchone()
    return row["content"] if row else None