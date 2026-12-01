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
    output = run(['backup', '--json', str(path)], timeout=7200)
    # --json emits one status object per line; the final 'summary' carries the snapshot ID.
    for line in reversed(output.splitlines()):
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if item.get('message_type') == 'summary':
            keys = ('snapshot_id', 'files_new', 'files_changed', 'files_unmodified',
                    'data_added', 'total_files_processed', 'total_bytes_processed', 'total_duration')
            return {k: item.get(k) for k in keys}
    raise ResticError('Restic backup finished without a summary; snapshot could not be confirmed.')


def snapshots():
    output = run(['snapshots', '--json'], timeout=120)
    data = json.loads(output or '[]')
    # The UI only needs limited details; do not expose repository hostnames.
    return [{'id': s.get('id'), 'short_id': s.get('short_id'),
             'time': s.get('time'), 'paths': s.get('paths', [])}
            for s in data]


def restore(snapshot_id: str, destination: str, subfolder: str | None = None):
    """Restore a snapshot, or only `subfolder` of it (restic >= 0.17 `<snapshot>:<path>` syntax).

    Restoring the backed-up folder itself avoids recreating its parent directories (e.g. C:\\Users)
    under the target; on Windows restic cannot copy those folders' protected timestamps and
    would otherwise fail the whole restore with 'Access is denied'."""
    spec = f'{snapshot_id}:{subfolder}' if subfolder else snapshot_id
    # --verify makes restic re-read restored files and check them against repository content.
    return run(['restore', spec, '--target', destination, '--verify'], timeout=7200)


def restore_size(snapshot_id: str) -> int:
    data = json.loads(run(['stats', snapshot_id, '--mode', 'restore-size', '--json'], timeout=600))
    return int(data.get('total_size', 0))


def repository_stats() -> dict:
    """Actual bytes stored in the repository (after deduplication and compression)."""
    data = json.loads(run(['stats', '--mode', 'raw-data', '--json'], timeout=600))
    return {k: data.get(k) for k in ('total_size', 'total_uncompressed_size',
                                       'compression_ratio', 'snapshots_count')}


def verify():
    # A backup interrupted by a lost connection cannot delete its lock, and `check` needs an
    # exclusive lock. `unlock` (without --remove-all) removes only stale locks: those whose
    # process no longer exists on this host or that are older than 30 minutes. Locks held by
    # a running operation are never touched.
    run(['unlock'], timeout=300)
    # Check repository structure and a sampled fraction of packs (not a full-data audit).
    return run(['check', '--read-data-subset=5%'], timeout=7200)
