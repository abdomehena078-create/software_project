"""Named application configurations used by the Flask application factory."""
import os
import secrets
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INSTANCE_DIR = ROOT / 'instance'


def development_secret():
    """Return a stable local key without generating files while importing config."""
    configured = os.environ.get('QUIZ_SESSION_SECRET')
    if configured:
        return configured
    secret_file = INSTANCE_DIR / '.cookie_secret'
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    if not secret_file.exists():
        secret_file.write_text(secrets.token_hex(32), encoding='ascii')
        try:
            os.chmod(secret_file, 0o600)
        except OSError:
            pass
    return secret_file.read_text(encoding='ascii').strip()


class BaseConfig:
    SECRET_KEY = None
    DATABASE = os.environ.get('QUIZ_DB') or None
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = False
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)
    MAX_CONTENT_LENGTH = 2_000_000
    TEMPLATE_FOLDER = str(ROOT / 'views')
    STATIC_FOLDER = str(ROOT / 'static')
    TESTING = False
    DEBUG = False


class DevelopmentConfig(BaseConfig):
    DEBUG = os.environ.get('QUIZ_DEBUG') == '1'


class TestingConfig(BaseConfig):
    TESTING = True
    SECRET_KEY = 'quiz-test-session-key'


class ProductionConfig(BaseConfig):
    SESSION_COOKIE_SECURE = True
    SECRET_KEY = os.environ.get('QUIZ_SESSION_SECRET')


CONFIGS = {
    'development': DevelopmentConfig,
    'testing': TestingConfig,
    'production': ProductionConfig,
}

# Kept as an import-compatible name for older project references.
Config = DevelopmentConfig
