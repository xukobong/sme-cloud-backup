"""Single-process job executor. API must run with exactly one worker."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import shutil
import threading
import time
import uuid
from . import integrity, restic, store
from .settings import RESTORE_ROOT

_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix='backup-job')
_LOCK = threading.Lock()
_ACTIVE = False

def now(): return datetime.now(timezone.utc).isoformat()


class JobFailed(RuntimeError):
    """Operation ran but did not meet its success criteria; details are still recorded."""
    def __init__(self, message: str, details: dict):
        super().__init__(message)
        self.details = details


def submit(kind: str, value: str | None = None) -> str:
    global _ACTIVE
    with _LOCK:
        if _ACTIVE:
            raise RuntimeError('A backup, restore or verification operation is already running.')
        _ACTIVE = True
    job_id = uuid.uuid4().hex
    record = dict(id=job_id,kind=kind,status='queued',started_at=now(),
                  ended_at=None,duration_seconds=None,message='Queued')
    try:
        store.record_job(record)
        _EXECUTOR.submit(_execute, job_id, kind, value)
    except Exception:
        with _LOCK: _ACTIVE = False
        raise
    return job_id


def record_skipped(kind: str, reason: str):
    """Make a skipped scheduled run visible instead of silently dropping it."""
    stamp = now()
    store.record_job(dict(id=uuid.uuid4().hex, kind=kind, status='skipped', started_at=stamp,
                          ended_at=stamp, duration_seconds=0, message=reason))


def _backup(job_id: str, source: str):
    path = Path(source).expanduser().resolve()
    if not path.is_dir():
        raise restic.ResticError('Source directory does not exist or is not reachable.')
    # Reference hashes are captured immediately before the snapshot. Files edited while the
    # backup runs may legitimately differ and will be reported as mismatches on restore.
    manifest = integrity.build_manifest(path)
    summary = restic.backup(str(path))
    store.save_manifest(summary['snapshot_id'], job_id, str(path), manifest)
    details = {'source_path': str(path), 'manifest_files': len(manifest),
               'manifest_bytes': sum(e['size'] for e in manifest.values()), **summary}
    return (f"Backup completed: snapshot {summary['snapshot_id'][:8]}, "
            f"{summary['files_new']} new / {summary['files_changed']} changed files, "
            f"{summary['data_added']} bytes added. Perform a restore test to establish recoverability."), details


def _restore(job_id: str, snapshot_id: str):
    snapshot = next((s for s in restic.snapshots() if s['id'] == snapshot_id), None)
    if not snapshot:
        raise restic.ResticError('Snapshot no longer exists in the repository.')
    target = RESTORE_ROOT / job_id
    required = restic.restore_size(snapshot_id)
    free = shutil.disk_usage(RESTORE_ROOT).free
    if required > free:
        raise restic.ResticError(f'Insufficient disk space for restore: {required} bytes needed, {free} free.')
    target.mkdir(parents=True, exist_ok=False)
    reference = store.get_manifest(snapshot_id)
    paths = snapshot.get('paths') or []
    source = reference['source_path'] if reference else (paths[0] if len(paths) == 1 else None)
    # Restore the backed-up folder's contents directly into the target folder.
    restic.restore(snapshot_id, str(target), integrity.snapshot_subpath(source) if source else None)
    root = target
    details = {'snapshot_id': snapshot_id, 'snapshot_time': snapshot['time'],
               'target': str(target), 'restore_size': required, 'restored_root': str(root)}
    if not reference:
        details['verification'] = None
        return (f'Restore completed to {target}. Restic content check passed, but no SHA-256 '
                'reference manifest exists for this snapshot; compare files manually.'), details
    result = integrity.compare(reference['manifest'], root)
    details['verification'] = result
    summary = (f"{result['matched']}/{result['expected_files']} files match the SHA-256 reference, "
               f"{result['mismatched']} mismatched, {result['missing']} missing")
    if not result['passed']:
        raise JobFailed(f'Restore to {target} did NOT pass verification: {summary}.', details)
    return f'Restore verified: {summary}. Recovered files are in {root}.', details


def _execute(job_id: str, kind: str, value: str | None):
    global _ACTIVE
    start = time.perf_counter()
    details = None
    status, message = 'failed', 'Unknown failure'
    try:
        store.update_job(job_id, status='running', message='Running')
        if kind == 'init':
            restic.init()
            message = 'Repository initialized successfully.'
        elif kind == 'backup':
            message, details = _backup(job_id, value or '')
        elif kind == 'restore':
            message, details = _restore(job_id, value or '')
        elif kind == 'verify':
            restic.verify()
            message = 'Repository structure and a 5% data sample verified (not a full-data check).'
        else:
            raise RuntimeError('Unsupported job type')
        status = 'completed'
    except JobFailed as exc:
        message, details = str(exc), exc.details
    except Exception as exc:
        message = str(exc)
    finally:
        try:
            store.update_job(job_id, status=status, ended_at=now(), details=details,
                             duration_seconds=round(time.perf_counter()-start,3), message=message)
        finally:
            with _LOCK: _ACTIVE = False
