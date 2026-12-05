"""Controller layer: HTTP validation, permissions, and quiz workflows.

All state-changing endpoints require CSRF tokens. Time/deadlines are checked server side.
"""
import csv, io, json, random, secrets, os, time, math, threading, logging, sqlite3
from datetime import datetime, timezone, timedelta
from flask import Flask, request, session, g, jsonify, Response, redirect
from werkzeug.exceptions import HTTPException
from pathlib import Path
from . import models as m
from .views import page, go, error, register_filters
from . import bonus
from .bonus import csv_cell

ROOT = Path(__file__).resolve().parent.parent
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

def expire_overdue():
    with m.conn() as db:
        db.execute('BEGIN IMMEDIATE')
        overdue=db.execute("SELECT id FROM attempts WHERE state='active' AND deadline<=?",(m.now(),)).fetchall()
        for a in overdue: finalize(db,a['id'])

def start_deadline_worker():
    stop=threading.Event()
    def work():
        while not stop.wait(2):
            try: expire_overdue()
            except Exception: logging.exception('Deadline worker error')
    threading.Thread(target=work,daemon=True,name='quiz-deadlines').start()
    return stop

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

def JSONResponse(data,status_code=200):
    return jsonify(data),status_code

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

def snapshot(row):
    return json.dumps({k:row[k] for k in ('type','prompt','options','answer_key','rubric','version')})

def iso(v):
    try:
        dt=datetime.fromisoformat(v)
        if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    except (ValueError,TypeError): error('Invalid date/time.')

def status_of(q):
    if q['status']!='published': return 'draft'
    n=m.now()
    return 'upcoming' if n < q['opens_at'] else 'closed' if n >= q['closes_at'] else 'open'

def attempt_row(attempt_id):
    a=m.query('''SELECT a.*, q.course_id,q.title quiz_title,q.release_policy,q.status quiz_status,
                 q.closes_at,q.duration, e.student_id,e.status enroll_status, c.instructor_id
                 FROM attempts a JOIN quizzes q ON q.id=a.quiz_id
                 JOIN enrollments e ON e.id=a.enrollment_id JOIN courses c ON c.id=q.course_id
                 WHERE a.id=?''',(attempt_id,),one=True)
    if not a: error('Attempt not found',404)
    return a

def owner_attempt(request,a):
    u=must(request)
    if u['role']!='student' or u['id']!=a['student_id']: error('Not your attempt',403)

def finalize(db, attempt_id):
    a=db.execute('''SELECT a.*,q.release_policy FROM attempts a JOIN quizzes q ON q.id=a.quiz_id WHERE a.id=?''',(attempt_id,)).fetchone()
    if not a or a['state']!='active': return
    rows=db.execute('''SELECT ai.quiz_question_id,qq.points,qq.snapshot,r.id response_id,r.answer
                      FROM attempt_items ai JOIN quiz_questions qq ON qq.id=ai.quiz_question_id
                      LEFT JOIN responses r ON r.attempt_id=ai.attempt_id AND r.quiz_question_id=ai.quiz_question_id
                      WHERE ai.attempt_id=?''',(attempt_id,)).fetchall()
    score=0; written=False
    for r in rows:
        snap=json.loads(r['snapshot'])
        if snap['type']=='written':
            written=True
            if not r['response_id']:
                db.execute('''INSERT INTO responses(attempt_id,quiz_question_id,answer,saved_at)
                              VALUES(?,?,?,?)''',(attempt_id,r['quiz_question_id'],'{}',m.now()))
            continue
        ans=json.loads(r['answer']) if r['answer'] else {}
        selected=ans.get('selected',[])
        keys=json.loads(snap['answer_key'])
        points=float(r['points']) if isinstance(selected,list) and sorted(set(selected))==sorted(set(keys)) else 0.0
        if r['response_id']:
            db.execute('UPDATE responses SET awarded_points=? WHERE id=?',(points,r['response_id']))
        else:
            db.execute('''INSERT INTO responses(attempt_id,quiz_question_id,answer,saved_at,awarded_points)
                          VALUES(?,?,?,?,?)''',(attempt_id,r['quiz_question_id'],'{}',m.now(),points))
        score+=points
    release_at=m.now() if a['release_policy']=='immediate' and not written else None
    db.execute('''UPDATE attempts SET state='submitted', submitted_at=?,score=?,released_at=? WHERE id=?''',
               (m.now(),round(score,2),release_at,attempt_id))

def if_expired(attempt_id):
    with m.conn() as db:
        db.execute('BEGIN IMMEDIATE')
        r=db.execute('SELECT state,deadline FROM attempts WHERE id=?',(attempt_id,)).fetchone()
        if r and r['state']=='active' and m.now()>=r['deadline']:
            finalize(db,attempt_id)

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

@app.get('/courses')
def courses():
    u=must(request,'admin','instructor')
    rows=m.query('SELECT c.*,u.full_name instructor FROM courses c JOIN users u ON c.instructor_id=u.id WHERE (? = \'admin\' OR c.instructor_id=?) ORDER BY c.id DESC',(u['role'],u['id']))
    teachers=m.query("SELECT id,full_name FROM users WHERE role='instructor' AND status='active'")
    return page(request,'courses.html',courses=rows,teachers=teachers)

