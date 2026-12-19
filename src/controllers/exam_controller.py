"""Part 3 - Student, Exam Engine & Grading.

Eligible quizzes, starting an attempt, countdown deadline, autosave, expiry handling,
background deadline worker, submit, automatic MCQ grading, manual essay grading,
result release and the student's results view.
"""
import json, random, secrets, threading, logging
from datetime import datetime, timezone, timedelta
from flask import Blueprint, request, session, g, jsonify
import models as m
from controllers.helpers import page, go, error, must, form, course_rights, quiz_rights
from services.grading_strategies import strategy_for

bp = Blueprint('exam', __name__)

def JSONResponse(data,status_code=200):
    return jsonify(data),status_code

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
        strategy=strategy_for(snap['type'])
        if strategy.requires_manual_grading:
            written=True
            if not r['response_id']:
                db.execute('''INSERT INTO responses(attempt_id,quiz_question_id,answer,saved_at)
                              VALUES(?,?,?,?)''',(attempt_id,r['quiz_question_id'],'{}',m.now()))
            continue
        ans=json.loads(r['answer']) if r['answer'] else {}
        selected=ans.get('selected',[])
        keys=json.loads(snap['answer_key'])
        points=strategy.score(selected,keys,r['points'])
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

@bp.get('/my/quizzes')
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

@bp.get('/my/results')
def my_results():
    u=must(request,'student')
    rows=m.query('''SELECT a.id,a.state,a.score,a.released_at,a.submitted_at,q.title quiz_title,c.code course_code
                    FROM attempts a JOIN enrollments e ON e.id=a.enrollment_id
                    JOIN quizzes q ON q.id=a.quiz_id JOIN courses c ON c.id=q.course_id
                    WHERE e.student_id=? ORDER BY a.id DESC''',(u['id'],))
    return page(request,'my_results.html',attempts=rows)

@bp.post('/quizzes/<int:quiz_id>/start')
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

@bp.get('/attempt/<int:attempt_id>')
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

@bp.post('/attempt/<int:attempt_id>/save')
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

@bp.post('/attempt/<int:attempt_id>/submit')
def submit(attempt_id):
    a=attempt_row(attempt_id);owner_attempt(request,a);form(request)
    with m.conn() as db:
        db.execute('BEGIN IMMEDIATE')
        finalize(db,attempt_id)
        m.audit(db,g.user['id'],'attempt.submit',f'attempt:{attempt_id}')
    return go(f'/results/{attempt_id}',request,'Submission received.')

@bp.get('/grading/<int:quiz_id>')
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

@bp.post('/grading/responses/<int:response_id>')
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
        try:points=strategy_for('written').validate_score(f.get('points'),r['points'])
        except ValueError as exc:error(str(exc))
        previous=r['awarded_points'];feedback=str(f.get('feedback',''))[:1500]
        db.execute('UPDATE responses SET awarded_points=?,graded_by=?,graded_at=?,feedback=? WHERE id=?',
                   (points,u['id'],m.now(),feedback,response_id))
        db.execute('''UPDATE attempts SET score=(SELECT COALESCE(SUM(awarded_points),0) FROM responses WHERE attempt_id=?)
                      WHERE id=?''',(r['attempt_id'],r['attempt_id']))
        m.audit(db,u['id'],'grade.change',f'response:{response_id}',f'{previous} => {points}')
    return go(f'/grading/{r["quiz_id"]}',request,'Written mark saved.')

@bp.post('/quizzes/<int:quiz_id>/release')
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

@bp.get('/results/<int:attempt_id>')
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
