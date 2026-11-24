"""Loopback-only local API for the SME Backup Manager."""
from contextlib import asynccontextmanager
from pathlib import Path
import os
import threading
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from . import restic, store, jobs
from .models import Configuration, RestoreRequest, JobResponse
from .settings import DATA_DIR, RESTORE_ROOT, restic_env

scheduler = BackgroundScheduler(timezone='UTC', daemon=True)


def scheduled_backup():
    config = store.get_config()
    if config.scheduled_enabled and config.source_path:
        try: jobs.submit('backup',config.source_path)
        except RuntimeError: pass  # A current job is still running; no overlapping operations.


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
    scheduler.start()
    update_schedule()
    yield
    scheduler.shutdown(wait=False)

app = FastAPI(title='SME Backup Manager API', version='0.1.0', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173','http://127.0.0.1:5173'],
                   allow_credentials=False, allow_methods=['GET','POST','PUT'],
                   allow_headers=['Content-Type'])

@app.get('/api/health')
def health():
    env = restic_env()
    return {'status':'ok','restic_installed':bool(restic.executable()),
            'password_configured':Path(env['RESTIC_PASSWORD_FILE']).is_file(),
            'storage_mode':'cloud' if env['RESTIC_REPOSITORY'].startswith('s3:') else 'local',
            'data_directory':str(DATA_DIR)}

@app.get('/api/config', response_model=Configuration)
def get_config(): return store.get_config()

@app.put('/api/config', response_model=Configuration)
def put_config(config: Configuration):
    if config.source_path and not Path(config.source_path).expanduser().resolve().is_dir():
        raise HTTPException(422,'Source folder does not exist on this machine.')
    if config.scheduled_enabled and not config.source_path:
        raise HTTPException(422,'Choose a source folder before enabling scheduling.')
    store.save_config(config)
    update_schedule()
    return config

@app.get('/api/jobs')
def get_jobs(): return store.list_jobs()

@app.post('/api/repository/init', response_model=JobResponse, status_code=202)
def repository_init(): return schedule_job('init')

@app.post('/api/backup', response_model=JobResponse, status_code=202)
def start_backup():
    config = store.get_config()
    if not config.source_path: raise HTTPException(422,'Configure a source folder first.')
    return schedule_job('backup', config.source_path)

@app.get('/api/snapshots')
def get_snapshots():
    try: return restic.snapshots()
    except restic.ResticError as exc: raise HTTPException(409,str(exc)) from exc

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
