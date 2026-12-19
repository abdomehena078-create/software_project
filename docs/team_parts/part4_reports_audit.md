# Part 4: Reports, Exports, and Audit Logs (Bonus)

## Overview
This part covers the Bonus features that work on a whole course: roster import and export, the audit log (course view and admin view), copying questions between courses, and cloning quizzes.

The service logic is in `models/bonus.py`, and the HTTP handlers are in `controllers/bonus_controller.py`. Both files are on `main`. `models/bonus.py` was last changed by the Part 3 commit `b3700bf`.

The branch `part4-loai-bonus-reports-audit` has one extra commit on top, `aa057f7` ("Add empty line for code formatting in bonus.py"). This PR only documents the code on `main` and does not change any code.

## Files
- `models/bonus.py`: service functions for roster import and export, audit export, question copy, quiz clone, and CSV helpers
- `controllers/bonus_controller.py`: HTTP handlers for question copy, quiz clone, and audit views
- `database/schema.py`: table definitions
- `tests/test_bonus_services.py`: service tests
- `tests/test_bonus_http.py`: HTTP tests
- Unconfirmed: the file that contains the roster import and export routes

## Features

### 1. Roster import (`import_roster`)
- Accepts a UTF-8 CSV (a BOM is allowed) of up to 1 MB and 500 rows. The file must have an `email` column. Header names are case-insensitive, and duplicate headers are rejected.
- Each row is matched to an active student account by email:
  - No matching active student: `error`
  - Already actively enrolled in the course: `skipped`
  - New enrollment, or a previously inactive one: `imported`
- A previously inactive enrollment is set back to active, and its `joined_at` is updated to the import time.
- Returns a summary (count per status) and a result for each row.
- Runs in one database transaction. Each imported row writes a `roster.bulk_enroll` audit event. The import ends with one `roster.bulk_import` event that holds the summary.

### 2. Roster export (`roster_csv`)
- Exports the active students of a course with the columns `email`, `full_name`, `status`, and `joined_at`.
- Sorted by full name, then email.

### 3. Audit log export (`audit_rows`, `audit_csv`)
- Returns audit events for a course. This includes events on the course itself and on its questions, quizzes, quiz attempts, and responses.
- Filters:
  - `start` and `end`: dates in `YYYY-MM-DD` format
  - `actor_id`: a positive integer
  - `action` and `entity`: case-insensitive text match
  - `search`: text match on action, target, detail, and actor name
- Returns at most 500 rows, newest first.
- CSV columns: `id`, `actor_id`, `actor_name`, `action`, `target`, `detail`, `created_at`. Events with no actor show `System`.
- An invalid date, a start date after the end date, or an invalid `actor_id` raises `BonusError`.

### 4. Copy question (`copy_question`)
- Copies an active question into another course as a new active question, with version 1 and no parent.
- The copy includes the topic, type, prompt, options, answer key, points, and rubric.
- Writes `question.copy_out` on the source course and `question.copy_in` on the new question.
- Rejects inactive questions and copies into the same course.

### 5. Clone quiz (`clone_quiz`)
- Creates a draft copy of a quiz with the same settings and the same questions (same question IDs, positions, points, and snapshots). Attempts are not copied.
- If the new title is empty, the copy is named `<original title> (copy)`. Titles are limited to 200 characters.
- Writes `quiz.clone`.

### 6. CSV safety (`csv_cell`, `csv_text`)
- Every exported text cell that starts with `=`, `+`, `-`, `@`, tab, CR, or LF gets a `'` prefix, so spreadsheet apps do not run it as a formula.
- Only text values are changed. Numbers are written as they are.

## Permissions
The service functions do not check roles. They only record `actor_id` in audit events, so access control is enforced in the controller.

| Handler | Who can call it |
|---|---|
| `question_copy(question_id)` | Unconfirmed |
| `quiz_clone(quiz_id)` | Unconfirmed |
| `course_audit(course_id)` and `course_audit_export(course_id)`: audit for one course | Unconfirmed |
| `admin_audit()` and `admin_audit_export()`: audit for all courses | Unconfirmed |
| Roster import and export routes | Unconfirmed |

