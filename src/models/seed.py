"""Part 1 - create the tables and insert synthetic demo accounts and a sample quiz."""
import json
from datetime import datetime, timezone, timedelta
from database.connection import conn, now
from database.schema import SCHEMA
from models.user import password_hash
from models.audit import audit

def init_db(seed=True):
    with conn() as db:
        db.executescript(SCHEMA)
        n = db.execute('SELECT COUNT(*) FROM users').fetchone()[0]
        if n or not seed:
            return
        samples = [
            ('Demo Administrator','admin@demo.edu','Admin123!','admin'),
            ('Demo Instructor','instructor@demo.edu','Teacher123!','instructor'),
            ('Demo Student','student@demo.edu','Student123!','student'),
            ('Second Student','student2@demo.edu','Student123!','student'),
            ('Roster Demo Student','newstudent@demo.edu','Student123!','student'),
        ]
        for name,mail,pw,role in samples:
            db.execute('INSERT INTO users(full_name,email,password_hash,role,status) VALUES(?,?,?,?,?)',
                       (name,mail,password_hash(pw),role,'active'))
        db.execute("INSERT INTO courses(code,title,term,status,instructor_id) VALUES('CSAI203','Introduction to Software Engineering','Fall 2026','active',2)")
        db.execute("INSERT INTO enrollments(course_id,student_id,status,joined_at) VALUES(1,3,'active',?)",(now(),))
        db.execute("INSERT INTO enrollments(course_id,student_id,status,joined_at) VALUES(1,4,'active',?)",(now(),))
        questions = [
            (1,'Software Engineering','single','Which process organizes work into short iterations?', ['Waterfall','Scrum','Big Bang'],[1],2,''),
            (1,'Requirements','multi','Which are non-functional qualities?', ['Security','Login form','Performance','Quiz creation'],[0,2],3,''),
            (1,'Modeling','boolean','A UML use case diagram expresses user interactions.', ['True','False'],[0],1,''),
            (1,'Software Design','written','Explain in two sentences what MVC separates.', [],[],4,'Award up to 4 points for Model, View and Controller responsibilities.'),
        ]
        for c,topic,typ,prompt,opts,key,points,rubric in questions:
            db.execute('''INSERT INTO questions(course_id,topic,type,prompt,options,answer_key,points,rubric)
                          VALUES(?,?,?,?,?,?,?,?)''', (c,topic,typ,prompt,json.dumps(opts),json.dumps(key),points,rubric))
        t = datetime.now(timezone.utc)
        db.execute('''INSERT INTO quizzes(course_id,title,instructions,opens_at,closes_at,duration,attempt_limit,
                      release_policy,shuffle_questions,shuffle_choices,status,published_at)
                      VALUES(1,?,?,?,?,?,?,'manual',1,1,'published',?)''',
                   ('Sample Software Engineering Quiz','Answer the questions. Your responses autosave.',
                    (t-timedelta(days=1)).replace(microsecond=0).isoformat(),
                    (t+timedelta(days=7)).replace(microsecond=0).isoformat(),20,2,now()))
        for position,row in enumerate(db.execute('SELECT * FROM questions ORDER BY id').fetchall(),1):
            snap = {k:row[k] for k in ('type','prompt','options','answer_key','rubric','version')}
            db.execute('INSERT INTO quiz_questions(quiz_id,question_id,position,points,snapshot) VALUES(?,?,?,?,?)',
                       (1,row['id'],position,row['points'],json.dumps(snap)))
        audit(db,1,'seed.demo','system','Synthetic demo accounts and sample quiz')
