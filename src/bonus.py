"""Bonus application services; share the existing SQLite schema and transactions."""
import csv, io
from datetime import date
from .models import database as m

class BonusError(ValueError):
    pass

def csv_cell(value):
    """Keep text cells from being interpreted as spreadsheet formulas."""
    if value is None: return ''
    if isinstance(value,str) and (value.lstrip().startswith(('=','+','-','@')) or value.startswith(('\t','\r','\n'))):
        return "'"+value
    return value

def csv_text(headers, rows):
    out=io.StringIO(newline='')
    writer=csv.writer(out); writer.writerow(headers)
    writer.writerows([csv_cell(v) for v in row] for row in rows)
    return out.getvalue()

def import_roster(course_id, raw, actor_id):
    if len(raw)>1_000_000: raise BonusError('CSV must be at most 1 MB.')
    try:
        reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')),strict=True)
        headers={str(h or '').strip().lower():h for h in (reader.fieldnames or [])}
        if 'email' not in headers: raise BonusError('CSV requires an email column.')
        if len(headers)!=len(reader.fieldnames): raise BonusError('CSV contains duplicate headers.')
        rows=list(reader)
    except (UnicodeError,csv.Error) as ex: raise BonusError('Invalid UTF-8 CSV.') from ex
    if len(rows)>500: raise BonusError('At most 500 rows per import.')
    if not rows: raise BonusError('CSV contains no students.')
    results=[]
    with m.conn() as db:
        db.execute('BEGIN IMMEDIATE')
        for n,row in enumerate(rows,2):
            email=(row.get(headers['email']) or '').strip().lower()
            student=db.execute("SELECT id FROM users WHERE lower(email)=? AND role='student' AND status='active'",(email,)).fetchone()
            if not email or not student:
                state,msg='error','No matching active student account.'
            else:
                existing=db.execute('SELECT * FROM enrollments WHERE course_id=? AND student_id=?',(course_id,student['id'])).fetchone()
                if existing and existing['status']=='active': state,msg='skipped','Already enrolled.'
                else:
                    if existing: db.execute("UPDATE enrollments SET status='active',joined_at=? WHERE id=?",(m.now(),existing['id']))
                    else: db.execute("INSERT INTO enrollments(course_id,student_id,status,joined_at) VALUES(?,?,'active',?)",(course_id,student['id'],m.now()))
                    state,msg='imported','Enrollment added or restored.'
                    m.audit(db,actor_id,'roster.bulk_enroll',f'course:{course_id}',student['id'])
            results.append(dict(row=n,email=email,status=state,message=msg))
        summary={k:sum(r['status']==k for r in results) for k in ('imported','skipped','error')}
        m.audit(db,actor_id,'roster.bulk_import',f'course:{course_id}',str(summary))
    return summary,results

def roster_csv(course_id):
    rows=m.query('''SELECT u.email,u.full_name,e.status,e.joined_at FROM enrollments e JOIN users u ON u.id=e.student_id WHERE e.course_id=? AND e.status='active' ORDER BY u.full_name,u.email''',(course_id,))
    return csv_text(['email','full_name','status','joined_at'],([r[k] for k in ('email','full_name','status','joined_at')] for r in rows))

def copy_question(question_id,target_course_id,actor_id):
    with m.conn() as db:
        db.execute('BEGIN IMMEDIATE')
        q=db.execute('SELECT * FROM questions WHERE id=?',(question_id,)).fetchone()
        if not q or q['status']!='active': raise BonusError('Choose an active question.')
        if q['course_id']==target_course_id: raise BonusError('Choose a different course.')
        cur=db.execute('''INSERT INTO questions(course_id,topic,type,prompt,options,answer_key,points,rubric,status,version,parent_id)
            VALUES(?,?,?,?,?,?,?,?,'active',1,NULL)''',(target_course_id,*(q[k] for k in ('topic','type','prompt','options','answer_key','points','rubric'))))
        new_id=cur.lastrowid
        m.audit(db,actor_id,'question.copy_out',f'course:{q["course_id"]}',f'question:{question_id} copied to course:{target_course_id}')
        m.audit(db,actor_id,'question.copy_in',f'question:{new_id}',f'Copied from question:{question_id}')
    return new_id

