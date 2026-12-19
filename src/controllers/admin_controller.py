"""Part 1 - Administration console: list users, create accounts, enable/disable accounts."""
from flask import Blueprint, request
import models as m
from controllers.helpers import page, go, error, must, form

bp = Blueprint('admin', __name__)

@bp.get('/admin')
def admin_page():
    must(request,'admin');users=m.query('SELECT id,full_name,email,role,status FROM users ORDER BY id')
    audit=m.query('SELECT * FROM audit_events ORDER BY id DESC LIMIT 25')
    return page(request,'admin.html',users=users,audits=audit)

@bp.post('/admin/users/create')
def admin_create():
    u=must(request,'admin');f=form(request)
    email=str(f.get('email','')).strip().lower();name=str(f.get('full_name','')).strip()
    role=str(f.get('role',''));password=str(f.get('password',''))
    if not email.endswith('@demo.edu') or not name or role not in ('admin','student','instructor') or len(password)<8:
        error('Demo accounts need a @demo.edu email, name, role and password of 8+ characters.')
    try:
        with m.conn() as db:
            cur=db.execute('INSERT INTO users(full_name,email,password_hash,role,status) VALUES(?,?,?,?,\'active\')',
                           (name,email,m.password_hash(password),role))
            m.audit(db,u['id'],'user.create',f'user:{cur.lastrowid}',role)
    except Exception as ex:
        if 'UNIQUE' in str(ex):error('Email already registered.')
        raise
    return go('/admin',request,'User created.')

@bp.post('/admin/users/<int:user_id>/toggle')
def admin_toggle(user_id):
    u=must(request,'admin');form(request)
    if user_id==u['id']:error('Cannot disable your current administrator account.')
    with m.conn() as db:
        target=db.execute('SELECT * FROM users WHERE id=?',(user_id,)).fetchone()
        if not target:error('Unknown account.',404)
        state='inactive' if target['status']=='active' else 'active'
        db.execute('UPDATE users SET status=? WHERE id=?',(state,user_id))
        m.audit(db,u['id'],'user.status',f'user:{user_id}',state)
    return go('/admin')
