"""Loopback-only local API for the SME Backup Manager."""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import csv
import io
import re
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from . import restic, store, jobs
from .models import Configuration, RestoreRequest, JobResponse
from .settings import BASE, DATA_DIR, RESTORE_ROOT, restic_env

scheduler = BackgroundScheduler(timezone='UTC', daemon=True)


def scheduled_backup():
    config = store.get_config()
    if config.scheduled_enabled and config.source_path:
        try: jobs.submit('backup',config.source_path)
        except RuntimeError:
            # Never overlap operations, but keep the missed run visible to the operator.
            jobs.record_skipped('backup', 'Scheduled backup skipped: another operation was still running.')


def update_schedule():
    config = store.get_config()
    if scheduler.get_job('backup'):
        scheduler.remove_job('backup')
    if config.scheduled_enabled and config.source_path:
        scheduler.add_job(scheduled_backup, 'interval', minutes=config.schedule_minutes,
                          id='backup', max_instances=1, coalesce=True,
                          misfire_grace_time=120)


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.initialize()
    store.mark_interrupted()
    scheduler.start()
    update_schedule()
    yield
    scheduler.shutdown(wait=False)

app = FastAPI(title='SME Backup Manager API', version='0.1.0', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173','http://127.0.0.1:5173'],
                   allow_credentials=False, allow_methods=['GET','POST','PUT'],
                   allow_headers=['Content-Type'])

def storage_provider(repository: str) -> str | None:
    """Name the off-site provider from the Restic repository address; None means a local path."""
    lowered = repository.lower()
    if lowered.startswith('rclone:'):
        return 'Google Drive (rclone)' if 'drive' in lowered.split(':')[1] else 'rclone remote'
    if lowered.startswith('b2:') or 'backblazeb2.com' in lowered:
        return 'Backblaze B2'
    if 'r2.cloudflarestorage.com' in lowered:
        return 'Cloudflare R2'
    if lowered.startswith(('s3:', 'sftp:', 'rest:', 'azure:', 'gs:', 'swift:')):
        return 'Remote (' + lowered.split(':')[0] + ')'
    return None


@app.get('/api/health')
def health():
    env = restic_env()
    provider = storage_provider(env['RESTIC_REPOSITORY'])
    # A configuration check only: it does not prove the cloud repository is reachable.
    return {'status':'ok','restic_installed':bool(restic.executable()),
            'password_configured':Path(env['RESTIC_PASSWORD_FILE']).is_file(),
            'storage_mode':'cloud' if provider else 'local',
            'storage_provider':provider,
            'data_directory':str(DATA_DIR)}

@app.get('/api/config', response_model=Configuration)
def get_config(): return store.get_config()

@app.put('/api/config', response_model=Configuration)
def put_config(config: Configuration):
    if config.source_path:
        source = Path(config.source_path).expanduser().resolve()
        if not source.is_dir():
            raise HTTPException(422,'Source folder does not exist on this machine.')
        config = config.model_copy(update={'source_path': str(source)})
    if config.scheduled_enabled and not config.source_path:
        raise HTTPException(422,'Choose a source folder before enabling scheduling.')
    store.save_config(config)
    update_schedule()
    return config

@app.get('/api/jobs')
def get_jobs(limit: int = Query(30, ge=1, le=1000)): return store.list_jobs(limit)


EXPORT_FIELDS = ['id','kind','status','started_at','ended_at','duration_seconds','message',
                 'snapshot_id','source_path','files_new','files_changed','data_added',
                 'total_bytes_processed','restore_size','verification_passed',
                 'files_expected','files_matched','files_mismatched','files_missing']


