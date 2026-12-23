"""Persistent study data on top of the original SQLite library."""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from threading import Lock

from . import storage

profile = ContextVar("profile", default="")
schema_lock = Lock()


def database_path():
    key = profile.get()
    if not key:
        return storage.DB_PATH
    return storage.DB_PATH.parent / (storage.DB_PATH.name + ".profiles") / (key + ".sqlite3")


def open_database():
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with schema_lock:
        existed = path.exists()
        db = sqlite3.connect(path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA secure_delete=ON")
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 3:
                raise RuntimeError("Version SQLite incompatible")
            if version == 0:
                if existed and not profile.get():
                    backup_path = path.with_name(path.name + ".v04.bak")
                    if not backup_path.exists():
                        with sqlite3.connect(backup_path) as backup:
                            db.backup(backup)
                db.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE IF NOT EXISTS documents (
                        id TEXT PRIMARY KEY, name TEXT NOT NULL, pages INTEGER NOT NULL, chunks TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS progress (
                        document_id TEXT PRIMARY KEY REFERENCES documents(id), correct INTEGER NOT NULL DEFAULT 0,
                        attempts INTEGER NOT NULL DEFAULT 0
                    );
                    CREATE TABLE IF NOT EXISTS study_items (
                        id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                        kind TEXT NOT NULL, payload TEXT NOT NULL, updated TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS study_by_doc ON study_items(document_id, kind);
                    PRAGMA user_version=1;
                    COMMIT;
                """)
            if version < 2:
                db.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE IF NOT EXISTS document_pdfs (
                        document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
                        content BLOB NOT NULL
                    );
                    PRAGMA user_version=2;
                    COMMIT;
                """)
            if version < 3:
                db.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE IF NOT EXISTS learner_states (
                        profile_key TEXT NOT NULL,
                        course_id TEXT NOT NULL,
                        unit_id TEXT NOT NULL,
                        session_id TEXT NOT NULL,
                        state_json TEXT NOT NULL,
                        revision INTEGER NOT NULL,
                        updated TEXT NOT NULL,
                        PRIMARY KEY (profile_key, course_id, unit_id, session_id)
                    );
                    CREATE INDEX IF NOT EXISTS learner_states_by_profile
                        ON learner_states(profile_key, course_id, session_id);
                    PRAGMA user_version=3;
                    COMMIT;
                """)
            return db
        except BaseException:
            db.close()
            raise


@contextmanager
def connect():
    db = open_database()
    try:
        with db:
            yield db
    finally:
        db.close()


def save_item(db, doc_id, kind, payload):
    key = uuid.uuid4().hex
    db.execute("INSERT INTO study_items VALUES (?,?,?,?,?)",
               (key, doc_id, kind, json.dumps(payload, ensure_ascii=False), timestamp()))
    return key


def save(doc_id, kind, payload):
    with connect() as db:
        return save_item(db, doc_id, kind, payload)

def timestamp():
    return datetime.now(timezone.utc).isoformat()


def items(doc_id, kind=None, exclude_embeddings=False):
    with connect() as db:
        rows = db.execute(
            """SELECT * FROM study_items WHERE document_id=?
               AND (? IS NULL OR kind=?) AND (NOT ? OR kind NOT IN ('embedding', 'prepared_course', 'prepared_lesson')) ORDER BY updated DESC""",
            (doc_id, kind, kind, exclude_embeddings))
        return [{**dict(row), "payload": json.loads(row["payload"])} for row in rows]


def read_item(db, doc_id, kind, key):
    row = db.execute("SELECT payload FROM study_items WHERE id=? AND document_id=? AND kind=?",
                     (key, doc_id, kind)).fetchone()
    return json.loads(row["payload"]) if row else None


def update_item(db, key, payload):
    db.execute("UPDATE study_items SET payload=?, updated=? WHERE id=?",
               (json.dumps(payload, ensure_ascii=False), timestamp(), key))


def delete_document(doc_id):
    with connect() as db:
        db.execute("DELETE FROM progress WHERE document_id=?", (doc_id,))
        db.execute("DELETE FROM documents WHERE id=?", (doc_id,))

