"""SQLite connection helpers (shared by the model layer)."""
import os, sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get('QUIZ_DB', str(ROOT / 'instance' / 'quiz.sqlite3')))

def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

class ManagedConnection(sqlite3.Connection):
    """Commit/rollback and close on exiting 'with' (sqlite default does not close)."""
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()

def conn():
    database_path = DB_PATH
    try:
        from flask import current_app, has_app_context
        if has_app_context() and current_app.config.get('DATABASE'):
            database_path = Path(current_app.config['DATABASE'])
    except ImportError:
        pass
    database_path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(database_path, timeout=15, factory=ManagedConnection)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    db.execute('PRAGMA busy_timeout = 15000')
    return db

def query(sql, args=(), one=False):
    with conn() as db:
        rows = db.execute(sql, args).fetchall()
        return (dict(rows[0]) if rows else None) if one else [dict(r) for r in rows]

def execute(sql, args=()):
    with conn() as db:
        cur = db.execute(sql, args)
        return cur.lastrowid
