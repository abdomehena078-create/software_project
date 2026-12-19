"""Part 4 - Bonus Features, Reports & Audit Logs (HTTP routes).

Performance reports and CSV export, roster import/export, question copy, quiz clone and
audit-log search/export. The bonus logic itself lives in models/bonus.py.
"""
import csv, io
from flask import Blueprint, request, Response
import models as m
from models import bonus
from models.bonus import csv_cell
from controllers.helpers import page, go, error, must, form, positive, course_rights, quiz_rights

bp = Blueprint('bonus', __name__)

def report_rows(quiz_id,status):
    sql='''SELECT a.*,u.full_name student FROM attempts a
           JOIN enrollments e ON e.id=a.enrollment_id JOIN users u ON u.id=e.student_id WHERE a.quiz_id=?'''
    args=[quiz_id]
    if status in ('active','submitted'):sql+=' AND a.state=?';args.append(status)
    return m.query(sql+' ORDER BY a.id',args)

@bp.get('/reports/<int:quiz_id>')
def reports(quiz_id):
    status=request.args.get('status','all')
    if status not in ('all','active','submitted'): error('Invalid report status.')
    q,c=quiz_rights(request,quiz_id);rows=report_rows(quiz_id,status)
    submitted=[r for r in rows if r['state']=='submitted']
    avg=sum(r['score'] for r in submitted)/len(submitted) if submitted else 0
    dist={'0-49%':0,'50-69%':0,'70-89%':0,'90-100%':0}
    maximum=m.query('SELECT COALESCE(SUM(points),0) points FROM quiz_questions WHERE quiz_id=?',(quiz_id,),one=True)['points']
    for r in submitted:
        p=(r['score']/maximum*100) if maximum else 0
        label='0-49%' if p<50 else '50-69%' if p<70 else '70-89%' if p<90 else '90-100%'
        dist[label]+=1
    stats=m.query('''SELECT qq.id,qq.position,qq.points, json_extract(qq.snapshot,'$.prompt') prompt,
                   SUM(CASE WHEN r.awarded_points=qq.points THEN 1 ELSE 0 END) full_credit,
                   COUNT(r.id) graded_count
                   FROM quiz_questions qq LEFT JOIN responses r ON r.quiz_question_id=qq.id
                   AND r.attempt_id IN (SELECT id FROM attempts WHERE quiz_id=? AND state='submitted')
                   WHERE qq.quiz_id=? GROUP BY qq.id ORDER BY qq.position''',(quiz_id,quiz_id))
    return page(request,'reports.html',quiz=q,course=c,rows=rows,average=round(avg,2),maximum=maximum,
                dist=dist,stats=stats,status=status)

@bp.get('/reports/<int:quiz_id>/export')
def export_csv(quiz_id):
    status=request.args.get('status','all')
    if status not in ('all','active','submitted'): error('Invalid report status.')
    q,c=quiz_rights(request,quiz_id);rows=report_rows(quiz_id,status)
    buf=io.StringIO();writer=csv.writer(buf);writer.writerow(['Attempt ID','Student','Status','Submitted UTC','Score','Released UTC'])
    for x in rows:writer.writerow([x['id'],csv_cell(x['student']),x['state'],x['submitted_at'] or '',x['score'] if x['state']=='submitted' else '',x['released_at'] or ''])
    return Response(buf.getvalue(),mimetype='text/csv',
                             headers={'Content-Disposition':f'attachment; filename="quiz_{quiz_id}_{status}.csv"'})


# Bonus routes: same session, CSRF, database and course permissions as existing workflows.
@bp.app_errorhandler(bonus.BonusError)
def bonus_error(exc):
    return page(request,'error.html',status=400,error_msg=str(exc)),400

def csv_download(body,filename):
    return Response(body,mimetype='text/csv',headers={'Content-Disposition':f'attachment; filename="{filename}"'})

@bp.post('/courses/<int:course_id>/roster/import')
def roster_import(course_id):
    u=must(request,'admin','instructor'); c=course_rights(request,course_id); form(request)
    if c['status']!='active': error('Reopen the course before importing.')
    file=request.files.get('file')
    if not file or not file.filename: error('Choose a CSV file.')
    summary,rows=bonus.import_roster(course_id,file.stream.read(1_000_001),u['id'])
    return page(request,'roster_import.html',course=c,summary=summary,rows=rows)

@bp.get('/courses/<int:course_id>/roster/export')
def roster_export(course_id):
    course_rights(request,course_id)
    return csv_download(bonus.roster_csv(course_id),f'course-{course_id}-roster.csv')

@bp.post('/questions/<int:question_id>/copy')
def question_copy(question_id):
    u=must(request,'admin','instructor');f=form(request)
    q=m.query('SELECT * FROM questions WHERE id=?',(question_id,),one=True)
    if not q: error('Question not found',404)
    course_rights(request,q['course_id'])
    target=positive(f.get('target_course_id'),'Target course',True)
    c=course_rights(request,target)
    if c['status']!='active': error('Target course must be active.')
    new_id=bonus.copy_question(question_id,target,u['id'])
    return go(f'/courses/{target}/questions',request,f'Question copied successfully (#{new_id}).')

@bp.post('/quizzes/<int:quiz_id>/clone')
def quiz_clone(quiz_id):
    u=must(request,'admin','instructor');q,c=quiz_rights(request,quiz_id);f=form(request)
    if c['status']!='active':error('Reopen course before cloning.')
    new_id=bonus.clone_quiz(quiz_id,str(f.get('title','')),u['id'])
    return go(f'/quizzes/{new_id}/edit',request,'Quiz cloned as a draft. Review its dates and publish when ready.')

def audit_view(course_id=None,export=False):
    c=course_rights(request,course_id) if course_id is not None else None
    if c is None: must(request,'admin')
    filters={k:request.args.get(k,'').strip() for k in ('start','end','actor_id','action','entity','search')}
    rows=bonus.audit_rows(course_id,filters)
    if export: return csv_download(bonus.audit_csv(rows),f'course-{course_id}-audit.csv' if c else 'system-audit.csv')
    base=f'/courses/{course_id}/audit' if c else '/admin/audit'
    from urllib.parse import urlencode
    return page(request,'audit.html',course=c,rows=rows,filters=filters,base=base,export_url=base+'/export?'+urlencode(filters))

@bp.get('/courses/<int:course_id>/audit')
def course_audit(course_id): return audit_view(course_id)

@bp.get('/courses/<int:course_id>/audit/export')
def course_audit_export(course_id): return audit_view(course_id,True)

@bp.get('/admin/audit')
def admin_audit(): return audit_view()

@bp.get('/admin/audit/export')
def admin_audit_export(): return audit_view(export=True)
