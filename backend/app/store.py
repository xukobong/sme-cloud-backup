"""SQLite job log, reference manifests and safe local app configuration."""
import json
import sqlite3
import threading
from datetime import datetime, timezone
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
        # Additive migration for databases created by v0.1.
        columns = {r['name'] for r in db.execute('PRAGMA table_info(jobs)')}
        if 'details' not in columns:
            db.execute('ALTER TABLE jobs ADD COLUMN details TEXT')
        # SHA-256 reference manifest captured for each backup snapshot (SEC-02).
        db.execute('''CREATE TABLE IF NOT EXISTS snapshot_manifests (
            snapshot_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, source_path TEXT NOT NULL,
            created_at TEXT NOT NULL, file_count INTEGER NOT NULL,
            total_bytes INTEGER NOT NULL, manifest TEXT NOT NULL)''')


def mark_interrupted():
    """Jobs left queued/running by a stopped backend can never finish; record that honestly."""
    with connect() as db:
        db.execute('''UPDATE jobs SET status = 'failed', ended_at = ?,
                      message = 'Interrupted: the backend stopped before this job finished.'
                      WHERE status IN ('queued','running')''',
                   (datetime.now(timezone.utc).isoformat(),))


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
    job = {'details': None, **job}
    if isinstance(job['details'], dict):
        job['details'] = json.dumps(job['details'])
    with connect() as db:
        db.execute('''INSERT INTO jobs (id,kind,status,started_at,ended_at,duration_seconds,message,details)
                   VALUES (:id,:kind,:status,:started_at,:ended_at,:duration_seconds,:message,:details)''', job)


def update_job(job_id: str, **fields):
    allowed = {'status','ended_at','duration_seconds','message','details'}
    fields = {k:v for k,v in fields.items() if k in allowed}
    if 'details' in fields and fields['details'] is not None:
        fields['details'] = json.dumps(fields['details'])
    if not fields: return
    with connect() as db:
        clause = ', '.join(f'{k} = ?' for k in fields)
        db.execute(f'UPDATE jobs SET {clause} WHERE id = ?', (*fields.values(),job_id))


def _job(row):
    job = dict(row)
    job['details'] = json.loads(job['details']) if job.get('details') else None
    return job


def list_jobs(limit: int = 30):
    with connect() as db:
        return [_job(r) for r in db.execute(
            'SELECT * FROM jobs ORDER BY started_at DESC LIMIT ?', (limit,)).fetchall()]


def all_jobs():
    with connect() as db:
        return [_job(r) for r in db.execute('SELECT * FROM jobs ORDER BY started_at').fetchall()]


def save_manifest(snapshot_id: str, job_id: str, source_path: str, manifest: dict[str, dict]):
    with connect() as db:
        db.execute('''INSERT OR REPLACE INTO snapshot_manifests
            (snapshot_id,job_id,source_path,created_at,file_count,total_bytes,manifest)
            VALUES (?,?,?,?,?,?,?)''',
            (snapshot_id, job_id, source_path, datetime.now(timezone.utc).isoformat(),
             len(manifest), sum(e['size'] for e in manifest.values()), json.dumps(manifest)))


def get_manifest(snapshot_id: str):
    with connect() as db:
        row = db.execute('SELECT * FROM snapshot_manifests WHERE snapshot_id = ?',
                         (snapshot_id,)).fetchone()
    if not row: return None
    data = dict(row)
    data['manifest'] = json.loads(data['manifest'])
    return data


def manifest_snapshot_ids() -> set[str]:
    with connect() as db:
        return {r[0] for r in db.execute('SELECT snapshot_id FROM snapshot_manifests')}