The names `admin_audit` and `admin_audit_export` suggest admin-only access, and the test `test_audit_scoping_and_admin_export` covers the admin export. The exact role check is unconfirmed.

## Data
The tables below are the ones these features read or write. Only the columns they use are listed. Full definitions are in `database/schema.py`. The `attempt_items` table is not used by these features.

| Table | Used by | Key columns and constraints |
|---|---|---|
| `users` | Roster import, audit actor names | `id`, `email`, `full_name`, `role` (import matches `student`), `status` (import matches `active`) |
| `courses` | Referenced by enrollments, questions, quizzes | `id`, `code`, `title`, `status`, `instructor_id` |
| `enrollments` | Roster import and export | `course_id`, `student_id`, `status`, `joined_at`. Unique on (`course_id`, `student_id`) |
| `questions` | Copy question | `course_id`, `topic`, `type`, `prompt`, `options`, `answer_key`, `points` (> 0), `rubric`, `status`, `version`, `parent_id` |
| `quizzes` | Clone quiz | `course_id`, `title`, `instructions`, `opens_at`, `closes_at`, `duration`, `attempt_limit` (> 0), `release_policy`, `shuffle_questions`, `shuffle_choices`, `status` (default `draft`), `published_at` |
| `quiz_questions` | Clone quiz | `quiz_id`, `question_id`, `position`, `points` (> 0), `snapshot`. Unique on (`quiz_id`, `question_id`) |
| `attempts` | Audit export (course filter) | `quiz_id`, `enrollment_id`, `started_at`, `deadline`, `state`, `submitted_at`, `score`, `released_at` |
| `responses` | Audit export (course filter) | `attempt_id`, `quiz_question_id`, `answer`, `saved_at`, `awarded_points`, `graded_by`, `feedback`. Unique on (`attempt_id`, `quiz_question_id`) |
| `audit_events` | Every audit write and the audit export | `actor_id` (nullable), `target`, `detail`, `created_at` |

## Audit actions

| Action | Written by |
|---|---|
| `roster.bulk_enroll` | Roster import, once per imported row |
| `roster.bulk_import` | Roster import, summary |
| `question.copy_out` | Copy question, on the source course |
| `question.copy_in` | Copy question, on the new question |
| `quiz.clone` | Clone quiz |

## Tests
Run from the project root:
`pytest tests/test_bonus_services.py tests/test_bonus_http.py -v`

HTTP tests (`tests/test_bonus_http.py`):
- `test_roster_upload_download_csrf`: roster upload and download, with CSRF checks.
- `test_copy_clone_publish_and_student_attempt`: copy a question, clone and publish a quiz, then a student attempt.
- `test_audit_scoping_and_admin_export`: audit scoping and the admin export.

Service tests (`tests/test_bonus_services.py`):
- `test_import_repeat_restore_and_export`: roster import, repeated import, restoring an inactive enrollment, and export.
- `test_invalid_roster`: invalid roster files are rejected.
- `test_copy_independent_question`: a copied question is separate from the original.
- `test_clone_preserves_snapshots_not_attempts`: cloning keeps the question snapshots and does not copy attempts.
- `test_audit_scopes_filters_and_export`: audit scope, filters, and CSV export.
- `test_formula_escaping`: formula escaping in CSV output.

## Demo
1. Log in as the course instructor (account or role: Unconfirmed).
2. Open the course roster page (page name: Unconfirmed). Upload a CSV with an `email` column and check the summary counts.
3. Download the roster CSV and check its columns: `email`, `full_name`, `status`, `joined_at`.
4. Copy a question from this course to another course (where: Unconfirmed).
5. Clone a quiz and check that the new quiz is a draft.
6. Publish the cloned quiz. Log in as a student and start an attempt.
7. Log in as an admin, open the audit log (page name: Unconfirmed), set a date range, and download the CSV.

## Limits
- Roster import: 1 MB and 500 rows per file.
- Audit export: 500 rows, no pagination.

## Unconfirmed items for review
- Role check for each handler (see Permissions).
- The file that contains the roster import and export routes.
- Page names used in the demo.
- Whether the service test list has more tests than the six above.