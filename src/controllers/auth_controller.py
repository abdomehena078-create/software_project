"""Part 1 - Authentication: landing redirect, sign in and sign out."""
import secrets, time
from flask import request, session, g
from ..models import database as m
from ..core.app import app, LOGIN_FAILURES
from ..core.views import page, go, error
from ..core.permissions import form

@app.get('/')
def index():
    u=g.user
    if not u: return go('/login')
    return go('/my/quizzes' if u['role']=='student' else '/courses')

@app.get('/login')
def login_page():
    return page(request,'login.html')

@app.post('/login')
def login_post():
    f=form(request)
    email=str(f.get('email','')).strip().lower(); password=str(f.get('password',''))
    ip=request.remote_addr or 'local'
    attempts=[t for t in LOGIN_FAILURES.get(ip,[]) if time.time()-t<300]
    if len(attempts)>=8: error('Too many sign-in attempts. Try again in five minutes.',429)
    u=m.query('SELECT * FROM users WHERE lower(email)=?',(email,),one=True)
    if not u or u['status']!='active' or not m.verify_password(password,u['password_hash']):
        attempts.append(time.time());LOGIN_FAILURES[ip]=attempts
        return page(request,'login.html',error_msg='Invalid credentials or inactive account.')
    LOGIN_FAILURES.pop(ip,None)
    session.clear()
    session.update({'uid':u['id'],'seen':time.time(),'csrf':secrets.token_urlsafe(24)})
    return go('/')

@app.post('/logout')
def logout():
    form(request);session.clear();return go('/login')
