"""SQLite job log and safe local app configuration."""
import json
import sqlite3
import threading
from pathlib import Path
from .models import Configuration
from .settings import CONFIG_FILE, DB_FILE

_LOCK = threading.RLock()


def connect():
    db = sqlite3.connect(DB_FILE, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def initialize():
    with connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL,
            started_at TEXT NOT NULL, ended_at TEXT,
            duration_seconds REAL, message TEXT)''')


def get_config() -> Configuration:
    with _LOCK:
        if not CONFIG_FILE.exists():
            return Configuration()
        return Configuration.model_validate_json(CONFIG_FILE.read_text(encoding='utf-8'))


def save_config(config: Configuration):
    with _LOCK:
        # Atomic replace avoids partially written configuration.
        temp = CONFIG_FILE.with_suffix('.tmp')
        temp.write_text(config.model_dump_json(indent=2), encoding='utf-8')
        temp.replace(CONFIG_FILE)


def record_job(job):
    with connect() as db:
        db.execute('''INSERT INTO jobs (id,kind,status,started_at,ended_at,duration_seconds,message)
                   VALUES (:id,:kind,:status,:started_at,:ended_at,:duration_seconds,:message)''', job)


def update_job(job_id: str, **fields):
    allowed = {'status','ended_at','duration_seconds','message'}
    fields = {k:v for k,v in fields.items() if k in allowed}
    if not fields: return
    with connect() as db:
        clause = ', '.join(f'{k} = ?' for k in fields)
        db.execute(f'UPDATE jobs SET {clause} WHERE id = ?', (*fields.values(),job_id))


def list_jobs(limit: int = 30):
    with connect() as db:
        return [dict(r) for r in db.execute(
            'SELECT * FROM jobs ORDER BY started_at DESC LIMIT ?', (limit,)).fetchall()]