@app.post('/courses/new')
def course_new():
    u=must(request,'admin','instructor');f=form(request)
    code=str(f.get('code','')).strip().upper();title=str(f.get('title','')).strip();term=str(f.get('term','')).strip()
    instructor=positive(f.get('instructor_id') or u['id'],'Instructor',True) if u['role']=='admin' else u['id']
    if not code or not title or not term: error('Code, title and term are required.')
    if not m.query("SELECT id FROM users WHERE id=? AND role='instructor'",(instructor,),one=True): error('Choose a valid instructor.')
    try:
        with m.conn() as db:
            cur=db.execute('INSERT INTO courses(code,title,term,status,instructor_id) VALUES(?,?,?,\'active\',?)',(code,title,term,instructor))
            m.audit(db,u['id'],'course.create',f'course:{cur.lastrowid}')
    except Exception as ex:
        if 'UNIQUE' in str(ex): error('Course code already exists in this term.')
        raise
    return go('/courses',request,'Course created.')

@app.get('/courses/<int:course_id>')
def course_detail(course_id):
    c=course_rights(request,course_id)
    rosters=m.query('''SELECT e.*,u.full_name,u.email FROM enrollments e JOIN users u ON e.student_id=u.id
                       WHERE e.course_id=? ORDER BY u.full_name''',(course_id,))
    students=m.query("SELECT id,full_name,email FROM users WHERE role='student' AND status='active' ORDER BY full_name")
    return page(request,'course.html',course=c,rosters=rosters,students=students)

@app.post('/courses/<int:course_id>/edit')
def course_edit(course_id):
    u=must(request,'admin','instructor');c=course_rights(request,course_id);f=form(request)
    code=str(f.get('code','')).strip().upper();title=str(f.get('title','')).strip();term=str(f.get('term','')).strip()
    if not code or not title or not term: error('Code, title and term are required.')
    try:
        with m.conn() as db:
            db.execute('UPDATE courses SET code=?,title=?,term=? WHERE id=?',(code,title,term,course_id))
            m.audit(db,u['id'],'course.edit',f'course:{course_id}')
    except Exception as ex:
        if 'UNIQUE' in str(ex): error('Duplicate code and term.')
        raise
    return go(f'/courses/{course_id}',request,'Course updated.')

@app.post('/courses/<int:course_id>/toggle')
def course_toggle(course_id):
    u=must(request,'admin','instructor');c=course_rights(request,course_id);form(request)
    new='archived' if c['status']=='active' else 'active'
    with m.conn() as db:
        db.execute('UPDATE courses SET status=? WHERE id=?',(new,course_id))
        m.audit(db,u['id'],'course.status',f'course:{course_id}',new)
    return go(f'/courses/{course_id}',request,'Course status updated.')

@app.post('/courses/<int:course_id>/roster/add')
def roster_add(course_id):
    u=must(request,'admin','instructor');course_rights(request,course_id);f=form(request)
    student=m.query("SELECT id FROM users WHERE email=? AND role='student' AND status='active'",(str(f.get('email','')).strip().lower(),),one=True)
    if not student: error('Unknown active student university account.')
    with m.conn() as db:
        existing=db.execute('SELECT * FROM enrollments WHERE course_id=? AND student_id=?',(course_id,student['id'])).fetchone()
        if existing and existing['status']=='active': error('Student already enrolled.')
        if existing: db.execute("UPDATE enrollments SET status='active',joined_at=? WHERE id=?",(m.now(),existing['id']))
        else: db.execute('INSERT INTO enrollments(course_id,student_id,status,joined_at) VALUES(?,?,\'active\',?)',(course_id,student['id'],m.now()))
        m.audit(db,u['id'],'roster.add',f'course:{course_id}',student['id'])
    return go(f'/courses/{course_id}',request,'Student enrolled.')

@app.post('/courses/<int:course_id>/roster/<int:student_id>/remove')
def roster_remove(course_id,student_id):
    u=must(request,'admin','instructor');course_rights(request,course_id);form(request)
    with m.conn() as db:
        db.execute("UPDATE enrollments SET status='removed' WHERE course_id=? AND student_id=?",(course_id,student_id))
        m.audit(db,u['id'],'roster.remove',f'course:{course_id}',student_id)
    return go(f'/courses/{course_id}',request,'Enrollment removed; history preserved.')

@app.get('/courses/<int:course_id>/questions')
def question_list(course_id):
    search,type,topic,status=(request.args.get(k,d) for k,d in [('search',''),('type',''),('topic',''),('status','active')])
    c=course_rights(request,course_id)
    sql='SELECT * FROM questions WHERE course_id=? AND prompt LIKE ? AND topic LIKE ?'
    args=[course_id,'%'+search+'%','%'+topic+'%']
    if type: sql+=' AND type=?';args.append(type)
    if status: sql+=' AND status=?';args.append(status)
    rows=m.query(sql+' ORDER BY id DESC',args)
    targets=m.query("SELECT id,code,title,term FROM courses WHERE id!=? AND status='active' AND (?='admin' OR instructor_id=?) ORDER BY code",(course_id,g.user['role'],g.user['id']))
    return page(request,'questions.html',course=c,questions=rows,search=search,qtype=type,topic=topic,status=status,targets=targets)

