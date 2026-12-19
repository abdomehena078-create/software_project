<div dir="rtl">

# تقسيم المشروع على أعضاء الفريق

Online Quiz & Auto-Grading System — CSAI 203 (Team 11)

كل عضو مسؤول عن مجموعة ملفات مستقلة، وكل واحد بيشتغل على Branch خاص بيه.

| Part | المسؤول | Branch | الملخص |
|---|---|---|---|
| 1 | Saeed Mohamed | `part1-saeed-core-auth-admin` | Core, Authentication & Administration |
| 2 | Mohamed Ismael | `part2-mohamed-instructor-quiz-builder` | Instructor, Course Management & Quiz Builder |
| 3 | Abdelrahman Sabry | `part3-abdelrahman-exam-engine-grading` | Student, Exam Engine & Grading |
| 4 | Loai Mohamed | `part4-loai-bonus-reports-audit` | Bonus Features, Reports & Audit Logs |

## خريطة الملفات (MVC)

```
software_project/
├── controllers/   Controller: كل Part له ملف
├── models/        Model: المستخدمين والـAudit والـSeed والـBonus
├── database/      الاتصال بقاعدة البيانات والـSchema
├── views/         View: صفحات HTML (Jinja2)
├── static/        CSS و JavaScript
├── tests/  docs/  deployment/
├── app.py         نقطة التشغيل
└── config.py      الإعدادات
```

| File | Part |
|---|---|
| `app.py`، `config.py`، `pytest.ini` | 1 |
| `controllers/helpers.py`، `middleware.py`، `auth_controller.py`، `admin_controller.py` | 1 |
| `database/`، `models/user.py`، `models/audit.py`، `models/seed.py` | 1 |
| `views/base.html`، `login.html`، `admin.html`، `error.html`، `static/style.css` | 1 |
| `tests/test_app.py`، `.github/`، `requirements.txt`، `deployment/` | 1 |
| `controllers/instructor_controller.py` | 2 |
| `views/courses.html`، `course.html`، `questions.html`، `question_form.html`، `quizzes.html`، `quiz_edit.html` | 2 |
| `static/question_form.js` | 2 |
| `controllers/exam_controller.py` | 3 |
| `views/my_quizzes.html`، `attempt.html`، `grading.html`، `my_results.html`، `result.html` | 3 |
| `static/app.js` | 3 |
| `models/bonus.py`، `controllers/bonus_controller.py` | 4 |
| `views/audit.html`، `roster_import.html`، `reports.html` | 4 |
| `tests/test_bonus_http.py`، `tests/test_bonus_services.py` | 4 |

## قواعد الشغل

- كل واحد يعدّل ملفات الـPart بتاعه بس، وعلى الـBranch بتاعه بس.
- الدوال المشتركة (`must`, `form`, `positive`, `course_rights`, `quiz_rights`) في `controllers/helpers.py` — أي تغيير فيها يمر على Saeed.
- بعد الشغل: Pull Request إلى `main` مع وصف واضح، ومنمسحش أي Branch بعد الـMerge.
- قبل أي Pull Request شغّل: `python -m unittest discover -s tests -v`.

</div>
