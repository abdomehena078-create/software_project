"""Part 2 - Instructor, Course Management & Quiz Builder.

Courses, student enrollment, question bank (MCQ / essay), quiz creation,
timing / points / attempt limits, adding questions to a quiz, and publishing.
"""
import json
from datetime import datetime, timezone
from flask import Blueprint, request, g
import models as m
from controllers.helpers import page, go, error, must, form, positive, course_rights, quiz_rights

bp = Blueprint('instructor', __name__)

def snapshot(row):
    return json.dumps({k:row[k] for k in ('type','prompt','options','answer_key','rubric','version')})

def iso(v):
    try:
        dt=datetime.fromisoformat(v)
        if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    except (ValueError,TypeError): error('Invalid date/time.')

@bp.get('/courses')
def courses():
    u=must(request,'admin','instructor')
    rows=m.query('SELECT c.*,u.full_name instructor FROM courses c JOIN users u ON c.instructor_id=u.id WHERE (? = \'admin\' OR c.instructor_id=?) ORDER BY c.id DESC',(u['role'],u['id']))
    teachers=m.query("SELECT id,full_name FROM users WHERE role='instructor' AND status='active'")
    return page(request,'courses.html',courses=rows,teachers=teachers)

@bp.post('/courses/new')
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

@bp.get('/courses/<int:course_id>')
def course_detail(course_id):
    c=course_rights(request,course_id)
    rosters=m.query('''SELECT e.*,u.full_name,u.email FROM enrollments e JOIN users u ON e.student_id=u.id
                       WHERE e.course_id=? ORDER BY u.full_name''',(course_id,))
    students=m.query("SELECT id,full_name,email FROM users WHERE role='student' AND status='active' ORDER BY full_name")
    return page(request,'course.html',course=c,rosters=rosters,students=students)

@bp.post('/courses/<int:course_id>/edit')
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

@bp.post('/courses/<int:course_id>/toggle')
def course_toggle(course_id):
    u=must(request,'admin','instructor');c=course_rights(request,course_id);form(request)
    new='archived' if c['status']=='active' else 'active'
    with m.conn() as db:
        db.execute('UPDATE courses SET status=? WHERE id=?',(new,course_id))
        m.audit(db,u['id'],'course.status',f'course:{course_id}',new)
    return go(f'/courses/{course_id}',request,'Course status updated.')

@bp.post('/courses/<int:course_id>/roster/add')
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

@bp.post('/courses/<int:course_id>/roster/<int:student_id>/remove')
def roster_remove(course_id,student_id):
    u=must(request,'admin','instructor');course_rights(request,course_id);form(request)
    with m.conn() as db:
        db.execute("UPDATE enrollments SET status='removed' WHERE course_id=? AND student_id=?",(course_id,student_id))
        m.audit(db,u['id'],'roster.remove',f'course:{course_id}',student_id)
    return go(f'/courses/{course_id}',request,'Enrollment removed; history preserved.')

@bp.get('/courses/<int:course_id>/questions')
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

@bp.get('/courses/<int:course_id>/questions/new')
def question_new_page(course_id):
    return page(request,'question_form.html',course=course_rights(request,course_id),question=None)

@bp.post('/courses/<int:course_id>/questions/new')
def question_new_post(course_id):
    u=must(request,'admin','instructor');course_rights(request,course_id);f=form(request);data=question_input(f)
    with m.conn() as db:
        cur=db.execute('''INSERT INTO questions(course_id,type,prompt,topic,points,rubric,options,answer_key)
                          VALUES(?,?,?,?,?,?,?,?)''',(course_id,*(data[k] for k in ('type','prompt','topic','points','rubric','options','answer_key'))))
        m.audit(db,u['id'],'question.create',f'question:{cur.lastrowid}')
    return go(f'/courses/{course_id}/questions',request,'Question created.')

@bp.get('/questions/<int:question_id>/edit')
def question_edit_page(question_id):
    q=m.query('SELECT * FROM questions WHERE id=?',(question_id,),one=True)
    if not q:error('Question not found',404)
    c=course_rights(request,q['course_id'])
    return page(request,'question_form.html',course=c,question=q)

@bp.post('/questions/<int:question_id>/edit')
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

@bp.post('/questions/<int:question_id>/archive')
def question_archive(question_id):
    q=m.query('SELECT * FROM questions WHERE id=?',(question_id,),one=True)
    if not q:error('Not found',404)
    u=must(request,'admin','instructor');course_rights(request,q['course_id']);form(request)
    with m.conn() as db:
        db.execute("UPDATE questions SET status='archived' WHERE id=?",(question_id,))
        m.audit(db,u['id'],'question.archive',f'question:{question_id}')
    return go(f'/courses/{q["course_id"]}/questions')

@bp.get('/courses/<int:course_id>/quizzes')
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

@bp.post('/courses/<int:course_id>/quizzes/new')
def quiz_new(course_id):
    u=must(request,'admin','instructor');course_rights(request,course_id);f=form(request)
    data=quiz_data(f)
    with m.conn() as db:
        cur=db.execute('''INSERT INTO quizzes(course_id,title,instructions,opens_at,closes_at,duration,attempt_limit,
                          release_policy,shuffle_questions,shuffle_choices) VALUES(?,?,?,?,?,?,?,?,?,?)''',(course_id,*data))
        m.audit(db,u['id'],'quiz.create',f'quiz:{cur.lastrowid}')
    return go(f'/quizzes/{cur.lastrowid}/edit',request,'Quiz draft created. Add questions and publish.')

@bp.get('/quizzes/<int:quiz_id>/edit')
def quiz_edit_page(quiz_id):
    q,c=quiz_rights(request,quiz_id)
    items=m.query('''SELECT qq.*,json_extract(qq.snapshot,'$.prompt') prompt,json_extract(qq.snapshot,'$.type') type FROM quiz_questions qq
                     WHERE qq.quiz_id=? ORDER BY qq.position,qq.id''',(quiz_id,))
    bank=m.query("SELECT id,prompt,points,type FROM questions WHERE course_id=? AND status='active' ORDER BY id DESC",(c['id'],))
    return page(request,'quiz_edit.html',quiz=q,course=c,items=items,bank=bank)

@bp.post('/quizzes/<int:quiz_id>/settings')
def quiz_settings(quiz_id):
    u=must(request,'admin','instructor');q,c=quiz_rights(request,quiz_id);f=form(request)
    if q['status']=='published':error('Published settings locked to preserve active attempts. Create a new quiz version.')
    data=quiz_data(f)
    with m.conn() as db:
        db.execute('''UPDATE quizzes SET title=?,instructions=?,opens_at=?,closes_at=?,duration=?,attempt_limit=?,
                      release_policy=?,shuffle_questions=?,shuffle_choices=? WHERE id=?''',(*data,quiz_id))
        m.audit(db,u['id'],'quiz.settings',f'quiz:{quiz_id}')
    return go(f'/quizzes/{quiz_id}/edit',request,'Settings saved.')

@bp.post('/quizzes/<int:quiz_id>/items/add')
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

@bp.post('/quizzes/<int:quiz_id>/items/<int:item_id>/update')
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

@bp.post('/quizzes/<int:quiz_id>/publish')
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