@app.get('/api/jobs/export.csv')
def export_jobs():
    """Experiment record export (paper Appendix II): every attempt, including failures."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=EXPORT_FIELDS, extrasaction='ignore')
    writer.writeheader()
    for job in store.all_jobs():
        details = job.pop('details') or {}
        verification = details.get('verification') or {}
        writer.writerow({**job, **details,
            'verification_passed': verification.get('passed', ''),
            'files_expected': verification.get('expected_files', ''),
            'files_matched': verification.get('matched', ''),
            'files_mismatched': verification.get('mismatched', ''),
            'files_missing': verification.get('missing', '')})
    return Response(buffer.getvalue(), media_type='text/csv',
                    headers={'Content-Disposition': 'attachment; filename=recoverly-jobs.csv'})


def _parse(iso: str) -> datetime:
    # Restic emits nanosecond precision; Python accepts at most microseconds.
    iso = re.sub(r'(\.\d{6})\d+', r'\1', iso.replace('Z', '+00:00'))
    parsed = datetime.fromisoformat(iso)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


@app.get('/api/metrics')
def metrics():
    """Evaluation measures defined in section 3.20 of the project paper."""
    history = store.all_jobs()
    backups = [j for j in history if j['kind'] == 'backup' and j['status'] in ('completed','failed')]
    restores = [j for j in history if j['kind'] == 'restore' and j['status'] in ('completed','failed')]
    verified = [j for j in restores if ((j['details'] or {}).get('verification') or {}).get('passed')]
    rate = lambda ok, total: round(len(ok) / len(total) * 100, 1) if total else None
    now = datetime.now(timezone.utc)
    latest_backup = next((j for j in reversed(backups) if j['status'] == 'completed'), None)
    latest_verified = verified[-1] if verified else None
    result = {
        'backup_attempts': len(backups),
        'backup_success_rate': rate([j for j in backups if j['status'] == 'completed'], backups),
        'restore_attempts': len(restores),
        'restore_verified': len(verified),
        'restore_success_rate': rate(verified, restores),
        # A snapshot captures the data state at the start of its backup job.
        'latest_backup_at': latest_backup and latest_backup['started_at'],
        'recovery_point_age_seconds': latest_backup and round((now - _parse(latest_backup['started_at'])).total_seconds()),
        'latest_verified_snapshot_time': latest_verified and latest_verified['details'].get('snapshot_time'),
        'verified_recovery_point_age_seconds': latest_verified and round(
            (now - _parse(latest_verified['details']['snapshot_time'])).total_seconds()),
        'last_restore_duration_seconds': restores[-1]['duration_seconds'] if restores else None,
        'repository': None, 'repository_error': None,
    }
    try:
        result['repository'] = restic.repository_stats()
    except (restic.ResticError, ValueError) as exc:
        result['repository_error'] = str(exc)
    return result

@app.post('/api/repository/init', response_model=JobResponse, status_code=202)
def repository_init(): return schedule_job('init')

@app.post('/api/backup', response_model=JobResponse, status_code=202)
def start_backup():
    config = store.get_config()
    if not config.source_path: raise HTTPException(422,'Configure a source folder first.')
    return schedule_job('backup', config.source_path)

@app.get('/api/snapshots')
def get_snapshots():
    try: snapshots = restic.snapshots()
    except restic.ResticError as exc: raise HTTPException(409,str(exc)) from exc
    with_manifest = store.manifest_snapshot_ids()
    for snapshot in snapshots:
        snapshot['has_reference_manifest'] = snapshot['id'] in with_manifest
    return sorted(snapshots, key=lambda s: s.get('time') or '', reverse=True)

@app.post('/api/restore', response_model=JobResponse, status_code=202)
def start_restore(payload: RestoreRequest):
    # Verify snapshot identity exists rather than accepting arbitrary command values.
    try:
        ids = {s['id'] for s in restic.snapshots()}
    except restic.ResticError as exc: raise HTTPException(409,str(exc)) from exc
    if payload.snapshot_id not in ids:
        raise HTTPException(404,'Snapshot not found.')
    return schedule_job('restore', payload.snapshot_id)

@app.post('/api/verify', response_model=JobResponse, status_code=202)
def start_verify(): return schedule_job('verify')


def schedule_job(kind: str, value: str | None=None):
    try:
        job_id = jobs.submit(kind,value)
    except RuntimeError as exc:
        raise HTTPException(409,str(exc)) from exc
    return JobResponse(job_id=job_id,message=f'{kind.capitalize()} started. See job history for progress.')


FRONTEND_DIST = BASE / 'frontend' / 'dist'


def mount_dashboard(target: FastAPI, dist: Path) -> bool:
    """Serve the built React dashboard from the same loopback origin as the API.

    Must be called after every /api route is registered: the '/' mount only receives
    requests that no API route matched."""
    if (dist / 'index.html').is_file():
        target.mount('/', StaticFiles(directory=dist, html=True), name='dashboard')
        return True

    @target.get('/', include_in_schema=False)
    def dashboard_missing():
        return PlainTextResponse('Dashboard not built yet. Run "npm run build" in the frontend folder '
                                 '(or scripts\\start.ps1), then reload this page. The API is at /api.',
                                 status_code=503)
    return False


mount_dashboard(app, FRONTEND_DIST)
