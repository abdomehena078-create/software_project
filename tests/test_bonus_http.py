"""End-to-end Flask bonus route and access tests (requires Flask)."""
import io, re, csv, tempfile, unittest
from pathlib import Path
from app import app
from controllers.auth_controller import LOGIN_FAILURES
from controllers.exam_controller import expire_overdue
import models as m
from database import connection as dbc

class BonusHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.old=dbc.DB_PATH
        dbc.DB_PATH=Path(self.tmp.name)/'test.sqlite3';m.init_db()
        LOGIN_FAILURES.clear();app.config.update(TESTING=True);self.c=app.test_client()
        self.target=m.execute("INSERT INTO courses(code,title,term,instructor_id) VALUES('TARGET','Target','Fall',2)")
        teacher=m.execute("INSERT INTO users(full_name,email,password_hash,role) VALUES('Other Teacher','other@demo.edu',?,'instructor')",(m.password_hash('Other123!'),))
        self.foreign=m.execute("INSERT INTO courses(code,title,term,instructor_id) VALUES('PRIVATE','Private','Fall',?)",(teacher,))
    def tearDown(self):
        dbc.DB_PATH=self.old;self.tmp.cleanup()
    def login(self,mail='instructor@demo.edu',pw='Teacher123!'):
        with self.c.session_transaction() as s:s.clear()
        html=self.c.get('/login').get_data(as_text=True)
        token=re.search(r'name="_csrf" value="([^"]+)',html).group(1)
        response=self.c.post('/login',data={'_csrf':token,'email':mail,'password':pw},follow_redirects=True)
        self.assertEqual(response.status_code,200)
        with self.c.session_transaction() as s:self.assertIn('uid',s);return s['csrf']
    def test_roster_upload_download_csrf(self):
        t=self.login();page=self.c.get('/courses/1').get_data(as_text=True)
        self.assertIn('Import student roster CSV',page)
        raw=b'email\nstudent@demo.edu\nnewstudent@demo.edu\nunknown@demo.edu\n'
        r=self.c.post('/courses/1/roster/import',data={'_csrf':t,'file':(io.BytesIO(raw),'roster.csv')})
        self.assertEqual(r.status_code,200);self.assertIn('1 imported',r.get_data(as_text=True))
        r=self.c.get('/courses/1/roster/export');self.assertEqual(r.status_code,200)
        self.assertIn('newstudent@demo.edu',r.get_data(as_text=True));self.assertIn('attachment',r.headers['Content-Disposition'])
        self.assertEqual(self.c.post('/courses/1/roster/import',data={'_csrf':'bad','file':(io.BytesIO(raw),'roster.csv')}).status_code,403)
        self.assertEqual(self.c.get(f'/courses/{self.foreign}/roster/export').status_code,403)
    def test_copy_clone_publish_and_student_attempt(self):
        t=self.login();self.assertIn('Copy question',self.c.get('/courses/1/questions').get_data(as_text=True))
        self.assertEqual(self.c.post('/questions/1/copy',data={'_csrf':t,'target_course_id':self.foreign}).status_code,403)
        r=self.c.post('/questions/1/copy',data={'_csrf':t,'target_course_id':self.target},follow_redirects=True)
        self.assertEqual(r.status_code,200);self.assertIn('Question copied successfully',r.get_data(as_text=True))
        self.assertIn('Clone quiz',self.c.get('/courses/1/quizzes').get_data(as_text=True))
        r=self.c.post('/quizzes/1/clone',data={'_csrf':t,'title':'Clone test'},follow_redirects=True)
        self.assertEqual(r.status_code,200);self.assertIn('Clone test',r.get_data(as_text=True))
        q=m.query("SELECT * FROM quizzes WHERE title='Clone test'",one=True);qid=q['id'];self.assertEqual(q['status'],'draft')
        self.assertEqual(self.c.post(f'/quizzes/{qid}/publish',data={'_csrf':t}).status_code,303)
        t=self.login('student@demo.edu','Student123!')
        r=self.c.post(f'/quizzes/{qid}/start',data={'_csrf':t},follow_redirects=True);self.assertEqual(r.status_code,200)
        aid=int(r.request.path.split('/')[-1]);self.assertIn('ACTIVE ATTEMPT',r.get_data(as_text=True))
        m.execute("UPDATE attempts SET deadline='2000-01-01T00:00:00+00:00' WHERE id=?",(aid,));expire_overdue()
        self.assertEqual(m.query('SELECT state FROM attempts WHERE id=?',(aid,),one=True)['state'],'submitted')
        self.assertEqual(self.c.get('/courses/1/audit').status_code,403)
    def test_audit_scoping_and_admin_export(self):
        t=self.login();self.c.post('/quizzes/1/clone',data={'_csrf':t,'title':'Audit clone'})
        url='/courses/1/audit?action=clone&actor_id=2'
        r=self.c.get(url);self.assertEqual(r.status_code,200);self.assertIn('quiz.clone',r.get_data(as_text=True))
        r=self.c.get('/courses/1/audit/export?action=clone&actor_id=2');self.assertEqual(r.status_code,200)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(r.get_data(as_text=True))))),1)
        self.assertEqual(self.c.get('/admin/audit').status_code,403)
        self.assertEqual(self.c.get(f'/courses/{self.foreign}/audit').status_code,403)
        self.login('admin@demo.edu','Admin123!');self.assertEqual(self.c.get('/admin/audit/export').status_code,200)

    def test_report_filters_csv_export_and_invalid_filters(self):
        self.login()
        report=self.c.get('/reports/1?status=submitted')
        self.assertEqual(report.status_code,200)
        self.assertIn('PERFORMANCE ANALYTICS',report.get_data(as_text=True))
        exported=self.c.get('/reports/1/export?status=submitted')
        self.assertEqual(exported.status_code,200)
        self.assertIn('text/csv',exported.mimetype)
        self.assertIn('Attempt ID,Student,Status',exported.get_data(as_text=True))
        self.assertEqual(self.c.get('/reports/1?status=unexpected').status_code,400)
        self.assertEqual(self.c.get('/courses/1/audit?start=bad-date').status_code,400)

if __name__=='__main__':unittest.main()
