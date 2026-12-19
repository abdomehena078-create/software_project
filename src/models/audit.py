"""Part 1 - audit trail helper: records sensitive actions in audit_events."""
from database.connection import now

def audit(db, user_id, action, target, data=''):
    db.execute('INSERT INTO audit_events(actor_id,action,target,detail,created_at) VALUES(?,?,?,?,?)',
               (user_id, action, target, str(data)[:500], now()))