def question_input(f):
    typ=str(f.get('type',''));prompt=str(f.get('prompt','')).strip();topic=str(f.get('topic','')).strip()
    if typ not in ('single','multi','boolean','written') or not prompt: error('Question type and prompt required.')
    points=positive(f.get('points'), 'Point value')
    rubric=str(f.get('rubric','')).strip()
    opts=[];keys=[]
    if typ=='boolean': opts=['True','False']; keys=[int(f.get('boolean_key','0'))]
    elif typ in ('single','multi'):
        opts=[x.strip() for x in str(f.get('options','')).split('\n') if x.strip()]
        if len(opts)<2 or len(set(opts))!=len(opts): error('Provide at least two distinct options, one per line.')
        try:keys=sorted(set(int(x.strip())-1 for x in str(f.get('answer_key','')).split(',') if x.strip()))
        except ValueError:error('Answer key must be option numbers (1,2,...)')
        if not keys or min(keys)<0 or max(keys)>=len(opts): error('Answer key must reference existing option numbers.')
        if typ=='single' and len(keys)!=1: error('Single choice needs exactly one answer.')
    return {'type':typ,'prompt':prompt,'topic':topic,'points':points,'rubric':rubric,'options':json.dumps(opts),'answer_key':json.dumps(keys)}

@app.get('/courses/<int:course_id>/questions/new')
def question_new_page(course_id):
    return page(request,'question_form.html',course=course_rights(request,course_id),question=None)

@app.post('/courses/<int:course_id>/questions/new')
def question_new_post(course_id):
    u=must(request,'admin','instructor');course_rights(request,course_id);f=form(request);data=question_input(f)
    with m.conn() as db:
        cur=db.execute('''INSERT INTO questions(course_id,type,prompt,topic,points,rubric,options,answer_key)
                          VALUES(?,?,?,?,?,?,?,?)''',(course_id,*(data[k] for k in ('type','prompt','topic','points','rubric','options','answer_key'))))
        m.audit(db,u['id'],'question.create',f'question:{cur.lastrowid}')
    return go(f'/courses/{course_id}/questions',request,'Question created.')

@app.get('/questions/<int:question_id>/edit')
def question_edit_page(question_id):
    q=m.query('SELECT * FROM questions WHERE id=?',(question_id,),one=True)
    if not q:error('Question not found',404)
    c=course_rights(request,q['course_id'])
    return page(request,'question_form.html',course=c,question=q)

@app.post('/questions/<int:question_id>/edit')
def question_edit_post(question_id):
    q=m.query('SELECT * FROM questions WHERE id=?',(question_id,),one=True)
    if not q:error('Question not found',404)
    u=must(request,'admin','instructor');course_rights(request,q['course_id']);f=form(request)
    data=question_input(f)
    used=m.query('''SELECT qq.id FROM quiz_questions qq JOIN quizzes z ON z.id=qq.quiz_id
                    WHERE qq.question_id=? AND z.status='published' LIMIT 1''',(question_id,),one=True)
    with m.conn() as db:
        if used:
            cur=db.execute('''INSERT INTO questions(course_id,type,prompt,topic,points,rubric,options,answer_key,version,parent_id)
                              VALUES(?,?,?,?,?,?,?,?,?,?)''',
                          (q['course_id'],*(data[k] for k in ('type','prompt','topic','points','rubric','options','answer_key')),
                           q['version']+1,q['parent_id'] or q['id']))
            db.execute("UPDATE questions SET status='archived' WHERE id=?",(question_id,))
            target=cur.lastrowid
        else:
            db.execute('''UPDATE questions SET type=?,prompt=?,topic=?,points=?,rubric=?,options=?,answer_key=? WHERE id=?''',
                       (*(data[k] for k in ('type','prompt','topic','points','rubric','options','answer_key')),question_id))
            target=question_id
        m.audit(db,u['id'],'question.edit',f'question:{question_id}',f'new:{target}')
    return go(f'/courses/{q["course_id"]}/questions',request,'Saved. Published versions remain unchanged.')

@app.post('/questions/<int:question_id>/archive')
def question_archive(question_id):
    q=m.query('SELECT * FROM questions WHERE id=?',(question_id,),one=True)
    if not q:error('Not found',404)
    u=must(request,'admin','instructor');course_rights(request,q['course_id']);form(request)
    with m.conn() as db:
        db.execute("UPDATE questions SET status='archived' WHERE id=?",(question_id,))
        m.audit(db,u['id'],'question.archive',f'question:{question_id}')
    return go(f'/courses/{q["course_id"]}/questions')

@app.get('/courses/<int:course_id>/quizzes')
def quiz_list(course_id):
    c=course_rights(request,course_id)
    rows=m.query('''SELECT q.*,(SELECT COUNT(*) FROM quiz_questions WHERE quiz_id=q.id) item_count
                    FROM quizzes q WHERE q.course_id=? ORDER BY q.id DESC''',(course_id,))
    return page(request,'quizzes.html',course=c,quizzes=rows)

def quiz_data(f):
    title=str(f.get('title','')).strip()
    if not title:error('Quiz title required')
    opens=iso(str(f.get('opens_at','')));closes=iso(str(f.get('closes_at','')))
    if closes<=opens:error('Closing time must be later than opening time.')
    duration=positive(f.get('duration'),'Duration',True);limit=positive(f.get('attempt_limit'),'Attempt limit',True)
    release=str(f.get('release_policy','manual'))
    if release not in ('manual','immediate'):error('Invalid release policy')
    return title,str(f.get('instructions','')),opens,closes,duration,limit,release,int(f.get('shuffle_questions')=='on'),int(f.get('shuffle_choices')=='on')

