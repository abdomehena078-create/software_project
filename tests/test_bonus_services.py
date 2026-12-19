"""Framework-independent tests for new bonus services on temporary SQLite."""
import csv, io, tempfile, unittest
from pathlib import Path
from models import bonus
import models as m
from database import connection as dbc

class BonusServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=dbc.DB_PATH
        dbc.DB_PATH=Path(self.tmp.name)/'test.sqlite3';m.init_db()
        self.course=m.execute("INSERT INTO courses(code,title,term,instructor_id) VALUES('CS102','Other','Fall',2)")
    def tearDown(self):
        dbc.DB_PATH=self.old; self.tmp.cleanup()
    def test_import_repeat_restore_and_export(self):
        raw=b'email,full_name\nstudent@demo.edu,ignored\nSTUDENT@demo.edu,duplicate\nunknown@demo.edu,missing\nadmin@demo.edu,wrong role\n'
        summary,rows=bonus.import_roster(self.course,raw,2)
        self.assertEqual(summary,{'imported':1,'skipped':1,'error':2})
        self.assertEqual(len(rows),4)
        self.assertEqual(bonus.import_roster(self.course,raw,2)[0]['imported'],0)
        m.execute("UPDATE enrollments SET status='removed' WHERE course_id=?",(self.course,))
        self.assertEqual(bonus.import_roster(self.course,raw,2)[0]['imported'],1)
        data=list(csv.DictReader(io.StringIO(bonus.roster_csv(self.course))))
        self.assertEqual(len(data),1);self.assertEqual(data[0]['full_name'],'Demo Student')
        self.assertEqual(data[0]['status'],'active')
        m.execute("UPDATE enrollments SET status='removed' WHERE course_id=?",(self.course,))
        self.assertEqual(list(csv.DictReader(io.StringIO(bonus.roster_csv(self.course)))),[])
    def test_invalid_roster(self):
        for raw in [b'name\nAlice',b'email\n',b'email\n\xff',b'email,email\na,b',b'email\n'+b'a\n'*501,b'x'*1_000_001]:
            with self.subTest(raw=raw[:20]):
                with self.assertRaises(bonus.BonusError):bonus.import_roster(self.course,raw,2)
        self.assertEqual(m.query('SELECT * FROM enrollments WHERE course_id=?',(self.course,)),[])
    def test_copy_independent_question(self):
        q=bonus.copy_question(1,self.course,2)
        original=m.query('SELECT * FROM questions WHERE id=1',one=True)
        copied=m.query('SELECT * FROM questions WHERE id=?',(q,),one=True)
        for key in ('type','prompt','options','answer_key','points','rubric','topic'):self.assertEqual(copied[key],original[key])
        self.assertEqual(copied['course_id'],self.course);self.assertIsNone(copied['parent_id']);self.assertEqual(copied['version'],1)
        m.execute("UPDATE questions SET prompt='Changed' WHERE id=?",(q,))
        self.assertEqual(m.query('SELECT prompt FROM questions WHERE id=1',one=True)['prompt'],original['prompt'])
        with self.assertRaises(bonus.BonusError):bonus.copy_question(1,1,2)
    def test_clone_preserves_snapshots_not_attempts(self):
        eid=m.query('SELECT id FROM enrollments WHERE course_id=1',one=True)['id']
        m.execute("INSERT INTO attempts(quiz_id,enrollment_id,started_at,deadline,state) VALUES(1,?,?,?,'submitted')",(eid,m.now(),m.now()))
        q=bonus.clone_quiz(1,'New quiz',2)
        clone=m.query('SELECT * FROM quizzes WHERE id=?',(q,),one=True)
        self.assertEqual(clone['status'],'draft');self.assertIsNone(clone['published_at']);self.assertEqual(clone['title'],'New quiz')
        sql='SELECT question_id,position,points,snapshot FROM quiz_questions WHERE quiz_id=? ORDER BY position'
        self.assertEqual(m.query(sql,(1,)),m.query(sql,(q,)))
        self.assertEqual(m.query('SELECT * FROM attempts WHERE quiz_id=?',(q,)),[])
        m.execute('UPDATE quiz_questions SET points=99 WHERE quiz_id=?',(q,))
        self.assertNotEqual(m.query(sql,(1,)),m.query(sql,(q,)))
    def test_audit_scopes_filters_and_export(self):
        q=bonus.copy_question(1,self.course,2)
        bonus.clone_quiz(1,'Copy',2)
        bonus.import_roster(self.course,b'email\nstudent@demo.edu\n',2)
        scoped=bonus.audit_rows(self.course,{})
        self.assertEqual({r['action'] for r in scoped},{'question.copy_in','roster.bulk_enroll','roster.bulk_import'})
        self.assertEqual(len(bonus.audit_rows(self.course,{'actor_id':'2','action':'copy','entity':'question:','search':'Copied'})),1)
        self.assertFalse(bonus.audit_rows(self.course,{'start':'2999-01-01'}))
        self.assertGreater(len(bonus.audit_rows(None,{})),len(scoped))
        self.assertEqual(len(list(csv.DictReader(io.StringIO(bonus.audit_csv(scoped))))),len(scoped))
        with self.assertRaises(bonus.BonusError):bonus.audit_rows(1,{'start':'bad'})
        with self.assertRaises(bonus.BonusError):bonus.audit_rows(1,{'start':'2026-12-05','end':'2026-12-01'})
    def test_formula_escaping(self):
        self.assertEqual(bonus.csv_cell('=1+2'),"'=1+2")
        self.assertEqual(bonus.csv_cell('  @foo'),"'  @foo")
        self.assertEqual(bonus.csv_cell('student@demo.edu'),'student@demo.edu')

if __name__=='__main__':unittest.main()
