"""Flask view layer: Jinja2 rendering and HTTP responses."""
import json
from flask import render_template, redirect, session, g, abort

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