def clone_quiz(quiz_id,title,actor_id):
    with m.conn() as db:
        db.execute('BEGIN IMMEDIATE')
        q=db.execute('SELECT * FROM quizzes WHERE id=?',(quiz_id,)).fetchone()
        if not q: raise BonusError('Quiz not found.')
        title=title.strip() or q['title']+' (copy)'
        if len(title)>200: raise BonusError('Title must be at most 200 characters.')
        cur=db.execute('''INSERT INTO quizzes(course_id,title,instructions,opens_at,closes_at,duration,attempt_limit,release_policy,shuffle_questions,shuffle_choices,status,published_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,'draft',NULL)''',(q['course_id'],title,*(q[k] for k in ('instructions','opens_at','closes_at','duration','attempt_limit','release_policy','shuffle_questions','shuffle_choices'))))
        new_id=cur.lastrowid
        db.execute('''INSERT INTO quiz_questions(quiz_id,question_id,position,points,snapshot)
            SELECT ?,question_id,position,points,snapshot FROM quiz_questions WHERE quiz_id=? ORDER BY position,id''',(new_id,quiz_id))
        m.audit(db,actor_id,'quiz.clone',f'quiz:{new_id}',f'Source quiz:{quiz_id}')
    return new_id

def audit_rows(course_id, filters):
    sql='''SELECT a.*,COALESCE(u.full_name,'System') actor_name FROM audit_events a LEFT JOIN users u ON u.id=a.actor_id WHERE 1=1'''
    args=[]
    if course_id is not None:
        sql+=''' AND (a.target=? OR a.target LIKE ?
          OR a.target IN (SELECT 'question:'||id FROM questions WHERE course_id=?)
          OR a.target IN (SELECT 'quiz:'||id FROM quizzes WHERE course_id=?)
          OR a.target IN (SELECT 'attempt:'||a2.id FROM attempts a2 JOIN quizzes q ON q.id=a2.quiz_id WHERE q.course_id=?)
          OR a.target IN (SELECT 'response:'||r.id FROM responses r JOIN attempts a2 ON a2.id=r.attempt_id JOIN quizzes q ON q.id=a2.quiz_id WHERE q.course_id=?))'''
        args.extend([f'course:{course_id}',f'course:{course_id}/%',course_id,course_id,course_id,course_id])
    for field,op in [('start','>='),('end','<=')]:
        val=filters.get(field,'')
        if val:
            try: val=date.fromisoformat(val).isoformat()
            except ValueError: raise BonusError('Use valid dates (YYYY-MM-DD).')
            sql+=f' AND date(a.created_at){op}?';args.append(val)
    if filters.get('start') and filters.get('end') and filters['start']>filters['end']: raise BonusError('Start date must precede end date.')
    if filters.get('actor_id'):
        try: actor=int(filters['actor_id'])
        except ValueError: raise BonusError('Invalid actor ID.')
        if actor<1: raise BonusError('Invalid actor ID.')
        sql+=' AND a.actor_id=?';args.append(actor)
    for field,col in [('action','a.action'),('entity','a.target')]:
        if filters.get(field): sql+=f' AND instr(lower({col}),lower(?))>0';args.append(filters[field])
    if filters.get('search'):
        sql+=" AND instr(lower(a.action||' '||a.target||' '||a.detail||' '||COALESCE(u.full_name,'')),lower(?))>0";args.append(filters['search'])
    return m.query(sql+' ORDER BY a.id DESC LIMIT 500',args)

def audit_csv(rows):
    keys=('id','actor_id','actor_name','action','target','detail','created_at')
    return csv_text(keys,([r[k] for k in keys] for r in rows))
