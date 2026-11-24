"""Lightweight contract tests; use a temporary data directory in CI."""
import os
import tempfile
from pathlib import Path
os.environ['BACKUP_APP_DATA_DIR'] = tempfile.mkdtemp(prefix='backup-test-')
from fastapi.testclient import TestClient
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