@app.post('/courses/<int:course_id>/quizzes/new')
def quiz_new(course_id):
    u=must(request,'admin','instructor');course_rights(request,course_id);f=form(request)
    data=quiz_data(f)
    with m.conn() as db:
        cur=db.execute('''INSERT INTO quizzes(course_id,title,instructions,opens_at,closes_at,duration,attempt_limit,
                          release_policy,shuffle_questions,shuffle_choices) VALUES(?,?,?,?,?,?,?,?,?,?)''',(course_id,*data))
        m.audit(db,u['id'],'quiz.create',f'quiz:{cur.lastrowid}')
    return go(f'/quizzes/{cur.lastrowid}/edit',request,'Quiz draft created. Add questions and publish.')

@app.get('/quizzes/<int:quiz_id>/edit')
def quiz_edit_page(quiz_id):
    q,c=quiz_rights(request,quiz_id)
    items=m.query('''SELECT qq.*,json_extract(qq.snapshot,'$.prompt') prompt,json_extract(qq.snapshot,'$.type') type FROM quiz_questions qq
                     WHERE qq.quiz_id=? ORDER BY qq.position,qq.id''',(quiz_id,))
    bank=m.query("SELECT id,prompt,points,type FROM questions WHERE course_id=? AND status='active' ORDER BY id DESC",(c['id'],))
    return page(request,'quiz_edit.html',quiz=q,course=c,items=items,bank=bank)

@app.post('/quizzes/<int:quiz_id>/settings')
def quiz_settings(quiz_id):
    u=must(request,'admin','instructor');q,c=quiz_rights(request,quiz_id);f=form(request)
    if q['status']=='published':error('Published settings locked to preserve active attempts. Create a new quiz version.')
    data=quiz_data(f)
    with m.conn() as db:
        db.execute('''UPDATE quizzes SET title=?,instructions=?,opens_at=?,closes_at=?,duration=?,attempt_limit=?,
                      release_policy=?,shuffle_questions=?,shuffle_choices=? WHERE id=?''',(*data,quiz_id))
        m.audit(db,u['id'],'quiz.settings',f'quiz:{quiz_id}')
    return go(f'/quizzes/{quiz_id}/edit',request,'Settings saved.')

@app.post('/quizzes/<int:quiz_id>/items/add')
def quiz_add_item(quiz_id):
    u=must(request,'admin','instructor');q,c=quiz_rights(request,quiz_id);f=form(request)
    if q['status']=='published':error('Published quiz cannot be changed.')
    qid=positive(f.get('question_id'),'Question',True);item=m.query('SELECT * FROM questions WHERE id=? AND course_id=? AND status=\'active\'',(qid,c['id']),one=True)
    if not item:error('Choose an active question from this course.')
    if m.query('SELECT id FROM quiz_questions WHERE quiz_id=? AND question_id=?',(quiz_id,qid),one=True):error('Question already included.')
    with m.conn() as db:
        pos=db.execute('SELECT COALESCE(MAX(position),0)+1 FROM quiz_questions WHERE quiz_id=?',(quiz_id,)).fetchone()[0]
        db.execute('''INSERT INTO quiz_questions(quiz_id,question_id,position,points,snapshot) VALUES(?,?,?,?,?)''',
                   (quiz_id,qid,pos,item['points'],snapshot(item)))
        m.audit(db,u['id'],'quiz.item.add',f'quiz:{quiz_id}',qid)
    return go(f'/quizzes/{quiz_id}/edit')

@app.post('/quizzes/<int:quiz_id>/items/<int:item_id>/update')
def quiz_item_update(quiz_id,item_id):
    u=must(request,'admin','instructor');q,c=quiz_rights(request,quiz_id);f=form(request)
    if q['status']=='published':error('Published quiz cannot be changed.')
    if not m.query('SELECT id FROM quiz_questions WHERE quiz_id=? AND id=?',(quiz_id,item_id),one=True):error('Item not found.',404)
    action=str(f.get('action','save'))
    with m.conn() as db:
        if action=='remove':db.execute('DELETE FROM quiz_questions WHERE id=?',(item_id,))
        else:
            points=positive(f.get('points'),'Points'); pos=positive(f.get('position'),'Position',True)
            db.execute('UPDATE quiz_questions SET points=?,position=? WHERE id=?',(points,pos,item_id))
        m.audit(db,u['id'],'quiz.item.update',f'quiz:{quiz_id}',action)
    return go(f'/quizzes/{quiz_id}/edit')

@app.post('/quizzes/<int:quiz_id>/publish')
def quiz_publish(quiz_id):
    u=must(request,'admin','instructor');q,c=quiz_rights(request,quiz_id);form(request)
    if c['status']!='active':error('Archived courses cannot publish quizzes.')
    items=m.query('SELECT * FROM quiz_questions WHERE quiz_id=?',(quiz_id,))
    if not items:error('Add at least one question.')
    for item in items:
        s=json.loads(item['snapshot'])
        if s['type']!='written' and not json.loads(s['answer_key']):error('Objective answer key incomplete.')
    with m.conn() as db:
        db.execute("UPDATE quizzes SET status='published',published_at=? WHERE id=? AND status='draft'",(m.now(),quiz_id))
        m.audit(db,u['id'],'quiz.publish',f'quiz:{quiz_id}')
    return go(f'/courses/{c["id"]}/quizzes',request,'Quiz published.')

