"""Model layer: SQLite persistence, migrations, and demo fixtures.

Teaching example. Does not integrate with a university identity system.
"""
import os, json, sqlite3, hashlib, hmac, secrets
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get('QUIZ_DB', str(ROOT / 'instance' / 'quiz.sqlite3')))

def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

class ManagedConnection(sqlite3.Connection):
    """Commit/rollback and close on exiting 'with' (sqlite default does not close)."""
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()

def conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=15, factory=ManagedConnection)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    db.execute('PRAGMA busy_timeout = 15000')
    return db

def query(sql, args=(), one=False):
    with conn() as db:
        rows = db.execute(sql, args).fetchall()
        return (dict(rows[0]) if rows else None) if one else [dict(r) for r in rows]

def execute(sql, args=()):
    with conn() as db:
        cur = db.execute(sql, args)
        return cur.lastrowid

def password_hash(password):
    salt = secrets.token_bytes(16)
    rounds = 260000
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, rounds)
    return f'pbkdf2_sha256${rounds}${salt.hex()}${digest.hex()}'

def verify_password(password, encoded):
    try:
        _, rounds, salt, digest = encoded.split('$')
        test = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(test, bytes.fromhex(digest))
    except Exception:
        return False

def audit(db, user_id, action, target, data=''):
    db.execute('INSERT INTO audit_events(actor_id,action,target,detail,created_at) VALUES(?,?,?,?,?)',
               (user_id, action, target, str(data)[:500], now()))

SCHEMA = '''
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
 password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('student','instructor','admin')),
 status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','inactive')));
CREATE TABLE IF NOT EXISTS courses (
 id INTEGER PRIMARY KEY, code TEXT NOT NULL, title TEXT NOT NULL, term TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','archived')),
 instructor_id INTEGER NOT NULL REFERENCES users(id), UNIQUE(code, term));
CREATE TABLE IF NOT EXISTS enrollments (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id),
 student_id INTEGER NOT NULL REFERENCES users(id), status TEXT NOT NULL DEFAULT 'active',
 joined_at TEXT NOT NULL, UNIQUE(course_id, student_id));
CREATE TABLE IF NOT EXISTS questions (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id),
 topic TEXT NOT NULL DEFAULT '', type TEXT NOT NULL CHECK(type IN ('single','multi','boolean','written')),
 prompt TEXT NOT NULL, options TEXT NOT NULL DEFAULT '[]', answer_key TEXT NOT NULL DEFAULT '[]',
 points REAL NOT NULL CHECK(points>0), rubric TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL DEFAULT 'active', version INTEGER NOT NULL DEFAULT 1,
 parent_id INTEGER REFERENCES questions(id));
CREATE TABLE IF NOT EXISTS quizzes (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id),
 title TEXT NOT NULL, instructions TEXT NOT NULL DEFAULT '',
 opens_at TEXT NOT NULL, closes_at TEXT NOT NULL, duration INTEGER NOT NULL CHECK(duration>0),
 attempt_limit INTEGER NOT NULL CHECK(attempt_limit>0),
 release_policy TEXT NOT NULL DEFAULT 'manual' CHECK(release_policy IN ('manual','immediate')),
 shuffle_questions INTEGER NOT NULL DEFAULT 0, shuffle_choices INTEGER NOT NULL DEFAULT 0,
 status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','published')),
 published_at TEXT);
CREATE TABLE IF NOT EXISTS quiz_questions (
 id INTEGER PRIMARY KEY, quiz_id INTEGER NOT NULL REFERENCES quizzes(id),
 question_id INTEGER NOT NULL REFERENCES questions(id), position INTEGER NOT NULL,
 points REAL NOT NULL CHECK(points>0), snapshot TEXT NOT NULL,
 UNIQUE(quiz_id,question_id));
CREATE TABLE IF NOT EXISTS attempts (
 id INTEGER PRIMARY KEY, quiz_id INTEGER NOT NULL REFERENCES quizzes(id),
 enrollment_id INTEGER NOT NULL REFERENCES enrollments(id),
 started_at TEXT NOT NULL, deadline TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'active',
 submitted_at TEXT, score REAL NOT NULL DEFAULT 0, released_at TEXT,
 UNIQUE(quiz_id,enrollment_id,started_at));
CREATE TABLE IF NOT EXISTS attempt_items (
 id INTEGER PRIMARY KEY, attempt_id INTEGER NOT NULL REFERENCES attempts(id),
 quiz_question_id INTEGER NOT NULL REFERENCES quiz_questions(id), position INTEGER NOT NULL,
 choice_order TEXT NOT NULL, UNIQUE(attempt_id,quiz_question_id));
CREATE TABLE IF NOT EXISTS responses (
 id INTEGER PRIMARY KEY, attempt_id INTEGER NOT NULL REFERENCES attempts(id),
 quiz_question_id INTEGER NOT NULL REFERENCES quiz_questions(id),
 answer TEXT NOT NULL DEFAULT '{}', saved_at TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
 awarded_points REAL, graded_by INTEGER REFERENCES users(id), graded_at TEXT,
 feedback TEXT NOT NULL DEFAULT '', UNIQUE(attempt_id,quiz_question_id));
CREATE TABLE IF NOT EXISTS audit_events (
 id INTEGER PRIMARY KEY, actor_id INTEGER REFERENCES users(id), action TEXT NOT NULL,
 target TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_attempts_quiz ON attempts(quiz_id,state);
CREATE INDEX IF NOT EXISTS idx_enroll_student ON enrollments(student_id,status);
CREATE INDEX IF NOT EXISTS idx_quiz_course ON quizzes(course_id,status);
CREATE INDEX IF NOT EXISTS idx_response_attempt ON responses(attempt_id);
'''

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
