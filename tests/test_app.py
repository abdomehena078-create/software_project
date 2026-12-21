"""Integration-style tests against disposable SQLite. Run python -m unittest discover -s tests -v."""
import json, re, tempfile, unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
import models as m
from database import connection as dbc
from app import app
from controllers.auth_controller import LOGIN_FAILURES

class QuizFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=dbc.DB_PATH
        dbc.DB_PATH=Path(self.tmp.name)/'test.sqlite3'
        LOGIN_FAILURES.clear()
        m.init_db()
        app.config.update(TESTING=True)
        self.client=app.test_client()

    def tearDown(self):
        dbc.DB_PATH=self.old
        self.tmp.cleanup()

    def token(self):
        r=self.client.get('/login')
        return re.search(r'name="_csrf" value="([^"]+)',r.get_data(as_text=True)).group(1)

    def login(self,mail='student@demo.edu',pw='Student123!'):
        t=self.token()
        r=self.client.post('/login',data={'_csrf':t,'email':mail,'password':pw},follow_redirects=True)
        self.assertEqual(r.status_code,200)
        return re.search(r'name="_csrf" value="([^"]+)',r.get_data(as_text=True)).group(1)

    def logout(self,token):
        r=self.client.post('/logout',data={'_csrf':token},follow_redirects=False)
        self.assertEqual(r.status_code,303)

    def test_login_permissions_csrf_and_no_plaintext_passwords(self):
        self.assertTrue(all('password_hash' not in x for x in m.query('SELECT id,email FROM users')))
        hashed=m.query("SELECT password_hash FROM users WHERE email='student@demo.edu'",one=True)['password_hash']
        self.assertTrue(hashed.startswith('pbkdf2_sha256$'))
        self.assertNotIn('Student123!',hashed)
        token=self.login()
        self.assertIn('My assessments',self.client.get('/my/quizzes').get_data(as_text=True))
        self.assertEqual(self.client.get('/courses').status_code,403)
        self.assertEqual(self.client.post('/quizzes/1/start',data={'_csrf':'bad'}).status_code,403)
        self.assertEqual(self.client.get('/admin').status_code,403)
        self.logout(token)
        self.assertEqual(self.client.get('/my/quizzes',follow_redirects=False).status_code,303)

    def test_attempt_autosave_conflict_grading_release_csv(self):
        token=self.login()
        start=self.client.post('/quizzes/1/start',data={'_csrf':token},follow_redirects=True)
        self.assertEqual(start.status_code,200)
        attempt_id=int(start.request.path.split('/')[-1]);self.assertIn('ACTIVE ATTEMPT',start.get_data(as_text=True))
        items=m.query('''SELECT ai.quiz_question_id,qq.snapshot FROM attempt_items ai
                         JOIN quiz_questions qq ON qq.id=ai.quiz_question_id WHERE ai.attempt_id=?''',(attempt_id,))
        written_id=None
        for x in items:
            snap=json.loads(x['snapshot'])
            if snap['type']=='written':
                written_id=x['quiz_question_id']; answer={'text':'Model, View, Controller separation.'}
            else:answer={'selected':json.loads(snap['answer_key'])}
            r=self.client.post(f'/attempt/{attempt_id}/save',json={'quiz_question_id':x['quiz_question_id'],
                     'revision':0,'answer':answer},headers={'X-CSRF-Token':token})
            self.assertEqual(r.status_code,200, r.get_data(as_text=True))
            self.assertEqual(r.get_json()['revision'],1)
        r=self.client.post(f'/attempt/{attempt_id}/save',json={'quiz_question_id':written_id,
                 'revision':0,'answer':{'text':'stale update'}},headers={'X-CSRF-Token':token})
        self.assertEqual(r.status_code,409)
        self.assertIn('conflict',r.get_data(as_text=True).lower())
        r=self.client.post(f'/attempt/{attempt_id}/submit',data={'_csrf':token},follow_redirects=True)
        self.assertIn('Submitted successfully',r.get_data(as_text=True))
        self.assertEqual(m.query('SELECT score FROM attempts WHERE id=?',(attempt_id,),one=True)['score'],6)
        self.assertEqual(self.client.post(f'/attempt/{attempt_id}/submit',data={'_csrf':token},follow_redirects=False).status_code,303)
        self.assertEqual(m.query('SELECT COUNT(*) count FROM attempts WHERE id=?',(attempt_id,),one=True)['count'],1)
        self.assertIn('not released yet',self.client.get(f'/results/{attempt_id}').get_data(as_text=True))
        self.logout(token)

        token=self.login('instructor@demo.edu','Teacher123!')
        row=m.query('SELECT r.id FROM responses r WHERE r.attempt_id=? AND r.quiz_question_id=?',(attempt_id,written_id),one=True)
        r=self.client.post(f'/grading/responses/{row["id"]}',data={'_csrf':token,'points':4,'feedback':'Excellent'},follow_redirects=True)
        self.assertEqual(r.status_code,200,r.get_data(as_text=True))
        self.assertEqual(m.query('SELECT score FROM attempts WHERE id=?',(attempt_id,),one=True)['score'],10)
        r=self.client.post('/quizzes/1/release',data={'_csrf':token,'attempt_id':attempt_id},follow_redirects=True)
        self.assertIn('Results released',r.get_data(as_text=True))
        csv=self.client.get('/reports/1/export?status=submitted')
        self.assertEqual(csv.status_code,200)
        self.assertIn('Demo Student',csv.get_data(as_text=True))
        self.assertNotIn('answer_key',csv.get_data(as_text=True))
        self.logout(token)
        token=self.login()
        result=self.client.get(f'/results/{attempt_id}')
        self.assertIn('RELEASED RESULT',result.get_data(as_text=True))
        self.assertIn('Excellent',result.get_data(as_text=True))
        self.assertNotIn('answer_key',result.get_data(as_text=True)) # no server-side key data in the result HTML
        self.assertIn('My attempt history',self.client.get('/my/results').get_data(as_text=True))

    def test_unanswered_written_can_be_graded_zero_then_released(self):
        token=self.login('student2@demo.edu')
        attempt=self.client.post('/quizzes/1/start',data={'_csrf':token},follow_redirects=True)
        aid=int(attempt.request.path.split('/')[-1])
        self.client.post(f'/attempt/{aid}/submit',data={'_csrf':token})
        self.logout(token)
        token=self.login('instructor@demo.edu','Teacher123!')
        response=m.query('''SELECT r.id FROM responses r JOIN quiz_questions qq ON qq.id=r.quiz_question_id
                            WHERE r.attempt_id=? AND json_extract(qq.snapshot,'$.type')='written' ''',(aid,),one=True)
        self.assertIsNotNone(response)
        self.assertIn('No saved response',self.client.get('/grading/1').get_data(as_text=True))
        self.assertEqual(self.client.post('/quizzes/1/release',data={'_csrf':token,'attempt_id':aid}).status_code,400)
        self.client.post(f'/grading/responses/{response["id"]}',data={'_csrf':token,'points':0,'feedback':'Unanswered'})
        self.assertEqual(self.client.post('/quizzes/1/release',data={'_csrf':token,'attempt_id':aid},follow_redirects=False).status_code,303)

    def test_instructor_create_question_and_restrict_foreign_course(self):
        token=self.login('instructor@demo.edu','Teacher123!')
        r=self.client.post('/courses/1/questions/new',data={'_csrf':token,'type':'single','prompt':'New prompt',
         'topic':'Basics','points':'2','options':'A\nB','answer_key':'2'},follow_redirects=True)
        self.assertEqual(r.status_code,200,r.get_data(as_text=True))
        self.assertIn('New prompt',r.get_data(as_text=True))
        now=datetime.now(timezone.utc)
        r=self.client.post('/courses/1/quizzes/new',data={'_csrf':token,'title':'Extra quiz','instructions':'Try',
            'opens_at':now.strftime('%Y-%m-%dT%H:%M'), 'closes_at':(now+timedelta(days=1)).strftime('%Y-%m-%dT%H:%M'),
            'duration':15,'attempt_limit':1,'release_policy':'manual'},follow_redirects=True)
        self.assertEqual(r.status_code,200,r.get_data(as_text=True))
        self.assertIn('Quiz draft created',r.get_data(as_text=True))
        self.logout(token)
        token=self.login('admin@demo.edu','Admin123!')
        self.client.post('/courses/new',data={'_csrf':token,'code':'NEW','title':'Private','term':'Fall',
                                                'instructor_id':'2'})
        # Admin can see all and student cannot see another course's quiz.
        self.assertIn('Private',self.client.get('/courses').get_data(as_text=True))
        self.logout(token)
        token=self.login()
        self.assertEqual(self.client.get('/courses/2').status_code,403)
        self.assertEqual(self.client.get('/quizzes/2/edit').status_code,403)

    def test_admin_user_workflow_and_audit(self):
        token=self.login('admin@demo.edu','Admin123!')
        r=self.client.post('/admin/users/create',data={'_csrf':token,'full_name':'New Student','email':'new@demo.edu',
            'password':'Moresecure123','role':'student'},follow_redirects=True)
        self.assertIn('New Student',r.get_data(as_text=True))
        uid=m.query("SELECT id FROM users WHERE email='new@demo.edu'",one=True)['id']
        self.client.post(f'/admin/users/{uid}/toggle',data={'_csrf':token})
        self.assertEqual(m.query('SELECT status FROM users WHERE id=?',(uid,),one=True)['status'],'inactive')
        events = m.query(
            'SELECT action, detail FROM audit_events WHERE target=? ORDER BY id',
            (f'user:{uid}',),
        )
        self.assertEqual(
            [(event['action'], event['detail']) for event in events],
            [('user.create', 'student'), ('user.status', 'inactive')],
        )

if __name__=='__main__': unittest.main()