@app.get('/my/quizzes')
def my_quizzes():
    u=must(request,'student')
    rows=m.query('''SELECT q.*,c.code course_code,c.title course_title,
                    (SELECT COUNT(*) FROM attempts a WHERE a.quiz_id=q.id AND a.enrollment_id=e.id) used,
                    (SELECT id FROM attempts a WHERE a.quiz_id=q.id AND a.enrollment_id=e.id AND a.state='active' ORDER BY id DESC LIMIT 1) active_attempt
                    FROM quizzes q JOIN courses c ON c.id=q.course_id
                    JOIN enrollments e ON e.course_id=c.id
                    WHERE e.student_id=? AND e.status='active' AND c.status='active' AND q.status='published'
                    ORDER BY q.opens_at DESC''',(u['id'],))
    for r in rows:r['window_status']=status_of(r)
    released=m.query('''SELECT a.id,q.title FROM attempts a JOIN quizzes q ON q.id=a.quiz_id
                         JOIN enrollments e ON e.id=a.enrollment_id
                         WHERE e.student_id=? AND a.released_at IS NOT NULL ORDER BY a.released_at DESC LIMIT 3''',(u['id'],))
    return page(request,'my_quizzes.html',quizzes=rows,released=released)

@app.get('/my/results')
def my_results():
    u=must(request,'student')
    rows=m.query('''SELECT a.id,a.state,a.score,a.released_at,a.submitted_at,q.title quiz_title,c.code course_code
                    FROM attempts a JOIN enrollments e ON e.id=a.enrollment_id
                    JOIN quizzes q ON q.id=a.quiz_id JOIN courses c ON c.id=q.course_id
                    WHERE e.student_id=? ORDER BY a.id DESC''',(u['id'],))
    return page(request,'my_results.html',attempts=rows)

@app.post('/quizzes/<int:quiz_id>/start')
def start(quiz_id):
    u=must(request,'student');form(request)
    with m.conn() as db:
        db.execute('BEGIN IMMEDIATE')
        q=db.execute('''SELECT q.*,c.status course_status,e.id enrollment_id,e.status enroll_status
                        FROM quizzes q JOIN courses c ON c.id=q.course_id
                        JOIN enrollments e ON e.course_id=c.id AND e.student_id=? WHERE q.id=?''',(u['id'],quiz_id)).fetchone()
        if not q or q['status']!='published' or q['course_status']!='active' or q['enroll_status']!='active':error('Quiz not available.',403)
        if m.now()<q['opens_at'] or m.now()>=q['closes_at']:error('Quiz is outside its availability window.')
        active=db.execute("SELECT id,deadline FROM attempts WHERE quiz_id=? AND enrollment_id=? AND state='active'",(quiz_id,q['enrollment_id'])).fetchone()
        if active:
            if m.now()<active['deadline']:return go(f'/attempt/{active["id"]}')
            finalize(db,active['id'])
        count=db.execute('SELECT COUNT(*) FROM attempts WHERE quiz_id=? AND enrollment_id=?',(quiz_id,q['enrollment_id'])).fetchone()[0]
        if count>=q['attempt_limit']:error('Attempt limit reached.')
        started=datetime.now(timezone.utc)
        close=datetime.fromisoformat(q['closes_at']);deadline=min(started.replace(microsecond=0)+timedelta(minutes=q['duration']),close)
        cur=db.execute('INSERT INTO attempts(quiz_id,enrollment_id,started_at,deadline,state) VALUES(?,?,?,?,\'active\')',
                       (quiz_id,q['enrollment_id'],started.isoformat(),deadline.isoformat()))
        attempt=cur.lastrowid
        items=db.execute('SELECT * FROM quiz_questions WHERE quiz_id=? ORDER BY position,id',(quiz_id,)).fetchall()
        items=list(items)
        if q['shuffle_questions']:random.SystemRandom().shuffle(items)
        for pos,item in enumerate(items,1):
            s=json.loads(item['snapshot']);order=list(range(len(json.loads(s['options']))))
            if q['shuffle_choices'] and s['type'] in ('single','multi'):random.SystemRandom().shuffle(order)
            db.execute('''INSERT INTO attempt_items(attempt_id,quiz_question_id,position,choice_order) VALUES(?,?,?,?)''',
                       (attempt,item['id'],pos,json.dumps(order)))
        m.audit(db,u['id'],'attempt.start',f'attempt:{attempt}')
    return go(f'/attempt/{attempt}')

@app.get('/attempt/<int:attempt_id>')
def attempt_page(attempt_id):
    a=attempt_row(attempt_id);owner_attempt(request,a);if_expired(attempt_id);a=attempt_row(attempt_id)
    if a['state']!='active':return go(f'/results/{attempt_id}')
    rows=m.query('''SELECT ai.*,qq.points,qq.snapshot,r.answer,r.saved_at,r.revision
                    FROM attempt_items ai JOIN quiz_questions qq ON qq.id=ai.quiz_question_id
                    LEFT JOIN responses r ON r.attempt_id=ai.attempt_id AND r.quiz_question_id=ai.quiz_question_id
                    WHERE ai.attempt_id=? ORDER BY ai.position''',(attempt_id,))
    for x in rows:
        s=json.loads(x['snapshot']);x.update({'type':s['type'],'prompt':s['prompt'],
                 'choices':list(enumerate(json.loads(s['options']))),
                 'answer':json.loads(x['answer']) if x['answer'] else {}, 'revision':x['revision'] or 0})
        order=json.loads(x['choice_order']);x['choices']=[x['choices'][i] for i in order]
    return page(request,'attempt.html',attempt=a,items=rows,deadline=a['deadline'])

