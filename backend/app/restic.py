"""Restic command adapter: no shell invocation, output bounded, predictable arguments."""
import json
import os
import shutil
import subprocess
from pathlib import Path
from .settings import restic_env

class ResticError(RuntimeError):
    pass


def executable() -> str | None:
    return shutil.which('restic')


def run(args: list[str], timeout=3600) -> str:
    binary = executable()
    if not binary:
        raise ResticError('Restic was not found on PATH. Install restic before running backup operations.')
    env = restic_env()
    file = Path(env['RESTIC_PASSWORD_FILE'])
    if not file.is_file() or not file.read_text(encoding='utf-8').strip():
        raise ResticError('Restic password file is missing or empty. Run scripts/setup.ps1 first.')
    try:
        proc = subprocess.run([binary, *args], shell=False, capture_output=True,
                              text=True, encoding='utf-8', errors='replace', env=env,
                              timeout=timeout, check=False)
    except subprocess.TimeoutExpired as error:
        raise ResticError(f'Restic operation exceeded {timeout} seconds') from error
    if proc.returncode != 0:
        # Avoid returning complete stderr: it can contain confidential paths or host details.
        snippet = (proc.stderr or proc.stdout).strip()[-1400:]
        raise ResticError(f'Restic failed (code {proc.returncode}): {snippet}')
    return proc.stdout


def init():
    return run(['init'], timeout=120)


def backup(source: str):
    path = Path(source).expanduser().resolve()
    if not path.is_dir():
        raise ResticError('Source directory does not exist.')
    return run(['backup', '--json', str(path)], timeout=7200)


def snapshots():
    output = run(['snapshots', '--json'], timeout=120)
    data = json.loads(output or '[]')
    # The UI only needs limited details; do not expose repository hostnames.
    return [{'id': s.get('id'), 'short_id': s.get('short_id'),
             'time': s.get('time'), 'paths': s.get('paths', [])}
            for s in data]


def restore(snapshot_id: str, destination: str):
    return run(['restore', snapshot_id, '--target', destination], timeout=7200)


def verify():
    # Check repository structure and a sampled fraction of packs (not a full-data audit).
    return run(['check', '--read-data-subset=5%'], timeout=7200)
