"""Application configuration (Part 1)."""
import os, secrets
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SECRET_FILE = ROOT / 'instance' / '.cookie_secret'
SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
if not SECRET_FILE.exists():
    SECRET_FILE.write_text(secrets.token_hex(32), encoding='ascii')
    try: os.chmod(SECRET_FILE, 0o600)
    except OSError: pass


class Config:
    SECRET_KEY = os.environ.get('QUIZ_SESSION_SECRET', SECRET_FILE.read_text().strip())
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = os.environ.get('QUIZ_COOKIE_SECURE') == '1'
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)
    MAX_CONTENT_LENGTH = 2_000_000
    TEMPLATE_FOLDER = str(ROOT / 'views')
    STATIC_FOLDER = str(ROOT / 'static')
