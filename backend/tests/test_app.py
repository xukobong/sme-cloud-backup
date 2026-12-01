"""Contract tests; they do not require Restic."""
from fastapi.testclient import TestClient
from app import store
from app.main import app


def test_config_and_health():
    with TestClient(app) as client:
        result=client.get('/api/health')
        assert result.status_code == 200
        assert result.json()['storage_mode'] == 'local'
        response=client.get('/api/config')
        assert response.status_code == 200
        assert response.json()['scheduled_enabled'] is False


def test_nonexistent_folder_rejected():
    with TestClient(app) as client:
        response=client.put('/api/config',json={'source_path':'/not-a-real-folder-xyz',
            'schedule_minutes':1440,'scheduled_enabled':False})
        assert response.status_code == 422


def test_restore_id_validation():
    with TestClient(app) as client:
        response=client.post('/api/restore',json={'snapshot_id':'../../etc/passwd'})
        assert response.status_code == 422


def test_interrupted_jobs_released_on_startup():
    store.initialize()
    store.record_job(dict(id='stuck-job', kind='backup', status='running',
                          started_at='2026-01-01T00:00:00+00:00', ended_at=None,
                          duration_seconds=None, message='Running'))
    with TestClient(app) as client:
        job = next(j for j in client.get('/api/jobs?limit=1000').json() if j['id'] == 'stuck-job')
        assert job['status'] == 'failed'
        assert 'Interrupted' in job['message']


def test_csv_export_and_metrics_available():
    with TestClient(app) as client:
        csv_response = client.get('/api/jobs/export.csv')
        assert csv_response.status_code == 200
        assert csv_response.text.splitlines()[0].startswith('id,kind,status')
        metrics = client.get('/api/metrics')
        assert metrics.status_code == 200
        assert 'backup_success_rate' in metrics.json()


def test_storage_provider_detection():
    from app.main import storage_provider
    assert storage_provider(r'C:\sme\runtime\repository') is None
    assert storage_provider('s3:https://s3.eu-central-003.backblazeb2.com/recoverly-test') == 'Backblaze B2'
    assert storage_provider('b2:recoverly-test:/') == 'Backblaze B2'
    assert storage_provider('rclone:gdrive:recoverly-backups') == 'Google Drive (rclone)'
    assert storage_provider('s3:https://abc.r2.cloudflarestorage.com/b') == 'Cloudflare R2'
