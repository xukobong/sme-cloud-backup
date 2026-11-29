"""Isolate every test run in a temporary data directory with its own Restic password."""
import os
import secrets
import tempfile
from pathlib import Path

_DATA = Path(tempfile.mkdtemp(prefix='backup-test-'))
os.environ['BACKUP_APP_DATA_DIR'] = str(_DATA)
os.environ.pop('RESTIC_REPOSITORY', None)
_PASSWORD = _DATA / 'restic-password.txt'
_PASSWORD.write_text(secrets.token_urlsafe(32), encoding='utf-8')
os.environ['RESTIC_PASSWORD_FILE'] = str(_PASSWORD)