@app.post('/attempt/<int:attempt_id>/save')
def save(attempt_id):
    a=attempt_row(attempt_id);owner_attempt(request,a)
    if not secrets.compare_digest(request.headers.get('x-csrf-token','').encode('utf-8'),session.get('csrf','').encode('utf-8')):
        return JSONResponse({'error':'Invalid CSRF token'},status_code=403)
    if_expired(attempt_id);a=attempt_row(attempt_id)
    if a['state']!='active' or m.now()>=a['deadline']:
        return JSONResponse({'error':'Deadline reached; editing locked.'},status_code=409)
    try:
        payload=request.get_json(silent=True);qid=int(payload.get('quiz_question_id'))
        revision=int(payload.get('revision',0));ans=payload.get('answer',{})
        item=m.query('''SELECT qq.snapshot FROM attempt_items ai JOIN quiz_questions qq ON qq.id=ai.quiz_question_id
                        WHERE ai.attempt_id=? AND ai.quiz_question_id=?''',(attempt_id,qid),one=True)
        if not item:return JSONResponse({'error':'Unknown quiz item'},status_code=400)
        snap=json.loads(item['snapshot'])
        if not isinstance(ans,dict):raise ValueError()
        if snap['type']=='written':
            txt=ans.get('text','')
            if not isinstance(txt,str) or len(txt)>5000:raise ValueError()
            answer={'text':txt}
        else:
            sel=ans.get('selected',[])
            if not isinstance(sel,list) or any(type(n)!=int for n in sel):raise ValueError()
            opts=json.loads(snap['options'])
            if len(sel)>len(opts) or len(set(sel))!=len(sel) or any(n<0 or n>=len(opts) for n in sel):raise ValueError()
            if snap['type'] in ('single','boolean') and len(sel)>1:raise ValueError()
            answer={'selected':sel}
    except (TypeError,ValueError,KeyError,AttributeError):
        return JSONResponse({'error':'Invalid or oversized response.'},status_code=400)
    with m.conn() as db:
        db.execute('BEGIN IMMEDIATE')
        state=db.execute('SELECT state,deadline FROM attempts WHERE id=?',(attempt_id,)).fetchone()
        if state['state']!='active' or m.now()>=state['deadline']:
            return JSONResponse({'error':'Deadline reached; editing locked.'},status_code=409)
        old=db.execute('SELECT * FROM responses WHERE attempt_id=? AND quiz_question_id=?',(attempt_id,qid)).fetchone()
        if old and old['revision']!=revision:
            return JSONResponse({'error':'Save conflict. Refresh to see the last server-confirmed answer.',
                                 'revision':old['revision'],'saved_at':old['saved_at']},status_code=409)
        if not old and revision!=0:return JSONResponse({'error':'Save conflict. Refresh the quiz.'},status_code=409)
        stamp=m.now()
        if old:
            newrev=revision+1
            db.execute('UPDATE responses SET answer=?,saved_at=?,revision=? WHERE id=?',
                       (json.dumps(answer),stamp,newrev,old['id']))
        else:
            newrev=1
            db.execute('INSERT INTO responses(attempt_id,quiz_question_id,answer,saved_at,revision) VALUES(?,?,?,?,?)',
                       (attempt_id,qid,json.dumps(answer),stamp,newrev))
    return JSONResponse({'ok':True,'saved_at':stamp,'revision':newrev})

@app.post('/attempt/<int:attempt_id>/submit')
def submit(attempt_id):
    a=attempt_row(attempt_id);owner_attempt(request,a);form(request)
    with m.conn() as db:
        db.execute('BEGIN IMMEDIATE')
        finalize(db,attempt_id)
        m.audit(db,g.user['id'],'attempt.submit',f'attempt:{attempt_id}')
    return go(f'/results/{attempt_id}',request,'Submission received.')

@app.get('/grading/<int:quiz_id>')
def grading_page(quiz_id):
    q,c=quiz_rights(request,quiz_id)
    rows=m.query('''SELECT a.id attempt_id,a.state,a.score,a.released_at,u.full_name student,
                  r.id response_id,r.answer,r.awarded_points,r.feedback,qq.points,qq.snapshot
                  FROM attempts a JOIN enrollments e ON e.id=a.enrollment_id
                  JOIN users u ON u.id=e.student_id
                  LEFT JOIN responses r ON r.attempt_id=a.id
                  LEFT JOIN quiz_questions qq ON qq.id=r.quiz_question_id
                  WHERE a.quiz_id=? AND a.state='submitted' ORDER BY a.id DESC''',(quiz_id,))
    attempts=m.query('''SELECT a.id,a.score,a.released_at,u.full_name student
                       FROM attempts a JOIN enrollments e ON e.id=a.enrollment_id JOIN users u ON u.id=e.student_id
                       WHERE a.quiz_id=? AND a.state='submitted' ORDER BY a.id DESC''',(quiz_id,))
    written=[]
    for row in rows:
        if row['snapshot'] and json.loads(row['snapshot'])['type']=='written':
            row['prompt']=json.loads(row['snapshot'])['prompt'];row['answer_text']=json.loads(row['answer'] or '{}').get('text','')
            written.append(row)
    return page(request,'grading.html',quiz=q,course=c,attempts=attempts,written=written)

