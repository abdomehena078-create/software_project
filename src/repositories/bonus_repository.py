"""SQLite persistence for Phase 5 data portability and audit workflows."""
from datetime import date

from database.connection import conn, now
from models.audit import audit


class BonusRepository:
    """Owns SQL and transaction details for the five added SRS requirements."""

    def __init__(self, connect=conn, clock=now, audit_writer=audit):
        self._connect = connect
        self._clock = clock
        self._audit = audit_writer

    def import_roster(self, course_id, headers, rows, actor_id):
        results = []
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for row_number, row in enumerate(rows, 2):
                email = (row.get(headers['email']) or '').strip().lower()
                student = db.execute(
                    "SELECT id FROM users WHERE lower(email)=? AND role='student' AND status='active'",
                    (email,),
                ).fetchone()
                if not email or not student:
                    state, message = 'error', 'No matching active student account.'
                else:
                    existing = db.execute(
                        'SELECT * FROM enrollments WHERE course_id=? AND student_id=?',
                        (course_id, student['id']),
                    ).fetchone()
                    if existing and existing['status'] == 'active':
                        state, message = 'skipped', 'Already enrolled.'
                    else:
                        if existing:
                            db.execute(
                                "UPDATE enrollments SET status='active',joined_at=? WHERE id=?",
                                (self._clock(), existing['id']),
                            )
                        else:
                            db.execute(
                                "INSERT INTO enrollments(course_id,student_id,status,joined_at) VALUES(?,?,'active',?)",
                                (course_id, student['id'], self._clock()),
                            )
                        state, message = 'imported', 'Enrollment added or restored.'
                        self._audit(db, actor_id, 'roster.bulk_enroll', f'course:{course_id}', student['id'])
                results.append(dict(row=row_number, email=email, status=state, message=message))
            summary = {key: sum(result['status'] == key for result in results)
                       for key in ('imported', 'skipped', 'error')}
            self._audit(db, actor_id, 'roster.bulk_import', f'course:{course_id}', str(summary))
        return summary, results

    def roster_rows(self, course_id):
        with self._connect() as db:
            return [dict(row) for row in db.execute(
                '''SELECT u.email,u.full_name,e.status,e.joined_at FROM enrollments e
                   JOIN users u ON u.id=e.student_id
                   WHERE e.course_id=? AND e.status='active' ORDER BY u.full_name,u.email''',
                (course_id,),
            ).fetchall()]

    def copy_question(self, question_id, target_course_id, actor_id):
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            question = db.execute('SELECT * FROM questions WHERE id=?', (question_id,)).fetchone()
            if not question or question['status'] != 'active':
                raise ValueError('Choose an active question.')
            if question['course_id'] == target_course_id:
                raise ValueError('Choose a different course.')
            cursor = db.execute(
                '''INSERT INTO questions(course_id,topic,type,prompt,options,answer_key,points,rubric,status,version,parent_id)
                   VALUES(?,?,?,?,?,?,?,?,'active',1,NULL)''',
                (target_course_id, *(question[key] for key in
                    ('topic', 'type', 'prompt', 'options', 'answer_key', 'points', 'rubric'))),
            )
            question_copy_id = cursor.lastrowid
            self._audit(db, actor_id, 'question.copy_out', f'course:{question["course_id"]}',
                        f'question:{question_id} copied to course:{target_course_id}')
            self._audit(db, actor_id, 'question.copy_in', f'question:{question_copy_id}',
                        f'Copied from question:{question_id}')
            return question_copy_id

    def clone_quiz(self, quiz_id, title, actor_id):
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            quiz = db.execute('SELECT * FROM quizzes WHERE id=?', (quiz_id,)).fetchone()
            if not quiz:
                raise ValueError('Quiz not found.')
            title = title.strip() or quiz['title'] + ' (copy)'
            if len(title) > 200:
                raise ValueError('Title must be at most 200 characters.')
            cursor = db.execute(
                '''INSERT INTO quizzes(course_id,title,instructions,opens_at,closes_at,duration,attempt_limit,
                   release_policy,shuffle_questions,shuffle_choices,status,published_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,'draft',NULL)''',
                (quiz['course_id'], title, *(quiz[key] for key in (
                    'instructions', 'opens_at', 'closes_at', 'duration', 'attempt_limit',
                    'release_policy', 'shuffle_questions', 'shuffle_choices'))),
            )
            clone_id = cursor.lastrowid
            db.execute(
                '''INSERT INTO quiz_questions(quiz_id,question_id,position,points,snapshot)
                   SELECT ?,question_id,position,points,snapshot FROM quiz_questions
                   WHERE quiz_id=? ORDER BY position,id''',
                (clone_id, quiz_id),
            )
            self._audit(db, actor_id, 'quiz.clone', f'quiz:{clone_id}', f'Source quiz:{quiz_id}')
            return clone_id

    def audit_rows(self, course_id, filters):
        sql = '''SELECT a.*,COALESCE(u.full_name,'System') actor_name FROM audit_events a
                 LEFT JOIN users u ON u.id=a.actor_id WHERE 1=1'''
        args = []
        if course_id is not None:
            sql += ''' AND (a.target=? OR a.target LIKE ?
              OR a.target IN (SELECT 'question:'||id FROM questions WHERE course_id=?)
              OR a.target IN (SELECT 'quiz:'||id FROM quizzes WHERE course_id=?)
              OR a.target IN (SELECT 'attempt:'||a2.id FROM attempts a2 JOIN quizzes q ON q.id=a2.quiz_id WHERE q.course_id=?)
              OR a.target IN (SELECT 'response:'||r.id FROM responses r JOIN attempts a2 ON a2.id=r.attempt_id JOIN quizzes q ON q.id=a2.quiz_id WHERE q.course_id=?))'''
            args.extend([f'course:{course_id}', f'course:{course_id}/%', course_id, course_id, course_id, course_id])
        for field, operator in [('start', '>='), ('end', '<=')]:
            if filters.get(field):
                sql += f' AND date(a.created_at){operator}?'
                args.append(filters[field])
        if filters.get('actor_id'):
            sql += ' AND a.actor_id=?'
            args.append(filters['actor_id'])
        for field, column in [('action', 'a.action'), ('entity', 'a.target')]:
            if filters.get(field):
                sql += f' AND instr(lower({column}),lower(?))>0'
                args.append(filters[field])
        if filters.get('search'):
            sql += " AND instr(lower(a.action||' '||a.target||' '||a.detail||' '||COALESCE(u.full_name,'')),lower(?))>0"
            args.append(filters['search'])
        with self._connect() as db:
            return [dict(row) for row in db.execute(sql + ' ORDER BY a.id DESC LIMIT 500', args).fetchall()]


bonus_repository = BonusRepository()
