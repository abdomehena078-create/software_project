"""Part 1 - Flask application object, configuration, middleware and global error handler.

All state-changing endpoints require CSRF tokens. Time/deadlines are checked server side.
"""
import secrets, os, time
from datetime import timedelta
from flask import Flask, request, session, g
from werkzeug.exceptions import HTTPException
from pathlib import Path
from ..models import database as m
from .views import page, go, register_filters

ROOT = Path(__file__).resolve().parents[2]
SECRET_FILE = ROOT / 'instance' / '.cookie_secret'
SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
if not SECRET_FILE.exists():
    SECRET_FILE.write_text(secrets.token_hex(32), encoding='ascii')
    try: os.chmod(SECRET_FILE, 0o600)
    except OSError: pass
app = Flask(__name__, template_folder=str(ROOT/'templates'), static_folder=str(ROOT/'static'))
app.config.update(SECRET_KEY=os.environ.get('QUIZ_SESSION_SECRET', SECRET_FILE.read_text().strip()),
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_SECURE=os.environ.get('QUIZ_COOKIE_SECURE')=='1',
                  PERMANENT_SESSION_LIFETIME=timedelta(minutes=30), MAX_CONTENT_LENGTH=2_000_000)
register_filters(app)
LOGIN_FAILURES = {}

@app.before_request
def auth_middleware():
    uid=session.get('uid')
    g.user=m.query('SELECT id,full_name,email,role,status FROM users WHERE id=?',(uid,),one=True) if uid else None
    now_seconds=time.time()
    if g.user and (g.user['status']!='active' or now_seconds-session.get('seen',0)>1800):
        session.clear(); g.user=None
    if g.user: session['seen']=now_seconds
    session.setdefault('csrf',secrets.token_urlsafe(24))

@app.after_request
def security_headers(response):
    if response.status_code==403 and getattr(g,'user',None):
        with m.conn() as db:
            m.audit(db,g.user['id'],'security.denied',request.path,request.method)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Referrer-Policy']='same-origin'
    response.headers['Cache-Control']='no-store'
    return response

@app.errorhandler(HTTPException)
def http_error(exc):
    if exc.code==401: return go('/login',request,'Please sign in.')
    return page(request,'error.html',status=exc.code,error_msg=exc.description),exc.code
