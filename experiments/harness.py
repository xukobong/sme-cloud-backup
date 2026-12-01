"""Helpers that drive a real Recoverly instance over its HTTP API during experiments."""
from __future__ import annotations

import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import psutil

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / 'backend'
PYTHON = sys.executable


def free_port() -> int:
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def parse_time(iso: str) -> datetime:
    import re
    iso = re.sub(r'(\.\d{6})\d+', r'\1', iso.replace('Z', '+00:00'))
    value = datetime.fromisoformat(iso)
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def du(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob('*') if p.is_file()) if path.exists() else 0


class App:
    """One isolated backend process: its own data directory, repository, password and cache."""

    def __init__(self, workdir: Path, repository: str | None = None, password_file: Path | None = None,
                 extra_env: dict[str, str] | None = None):
        self.workdir = workdir
        self.data = workdir / 'appdata'
        self.data.mkdir(parents=True, exist_ok=True)
        self.password_file = password_file or (workdir / 'restic-password.txt')
        if not self.password_file.exists():
            self.password_file.write_text(os.urandom(32).hex(), encoding='utf-8')
        self.repository = repository or str(workdir / 'repository')
        self.port = free_port()
        # Drop inherited RESTIC_* settings so each trial uses only its own repository and password;
        # AWS_* credentials are kept so the core trials can also run against S3-compatible storage.
        env = {k: v for k, v in os.environ.items() if not k.startswith('RESTIC_')}
        env.update({'BACKUP_APP_DATA_DIR': str(self.data), 'RESTIC_REPOSITORY': self.repository,
                    'RESTIC_PASSWORD_FILE': str(self.password_file),
                    # A per-trial cache makes every trial start cold, like a newly installed workstation.
                    'RESTIC_CACHE_DIR': str(workdir / 'restic-cache')})
        env.update(extra_env or {})
        self.log = (workdir / 'backend.log').open('w')
        self.proc = subprocess.Popen([PYTHON, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1',
                                      '--port', str(self.port)], cwd=BACKEND, env=env,
                                     stdout=self.log, stderr=subprocess.STDOUT)
        self.client = httpx.Client(base_url=f'http://127.0.0.1:{self.port}/api', timeout=120)
        for _ in range(200):
            try:
                if self.client.get('/health').status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.05)
        raise RuntimeError('backend did not start; see ' + str(workdir / 'backend.log'))

    def configure(self, source: Path, schedule_minutes: int = 1440, scheduled: bool = False):
        r = self.client.put('/config', json={'source_path': str(source), 'schedule_minutes': schedule_minutes,
                                             'scheduled_enabled': scheduled})
        r.raise_for_status()

    def submit(self, method: str, url: str, **kwargs) -> str:
        r = self.client.request(method, url, **kwargs)
        if r.status_code != 202:
            raise RuntimeError(f'{url} -> {r.status_code}: {r.text}')
        return r.json()['job_id']

    def job(self, job_id: str) -> dict:
        return next(j for j in self.client.get('/jobs', params={'limit': 1000}).json() if j['id'] == job_id)

    def wait(self, job_id: str, timeout: float = 7200, poll: float = 0.05) -> dict:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            job = self.job(job_id)
            if job['status'] in ('completed', 'failed'):
                return job
            time.sleep(poll)
        raise TimeoutError(job_id)

    def run(self, method: str, url: str, **kwargs) -> dict:
        """Submit a job and wait; also return the operator-perceived elapsed time."""
        start = time.perf_counter()
        job = self.wait(self.submit(method, url, **kwargs))
        job['elapsed_seconds'] = round(time.perf_counter() - start, 3)
        return job

    def snapshots(self) -> list[dict]:
        r = self.client.get('/snapshots')
        r.raise_for_status()
        return r.json()

    def metrics(self) -> dict:
        return self.client.get('/metrics').json()

    def export_csv(self, path: Path):
        path.write_text(self.client.get('/jobs/export.csv').text, encoding='utf-8')

    def stop(self):
        self.client.close()
        self.proc.send_signal(signal.SIGINT)
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()


class ResourceSampler:
    """Peak resident memory and CPU time of the restic child processes while a job runs."""

    def __init__(self, app: App, interval: float = 0.05):
        self.parent = psutil.Process(app.proc.pid)
        self.interval = interval
        self.peak_rss = 0
        self.cpu: dict[int, float] = {}
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def _loop(self):
        while not self._stop.is_set():
            rss = 0
            for child in self.parent.children(recursive=True):
                try:
                    if 'restic' in child.name():
                        rss += child.memory_info().rss
                        t = child.cpu_times()
                        self.cpu[child.pid] = t.user + t.system
                except psutil.Error:
                    continue
            self.peak_rss = max(self.peak_rss, rss)
            self._stop.wait(self.interval)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join()

    def result(self) -> dict:
        return {'peak_rss_mb': round(self.peak_rss / 2**20, 1), 'cpu_seconds': round(sum(self.cpu.values()), 2)}


class RestServer:
    """A Restic REST repository server (rclone serve restic) used to emulate a remote repository."""

    def __init__(self, directory: Path, user: str | None = None, password: str | None = None):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.port = free_port()
        self.user, self.password = user, password
        self.proc = None
        self.start()

    def url(self, user: str | None = None, password: str | None = None) -> str:
        cred = f'{user}:{password}@' if user else ''
        return f'rest:http://{cred}127.0.0.1:{self.port}/'

    def start(self):
        cmd = ['rclone', 'serve', 'restic', '--addr', f'127.0.0.1:{self.port}', str(self.directory)]
        if self.user:
            cmd += ['--user', self.user, '--pass', self.password]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            with socket.socket() as s:
                if s.connect_ex(('127.0.0.1', self.port)) == 0:
                    return
            time.sleep(0.05)
        raise RuntimeError('rclone serve restic did not start')

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()


def copytree(src: Path, dst: Path) -> float:
    start = time.perf_counter()
    shutil.copytree(src, dst)
    return round(time.perf_counter() - start, 3)