@app.post('/grading/responses/<int:response_id>')
def grade_response(response_id):
    u=must(request,'admin','instructor');f=form(request)
    with m.conn() as db:
        r=db.execute('''SELECT r.*,qq.points,qq.snapshot,a.quiz_id,a.state,q.course_id
                        FROM responses r JOIN quiz_questions qq ON qq.id=r.quiz_question_id
                        JOIN attempts a ON a.id=r.attempt_id JOIN quizzes q ON q.id=a.quiz_id
                        WHERE r.id=?''',(response_id,)).fetchone()
        if not r:error('Response not found',404)
        course_rights(request,r['course_id'])
        if r['state']!='submitted' or json.loads(r['snapshot'])['type']!='written':error('Not a submitted written response.')
        try:points=float(f.get('points'))
        except (ValueError,TypeError):error('Enter a valid score.')
        if not math.isfinite(points) or points<0 or points>r['points']:error('Score out of range.')
        previous=r['awarded_points'];feedback=str(f.get('feedback',''))[:1500]
        db.execute('UPDATE responses SET awarded_points=?,graded_by=?,graded_at=?,feedback=? WHERE id=?',
                   (points,u['id'],m.now(),feedback,response_id))
        db.execute('''UPDATE attempts SET score=(SELECT COALESCE(SUM(awarded_points),0) FROM responses WHERE attempt_id=?)
                      WHERE id=?''',(r['attempt_id'],r['attempt_id']))
        m.audit(db,u['id'],'grade.change',f'response:{response_id}',f'{previous} => {points}')
    return go(f'/grading/{r["quiz_id"]}',request,'Written mark saved.')

@app.post('/quizzes/<int:quiz_id>/release')
def release(quiz_id):
    u=must(request,'admin','instructor');q,c=quiz_rights(request,quiz_id);f=form(request)
    selected=str(f.get('attempt_id','all'))
    with m.conn() as db:
        db.execute('BEGIN IMMEDIATE')
        sql="SELECT * FROM attempts WHERE quiz_id=? AND state='submitted'";args=[quiz_id]
        if selected!='all':
            try: aid=int(selected)
            except ValueError:error('Invalid attempt selection')
            sql+=' AND id=?';args.append(aid)
        attempts=db.execute(sql,args).fetchall()
        if not attempts:error('No submitted attempts for this selection.')
        for a in attempts:
            pending=db.execute('''SELECT COUNT(*) FROM quiz_questions qq LEFT JOIN responses r
                                  ON r.quiz_question_id=qq.id AND r.attempt_id=?
                                  WHERE qq.quiz_id=? AND json_extract(qq.snapshot,'$.type')='written'
                                  AND (r.id IS NULL OR r.awarded_points IS NULL)''',(a['id'],quiz_id)).fetchone()[0]
            if pending:error('Finish all manual grading before full release.')
        for a in attempts:
            db.execute('UPDATE attempts SET released_at=? WHERE id=?',(m.now(),a['id']))
            m.audit(db,u['id'],'grade.release',f'attempt:{a["id"]}')
    return go(f'/grading/{quiz_id}',request,'Results released to students.')

@app.get('/results/<int:attempt_id>')
def results(attempt_id):
    a=attempt_row(attempt_id);owner_attempt(request,a);if_expired(attempt_id);a=attempt_row(attempt_id)
    if not a['released_at']:
        return page(request,'result.html',attempt=a,items=[],released=False)
    rows=m.query('''SELECT ai.position,qq.points,qq.snapshot,r.answer,r.awarded_points,r.feedback
                    FROM attempt_items ai JOIN quiz_questions qq ON qq.id=ai.quiz_question_id
                    LEFT JOIN responses r ON r.attempt_id=ai.attempt_id AND r.quiz_question_id=ai.quiz_question_id
                    WHERE ai.attempt_id=? ORDER BY ai.position''',(attempt_id,))
    for r in rows:
        s=json.loads(r['snapshot']);r['prompt']=s['prompt'];r['type']=s['type'];r['answer_value']=json.loads(r['answer'] or '{}')
        r['options']=json.loads(s['options'])
    return page(request,'result.html',attempt=a,items=rows,released=True)

def report_rows(quiz_id,status):
    sql='''SELECT a.*,u.full_name student FROM attempts a
           JOIN enrollments e ON e.id=a.enrollment_id JOIN users u ON u.id=e.student_id WHERE a.quiz_id=?'''
    args=[quiz_id]
    if status in ('active','submitted'):sql+=' AND a.state=?';args.append(status)
    return m.query(sql+' ORDER BY a.id',args)

@app.get('/reports/<int:quiz_id>')
def reports(quiz_id):
    status=request.args.get('status','all')
    if status not in ('all','active','submitted'): error('Invalid report status.')
    q,c=quiz_rights(request,quiz_id);rows=report_rows(quiz_id,status)
    submitted=[r for r in rows if r['state']=='submitted']
    avg=sum(r['score'] for r in submitted)/len(submitted) if submitted else 0
    dist={'0-49%':0,'50-69%':0,'70-89%':0,'90-100%':0}
    maximum=m.query('SELECT COALESCE(SUM(points),0) points FROM quiz_questions WHERE quiz_id=?',(quiz_id,),one=True)['points']
    for r in submitted:
        p=(r['score']/maximum*100) if maximum else 0
        label='0-49%' if p<50 else '50-69%' if p<70 else '70-89%' if p<90 else '90-100%'
        dist[label]+=1
    stats=m.query('''SELECT qq.id,qq.position,qq.points, json_extract(qq.snapshot,'$.prompt') prompt,
                   SUM(CASE WHEN r.awarded_points=qq.points THEN 1 ELSE 0 END) full_credit,
                   COUNT(r.id) graded_count
                   FROM quiz_questions qq LEFT JOIN responses r ON r.quiz_question_id=qq.id
                   AND r.attempt_id IN (SELECT id FROM attempts WHERE quiz_id=? AND state='submitted')
                   WHERE qq.quiz_id=? GROUP BY qq.id ORDER BY qq.position''',(quiz_id,quiz_id))
    return page(request,'reports.html',quiz=q,course=c,rows=rows,average=round(avg,2),maximum=maximum,
                dist=dist,stats=stats,status=status)

