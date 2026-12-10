<div dir="rtl">

# تقسيم المشروع على أعضاء الفريق

Online Quiz & Auto-Grading System — CSAI 203 (Team 1)

كل عضو مسؤول عن مجموعة ملفات مستقلة، وكل واحد بيشتغل على Branch خاص بيه.

| Part | المسؤول | Branch | الملخص |
|---|---|---|---|
| 1 | Saeed Mohamed | `part1-saeed-core-auth-admin` | Core, Authentication & Administration |
| 2 | Mohamed Ismael | `part2-mohamed-instructor-quiz-builder` | Instructor, Course Management & Quiz Builder |
| 3 | Abdelrahman Sabry | `part3-abdelrahman-exam-engine-grading` | Student, Exam Engine & Grading |
| 4 | Loai Mohamed | `part4-loai-bonus-reports-audit` | Bonus Features, Reports & Audit Logs |

## خريطة الملفات (MVC)

| File | Part |
|---|---|
| `src/core/app.py`، `src/core/permissions.py`، `src/core/views.py` | 1 |
| `src/controllers/auth_controller.py`، `src/controllers/admin_controller.py` | 1 |
| `src/models/database.py`، `app.py`، `pytest.ini`، `static/style.css` | 1 |
| `templates/base.html`، `login.html`، `admin.html`، `error.html` | 1 |
| `tests/test_app.py`، `.github/`، `requirements.txt`، `deployment/` | 1 |
| `src/controllers/instructor_controller.py` | 2 |
| `templates/courses.html`، `course.html`، `questions.html`، `question_form.html`، `quizzes.html`، `quiz_edit.html` | 2 |
| `static/question_form.js` | 2 |
| `src/controllers/exam_controller.py` | 3 |
| `templates/my_quizzes.html`، `attempt.html`، `grading.html`، `my_results.html`، `result.html` | 3 |
| `static/app.js` | 3 |
| `src/bonus.py`، `src/controllers/bonus_controller.py` | 4 |
| `templates/audit.html`، `roster_import.html`، `reports.html` | 4 |
| `tests/test_bonus_http.py`، `tests/test_bonus_services.py` | 4 |

## قواعد الشغل

- كل واحد يعدّل ملفات الـPart بتاعه بس، وعلى الـBranch بتاعه بس.
- الدوال المشتركة (`must`, `form`, `positive`, `course_rights`, `quiz_rights`) في `src/core/permissions.py` — أي تغيير فيها يمر على Saeed.
- بعد الشغل: Pull Request إلى `main` مع وصف واضح، ومنمسحش أي Branch بعد الـMerge.
- قبل أي Pull Request شغّل: `python -m unittest discover -s tests -v`.

</div>
