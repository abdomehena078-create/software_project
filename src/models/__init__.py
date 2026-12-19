"""Model layer: persistence helpers, users, audit trail, demo data and bonus services.

Controllers use it as `import models as m` (m.query, m.conn, m.now, m.audit, ...).
"""
from database.connection import conn, query, execute, now  # noqa: F401
from models.user import password_hash, verify_password  # noqa: F401
from models.audit import audit  # noqa: F401
from models.seed import init_db  # noqa: F401
