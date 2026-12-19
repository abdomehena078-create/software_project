"""Table definitions (SQLite)."""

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
