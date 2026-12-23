"""Additive Phase 2B SQLite storage in the existing per-profile database."""
import json
from . import study_store


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS documentary_dossiers (
        document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        chapter_key TEXT NOT NULL,
        fingerprint TEXT NOT NULL,
        payload TEXT NOT NULL,
        PRIMARY KEY(document_id, chapter_key, fingerprint)
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS documentary_tasks (
        task_id TEXT PRIMARY KEY,
        document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        revision TEXT NOT NULL,
        status TEXT NOT NULL
    )""")


def source_identity(document_id, chapter_key=None):
    """Read the revision and optional cached chapter from one SQLite snapshot."""
    with study_store.connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS documentary_revisions (
            document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
            revision TEXT NOT NULL
        )""")
        for table, column, events in (
            ("documents", "id", ("UPDATE",)),
            ("document_pdfs", "document_id", ("INSERT", "UPDATE", "DELETE")),
            ("study_items", "document_id", ("INSERT", "UPDATE", "DELETE")),
        ):
            for event in events:
                row = "OLD" if event == "DELETE" else "NEW"
                condition = ""
                if table == "study_items":
                    condition = f"WHEN {row}.kind = 'source'"
                    if event == "UPDATE":
                        condition += " OR OLD.kind = 'source'"
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS documentary_{table}_{event}
                    AFTER {event} ON {table} {condition} BEGIN
                    UPDATE documentary_revisions SET revision=lower(hex(randomblob(32)))
                    WHERE document_id={row}.{column};
                    END""")
        migrate(db)
        query = """SELECT documents.pages, revisions.revision, dossiers.payload
                   FROM documents
                   LEFT JOIN documentary_revisions revisions ON revisions.document_id=documents.id
                   LEFT JOIN documentary_dossiers dossiers ON dossiers.document_id=documents.id
                       AND dossiers.fingerprint=revisions.revision AND dossiers.chapter_key=?
                   WHERE documents.id=?"""
        row = db.execute(query, (chapter_key, document_id)).fetchone()
        if not row:
            return None, None, None
        if row["revision"] is None:
            db.execute("""INSERT OR IGNORE INTO documentary_revisions
                          SELECT id, lower(hex(randomblob(32))) FROM documents WHERE id=?""", (document_id,))
            row = db.execute(query, (chapter_key, document_id)).fetchone()
    if not row:
        return None, None, None
    return row["pages"], row["revision"], json.loads(row["payload"]) if row["payload"] else None


def active(task, lease):
    with study_store.connect() as db:
        return db.execute("SELECT 1 FROM documentary_tasks WHERE task_id=? AND status=?",
                          (task.task_id, lease)).fetchone() is not None


def load(document_id, chapter_key, fingerprint):
    with study_store.connect() as db:
        migrate(db)
        row = db.execute("""SELECT payload FROM documentary_dossiers
            WHERE document_id=? AND chapter_key=? AND fingerprint=?""",
                         (document_id, chapter_key, fingerprint)).fetchone()
    return json.loads(row[0]) if row else None


def reserve(task):
    import time
    from uuid import uuid4

    token = uuid4().hex
    started = time.time()
    with study_store.connect() as db:
        migrate(db)
        db.execute("BEGIN IMMEDIATE")
        active = db.execute("SELECT status FROM documentary_tasks WHERE task_id=?",
                            (task.task_id,)).fetchone()
        if active and active[0].startswith("running:"):
            old_time = float(active[0].split(":")[1])
            if started - old_time < 900:
                return None
        lease = f"running:{started}:{token}"
        db.execute("""INSERT INTO documentary_tasks VALUES (?, ?, ?, ?)
                   ON CONFLICT(task_id) DO UPDATE SET status=excluded.status""",
                   (task.task_id, task.document_id, task.revision, lease))
    return lease


def release(task, lease, status, *, publish=None, require_current=False):
    with study_store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if require_current:
            row = db.execute("SELECT revision FROM documentary_revisions WHERE document_id=?",
                             (task.document_id,)).fetchone()
            if not row or row[0] != task.revision:
                return False
        updated = db.execute("""UPDATE documentary_tasks SET status=?
            WHERE task_id=? AND document_id=? AND revision=? AND status=?""",
                             (status, task.task_id, task.document_id, task.revision, lease)).rowcount
        if updated and publish:
            key, dossier = publish
            db.execute("INSERT OR IGNORE INTO documentary_dossiers VALUES (?,?,?,?)",
                       (task.document_id, key, task.revision, json.dumps(dossier, ensure_ascii=False)))
    return bool(updated)


def cancel(document_id, task_id, *, return_lease=False):
    with study_store.connect() as db:
        migrate(db)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT status FROM documentary_tasks
            WHERE document_id=? AND task_id=? AND status LIKE 'running:%'""", (document_id, task_id)).fetchone()
        if row:
            db.execute("UPDATE documentary_tasks SET status='cancelled' WHERE task_id=?", (task_id,))
        return (row[0] if row else None) if return_lease else bool(row)


def reuse_chapter(document_id, key, content_fingerprint, revision):
    with study_store.connect() as db:
        migrate(db)
        row = db.execute("""SELECT payload FROM documentary_dossiers WHERE document_id=? AND chapter_key=?
            AND json_extract(payload, '$.content_fingerprint')=? LIMIT 1""",
                         (document_id, key, content_fingerprint)).fetchone()
    if row is None:
        return None
    dossier = json.loads(row[0])
    dossier["revision"] = revision
    for item in dossier["evidence"]:
        item["revision"] = revision
    return dossier


def cache_index(document_id, key, fingerprint, payload):
    with study_store.connect() as db:
        migrate(db)
        db.execute("INSERT OR IGNORE INTO documentary_dossiers VALUES (?,?,?,?)",
                   (document_id, key, fingerprint, json.dumps(payload, ensure_ascii=False)))
