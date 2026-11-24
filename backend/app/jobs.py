"""Single-process job executor. API must run with exactly one worker."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import threading
import time
import uuid
from . import restic, store
from .settings import RESTORE_ROOT

_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix='backup-job')
_LOCK = threading.Lock()
_ACTIVE = False

def now(): return datetime.now(timezone.utc).isoformat()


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


def _execute(job_id: str, kind: str, value: str | None):
    global _ACTIVE
    start = time.perf_counter()
    store.update_job(job_id, status='running', message='Running')
    try:
        if kind == 'init':
            restic.init()
            message = 'Repository initialized successfully.'
        elif kind == 'backup':
            restic.backup(value or '')
            message = 'Backup completed. Perform a restore test to establish recoverability.'
        elif kind == 'restore':
            target = RESTORE_ROOT / f'{job_id}'
            target.mkdir(parents=True,exist_ok=False)
            restic.restore(value or '', str(target))
            message = f'Restore completed to {target}. Verify recovered files before use.'
        elif kind == 'verify':
            restic.verify()
            message = 'Repository structure and sampled data verified.'
        else:
            raise RuntimeError('Unsupported job type')
        status = 'completed'
    except Exception as exc:
        message = str(exc)
        status = 'failed'
    finally:
        store.update_job(job_id, status=status, ended_at=now(),
                         duration_seconds=round(time.perf_counter()-start,3), message=message)
        with _LOCK: _ACTIVE = False
