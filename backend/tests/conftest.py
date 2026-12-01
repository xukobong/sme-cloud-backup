"""Isolate every test run in a temporary data directory with its own Restic password."""
import os
import secrets
import tempfile
from pathlib import Path

_DATA = Path(tempfile.mkdtemp(prefix='backup-test-'))
os.environ['BACKUP_APP_DATA_DIR'] = str(_DATA)
# Set explicitly, never just unset: app.settings loads the project .env without overriding existing
# variables, so an unset value would be filled from .env and point tests at the real (cloud) repository.
os.environ['RESTIC_REPOSITORY'] = str(_DATA / 'repository')
_PASSWORD = _DATA / 'restic-password.txt'
_PASSWORD.write_text(secrets.token_urlsafe(32), encoding='utf-8')
os.environ['RESTIC_PASSWORD_FILE'] = str(_PASSWORD)
