"""Application configuration. Secrets are supplied by environment, not the API."""
from pathlib import Path
import os
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parents[2]
load_dotenv(BASE / '.env')
DATA_DIR = Path(os.environ.get('BACKUP_APP_DATA_DIR', str(BASE / 'runtime'))).expanduser().resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_FILE = DATA_DIR / 'configuration.json'
DB_FILE = DATA_DIR / 'jobs.sqlite3'
RESTORE_ROOT = DATA_DIR / 'restored'
RESTORE_ROOT.mkdir(parents=True, exist_ok=True)


def restic_env() -> dict[str, str]:
    """Build a minimally altered process environment for Restic."""
    env = dict(os.environ)
    if not env.get('RESTIC_REPOSITORY'):
        env['RESTIC_REPOSITORY'] = str(DATA_DIR / 'repository')
    if not env.get('RESTIC_PASSWORD_FILE'):
        env['RESTIC_PASSWORD_FILE'] = str(DATA_DIR / 'restic-password.txt')
    return env


def repository_ready() -> bool:
    env = restic_env()
    password_file = Path(env['RESTIC_PASSWORD_FILE'])
    return bool(env.get('RESTIC_REPOSITORY') and password_file.is_file())
