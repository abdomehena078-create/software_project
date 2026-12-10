<div dir="rtl">

# Part 3 — Student, Exam Engine & Grading

**المسؤول:** Abdelrahman Sabry — **Branch:** `part3-abdelrahman-exam-engine-grading`

> **أصعب جزء.** ده أهم جزء من ناحية الـLogic، لأنه المسؤول عن تنفيذ الامتحان والتعامل مع الإجابات والتصحيح.

## المسؤوليات

- عرض الامتحانات المتاحة للطالب.
- بدء محاولة الامتحان.
- Countdown Timer.
- Autosave للإجابات.
- التعامل مع انتهاء الوقت.
- Background Deadline Worker.
- Submit Quiz.
- Automatic Grading للـMCQ.
- Manual Grading للـEssay.
- Release Results.
- عرض النتيجة للطالب.

## الملفات المسؤول عنها

| File | المسؤولية |
|---|---|
| `src/controllers/exam_controller.py` | Exam Engine & Grading |
| `static/app.js` | Timer وAutosave وSubmit |
| `templates/my_quizzes.html` | امتحانات الطالب |
| `templates/attempt.html` | واجهة حل الامتحان |
| `templates/grading.html` | التصحيح اليدوي |
| `templates/my_results.html` | قائمة النتائج |
| `templates/result.html` | تفاصيل النتيجة |

## أهم الـFunctions

`my_quizzes()`، `my_results()`، `start()`، `attempt_page()`، `save()`، `submit()`، `finalize()`، `if_expired()`، `expire_overdue()`، `start_deadline_worker()`، `grade_response()`، `grading_page()`، `release()`، `results()`.

## هيعمل Demo إزاي؟

يدخل بحساب Abdelrahman، ويبدأ امتحان، ويحل الأسئلة، ويوضح إن الإجابات بتتحفظ تلقائياً، وبعدها يسلم الامتحان. ثم يدخل بحساب الـInstructor، ويصحح الـEssay وينشر النتيجة.

</div>
