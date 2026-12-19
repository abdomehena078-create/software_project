"""Part 1 - request middleware: session/auth loading, security headers and the HTTP error page."""
import secrets, time
from flask import request, session, g
import models as m
from controllers.helpers import page, go

def auth_middleware():
    uid=session.get('uid')
    g.user=m.query('SELECT id,full_name,email,role,status FROM users WHERE id=?',(uid,),one=True) if uid else None
    now_seconds=time.time()
    if g.user and (g.user['status']!='active' or now_seconds-session.get('seen',0)>1800):
        session.clear(); g.user=None
    if g.user: session['seen']=now_seconds
    session.setdefault('csrf',secrets.token_urlsafe(24))

def security_headers(response):
    if response.status_code==403 and getattr(g,'user',None):
        with m.conn() as db:
            m.audit(db,g.user['id'],'security.denied',request.path,request.method)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Referrer-Policy']='same-origin'
    response.headers['Cache-Control']='no-store'
    return response

def http_error(exc):
    if exc.code==401: return go('/login',request,'Please sign in.')
    return page(request,'error.html',status=exc.code,error_msg=exc.description),exc.code


def register_middleware(app):
    from werkzeug.exceptions import HTTPException
    app.before_request(auth_middleware)
    app.after_request(security_headers)
    app.register_error_handler(HTTPException, http_error)
