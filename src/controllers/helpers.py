"""Part 1 - shared helpers used by every controller: rendering/redirect/error helpers
and the permission + validation helpers (must, form, positive, course_rights, quiz_rights)."""
import json, secrets, math
from flask import render_template, redirect, session, g, abort
import models as m

def page(request, template, **data):
    data.setdefault('user', getattr(g,'user',None))
    data.setdefault('csrf', session.get('csrf',''))
    data.setdefault('notice', session.pop('flash',None))
    return render_template(template, **data)

def go(url, request=None, notice=None):
    if notice: session['flash']=notice
    return redirect(url,code=303)

def error(msg, code=400):
    abort(code,description=msg)

def register_filters(app):
    app.jinja_env.filters['fromjson']=lambda v: json.loads(v or '[]')
    app.jinja_env.filters['answer_numbers']=lambda v: ','.join(str(i+1) for i in json.loads(v or '[]'))


def must(request,*roles):
    u=g.user
    if not u: error('Please sign in.',401)
    if roles and u['role'] not in roles: error('Not authorized.',403)
    return u

def form(request):
    f=request.form
    if not secrets.compare_digest(str(f.get('_csrf','')).encode('utf-8'), session.get('csrf','').encode('utf-8')):
        error('CSRF token invalid. Refresh the page and try again.',403)
    return f

def positive(v, field, as_int=False):
    try:
        x = int(v) if as_int else float(v)
        if not math.isfinite(x) or x<=0: raise ValueError()
        return x
    except Exception: error(f'{field} must be positive.')

def course_rights(request,course_id,allow_admin=True):
    u=must(request,'admin','instructor')
    c=m.query('SELECT * FROM courses WHERE id=?',(course_id,),one=True)
    if not c: error('Course not found',404)
    if u['role']=='instructor' and c['instructor_id']!=u['id']: error('Not authorized for this course.',403)
    return c

def quiz_rights(request,quiz_id):
    q=m.query('SELECT * FROM quizzes WHERE id=?',(quiz_id,),one=True)
    if not q: error('Quiz not found',404)
    c=course_rights(request,q['course_id'])
    return q,c
