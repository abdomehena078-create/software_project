<div dir="rtl">

# Part 2 — Instructor, Course Management & Quiz Builder

**المسؤول:** Mohamed Ismael — **Branch:** `part2-mohamed-instructor-quiz-builder`

الشخص ده مسؤول عن تجهيز المحتوى التعليمي قبل ما الطالب يبدأ الامتحان.

## المسؤوليات

- Create & Edit Courses.
- Student Enrollment.
- Question Bank.
- إضافة أسئلة MCQ وEssay.
- تعديل وأرشفة الأسئلة.
- إنشاء الامتحانات.
- تحديد وقت الامتحان والدرجات وعدد المحاولات.
- إضافة الأسئلة للامتحان.
- Publish Quiz.

## الملفات المسؤول عنها

| File | المسؤولية |
|---|---|
| `controllers/instructor_controller.py` | إدارة الكورسات والأسئلة والامتحانات |
| `views/courses.html` | عرض الكورسات |
| `views/course.html` | تفاصيل الكورس |
| `views/questions.html` | بنك الأسئلة |
| `views/question_form.html` | إنشاء وتعديل الأسئلة |
| `views/quizzes.html` | عرض الامتحانات |
| `views/quiz_edit.html` | إعداد الامتحان |
| `static/question_form.js` | الجزء الخاص بتغيير نوع السؤال |

## أهم الـFunctions

`course_new()`، `course_edit()`، `course_toggle()`، `roster_add()`، `roster_remove()`، `question_input()`، `question_new_post()`، `question_edit_post()`، `question_archive()`، `quiz_new()`، `quiz_settings()`، `quiz_add_item()`، `quiz_item_update()`، `quiz_publish()`.

## هيعمل Demo إزاي؟

يدخل بحساب Mohamed كـInstructor، ويفتح كورس English، ويضيف سؤال جديد، ويعمل Quiz ويحدد وقته ودرجاته، وبعد كده ينشره للطلاب.

</div>
