"""Real backup/restore trials mirroring paper scenarios T1-T5 and T8. Requires Restic on PATH."""
import shutil
import time
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app import restic
from app.main import app

pytestmark = pytest.mark.skipif(not restic.executable(), reason='Restic is not installed')


def run(client, method, url, **kwargs):
    response = client.request(method, url, **kwargs)
    assert response.status_code == 202, response.text
    job_id = response.json()['job_id']
    for _ in range(600):
        job = next(j for j in client.get('/api/jobs?limit=1000').json() if j['id'] == job_id)
        if job['status'] in ('completed', 'failed'):
            return job
        time.sleep(0.1)
    raise AssertionError('job did not finish')


def test_backup_restore_and_verify(tmp_path: Path):
    source = tmp_path / 'source'
    (source / 'docs').mkdir(parents=True)
    (source / 'invoice.txt').write_text('version A')
    (source / 'docs' / 'ledger.csv').write_text('id,amount\n1,100\n')
    with TestClient(app) as client:
        assert client.put('/api/config', json={'source_path': str(source), 'schedule_minutes': 1440,
                                               'scheduled_enabled': False}).status_code == 200
        assert run(client, 'POST', '/api/repository/init')['status'] == 'completed'
        first = run(client, 'POST', '/api/backup')                       # T1
        assert first['status'] == 'completed', first['message']
        assert first['details']['manifest_files'] == 2

        (source / 'invoice.txt').write_text('version B')                   # T2 / T4
        second = run(client, 'POST', '/api/backup')
        assert second['details']['files_changed'] == 1

        snapshots = client.get('/api/snapshots').json()
        assert len(snapshots) == 2 and all(s['has_reference_manifest'] for s in snapshots)
        older = next(s for s in snapshots if s['id'] == first['details']['snapshot_id'])

        shutil.rmtree(source)                                              # T3 / T5
        restored = run(client, 'POST', '/api/restore', json={'snapshot_id': older['id']})
        assert restored['status'] == 'completed', restored['message']
        assert restored['details']['verification']['passed']
        root = Path(restored['details']['restored_root'])
        assert (root / 'invoice.txt').read_text() == 'version A'

        assert run(client, 'POST', '/api/verify')['status'] == 'completed'   # T8
        metrics = client.get('/api/metrics').json()
        # Failed attempts from other tests stay in the denominator, as section 3.20 requires.
        assert metrics['backup_attempts'] >= 2 and metrics['backup_success_rate'] > 0
        assert metrics['verified_recovery_point_age_seconds'] is not None
        assert metrics['restore_verified'] == 1
        assert metrics['repository']['snapshots_count'] == 2


def test_tampered_restore_fails_verification(tmp_path: Path, monkeypatch):
    """A restore whose content differs from the reference hashes must not be reported as successful."""
    from app import jobs, store
    source = tmp_path / 'tamper-source'
    source.mkdir()
    (source / 'a.txt').write_text('original')
    with TestClient(app) as client:
        client.put('/api/config', json={'source_path': str(source), 'schedule_minutes': 1440,
                                        'scheduled_enabled': False})
        run(client, 'POST', '/api/repository/init')  # may already exist from the previous test
        backup = run(client, 'POST', '/api/backup')
        snapshot_id = backup['details']['snapshot_id']
        reference = store.get_manifest(snapshot_id)
        reference['manifest']['a.txt']['sha256'] = '0' * 64
        monkeypatch.setattr(store, 'get_manifest', lambda _id: reference)
        result = run(client, 'POST', '/api/restore', json={'snapshot_id': snapshot_id})
        assert result['status'] == 'failed'
        assert result['details']['verification']['mismatched'] == 1


def test_check_succeeds_after_interrupted_backup_left_a_stale_lock(tmp_path: Path):
    """A lock left by a backup that died (e.g. lost connection) must not block verification."""
    import secrets
    import signal
    import subprocess
    import time as _t
    from app.settings import restic_env
    source = tmp_path / 'lock-source'
    source.mkdir()
    (source / 'a.txt').write_text('data')
    with TestClient(app) as client:
        client.put('/api/config', json={'source_path': str(source), 'schedule_minutes': 1440,
                                        'scheduled_enabled': False})
        run(client, 'POST', '/api/repository/init')
        assert run(client, 'POST', '/api/backup')['status'] == 'completed'
        # Simulate a backup process that dies while holding its lock (as after a lost
        # connection or a crash): start a backup and kill it once its lock file exists.
        env = restic_env()
        repo = Path(env['RESTIC_REPOSITORY'])
        big = source / 'big.bin'
        big.write_bytes(secrets.token_bytes(64 * 1024 * 1024))
        proc = subprocess.Popen(['restic', 'backup', str(source)], env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(200):
            if any((repo / 'locks').iterdir()):
                break
            _t.sleep(0.02)
        proc.send_signal(signal.SIGKILL)
        proc.wait()
        assert any((repo / 'locks').iterdir()), 'expected a stale lock to remain'
        assert run(client, 'POST', '/api/verify')['status'] == 'completed'