@app.get('/reports/<int:quiz_id>/export')
def export_csv(quiz_id):
    status=request.args.get('status','all')
    if status not in ('all','active','submitted'): error('Invalid report status.')
    q,c=quiz_rights(request,quiz_id);rows=report_rows(quiz_id,status)
    buf=io.StringIO();writer=csv.writer(buf);writer.writerow(['Attempt ID','Student','Status','Submitted UTC','Score','Released UTC'])
    for x in rows:writer.writerow([x['id'],csv_cell(x['student']),x['state'],x['submitted_at'] or '',x['score'] if x['state']=='submitted' else '',x['released_at'] or ''])
    return Response(buf.getvalue(),mimetype='text/csv',
                             headers={'Content-Disposition':f'attachment; filename="quiz_{quiz_id}_{status}.csv"'})

@app.get('/admin')
def admin_page():
    must(request,'admin');users=m.query('SELECT id,full_name,email,role,status FROM users ORDER BY id')
    audit=m.query('SELECT * FROM audit_events ORDER BY id DESC LIMIT 25')
    return page(request,'admin.html',users=users,audits=audit)

@app.post('/admin/users/create')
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

@app.post('/admin/users/<int:user_id>/toggle')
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

@app.errorhandler(HTTPException)
def http_error(exc):
    if exc.code==401: return go('/login',request,'Please sign in.')
    return page(request,'error.html',status=exc.code,error_msg=exc.description),exc.code


# Bonus routes: same session, CSRF, database and course permissions as existing workflows.
@app.errorhandler(bonus.BonusError)
def bonus_error(exc):
    return page(request,'error.html',status=400,error_msg=str(exc)),400

def csv_download(body,filename):
    return Response(body,mimetype='text/csv',headers={'Content-Disposition':f'attachment; filename="{filename}"'})

@app.post('/courses/<int:course_id>/roster/import')
def roster_import(course_id):
    u=must(request,'admin','instructor'); c=course_rights(request,course_id); form(request)
    if c['status']!='active': error('Reopen the course before importing.')
    file=request.files.get('file')
    if not file or not file.filename: error('Choose a CSV file.')
    summary,rows=bonus.import_roster(course_id,file.stream.read(1_000_001),u['id'])
    return page(request,'roster_import.html',course=c,summary=summary,rows=rows)

@app.get('/courses/<int:course_id>/roster/export')
def roster_export(course_id):
    course_rights(request,course_id)
    return csv_download(bonus.roster_csv(course_id),f'course-{course_id}-roster.csv')

@app.post('/questions/<int:question_id>/copy')
def question_copy(question_id):
    u=must(request,'admin','instructor');f=form(request)
    q=m.query('SELECT * FROM questions WHERE id=?',(question_id,),one=True)
    if not q: error('Question not found',404)
    course_rights(request,q['course_id'])
    target=positive(f.get('target_course_id'),'Target course',True)
    c=course_rights(request,target)
    if c['status']!='active': error('Target course must be active.')
    new_id=bonus.copy_question(question_id,target,u['id'])
    return go(f'/courses/{target}/questions',request,f'Question copied successfully (#{new_id}).')

@app.post('/quizzes/<int:quiz_id>/clone')
def quiz_clone(quiz_id):
    u=must(request,'admin','instructor');q,c=quiz_rights(request,quiz_id);f=form(request)
    if c['status']!='active':error('Reopen course before cloning.')
    new_id=bonus.clone_quiz(quiz_id,str(f.get('title','')),u['id'])
    return go(f'/quizzes/{new_id}/edit',request,'Quiz cloned as a draft. Review its dates and publish when ready.')

def audit_view(course_id=None,export=False):
    c=course_rights(request,course_id) if course_id is not None else None
    if c is None: must(request,'admin')
    filters={k:request.args.get(k,'').strip() for k in ('start','end','actor_id','action','entity','search')}
    rows=bonus.audit_rows(course_id,filters)
    if export: return csv_download(bonus.audit_csv(rows),f'course-{course_id}-audit.csv' if c else 'system-audit.csv')
    base=f'/courses/{course_id}/audit' if c else '/admin/audit'
    from urllib.parse import urlencode
    return page(request,'audit.html',course=c,rows=rows,filters=filters,base=base,export_url=base+'/export?'+urlencode(filters))

@app.get('/courses/<int:course_id>/audit')
def course_audit(course_id): return audit_view(course_id)

@app.get('/courses/<int:course_id>/audit/export')
def course_audit_export(course_id): return audit_view(course_id,True)

@app.get('/admin/audit')
def admin_audit(): return audit_view()

@app.get('/admin/audit/export')
def admin_audit_export(): return audit_view(export=True)
