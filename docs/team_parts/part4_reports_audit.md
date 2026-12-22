# Part 4 — Bonus Features, Reports & Audit Logs

**Owner:** Loai Mohamed

> Part 4 adds performance reports, roster import and export, copying questions between courses, cloning quizzes, and the audit log. It uses the same sign-in, CSRF and course-ownership checks as Parts 1–3.

## Responsibilities

- Performance reports for each quiz, with a status filter, score distribution and per-question full-credit counts.
- Report export to CSV.
- Student roster import from CSV, and roster export to CSV.
- Copying an active question into another active course.
- Cloning a quiz as a draft.
- Course audit log (one course) and system audit log (all courses), with filters and CSV export.
- CSV safety for every export (spreadsheet formula injection).

## Files I'm responsible for

| File | Responsibility |
|---|---|
| `src/controllers/bonus_controller.py` | Routes, permission checks, CSRF, report queries |
| `src/models/bonus.py` | Service layer: validation, error handling, CSV calls |
| `src/repositories/bonus_repository.py` | SQL and transactions for roster import, copy, clone and audit queries |
| `src/adapters/csv_adapter.py` | Roster CSV parsing, CSV output and formula safety |
| `src/views/reports.html` | Report page |
| `src/views/audit.html` | Audit log search page |
| `src/views/roster_import.html` | Roster import summary page |
| `tests/test_bonus_http.py` | HTTP tests |
| `tests/test_bonus_services.py` | Service tests |

## Key functions

**Controller** (`bonus_controller.py`): `reports()`, `report_rows()`, `export_csv()`, `roster_import()`, `roster_export()`, `question_copy()`, `quiz_clone()`, `audit_view()`, `course_audit()`, `course_audit_export()`, `admin_audit()`, `admin_audit_export()`.

**Service** (`models/bonus.py`): `import_roster()`, `roster_csv()`, `copy_question()`, `clone_quiz()`, `audit_rows()`, `audit_csv()`.

**Repository** (`bonus_repository.py`): `BonusRepository.import_roster()`, `roster_rows()`, `copy_question()`, `clone_quiz()`, `audit_rows()`.

**CSV adapter** (`csv_adapter.py`): `CSVAdapter.parse_roster()`, `encode()`, `safe_cell()`.

## Permissions

Every route needs a signed-in user. Signed-out users are sent to the login page. Students get 403 on every route below. The checks come from `controllers/helpers.py` (`must`, `course_rights`, `quiz_rights`).

| Route | Method | Who can use it |
|---|---|---|
| `/reports/<quiz_id>` | GET | Admin, or the instructor who owns the quiz's course |
| `/reports/<quiz_id>/export` | GET | Admin, or the instructor who owns the quiz's course |
| `/courses/<course_id>/roster/export` | GET | Admin, or the course owner |
| `/courses/<course_id>/roster/import` | POST | Admin, or the course owner. Course must be active |
| `/questions/<question_id>/copy` | POST | Admin, or an instructor who owns both the source and the target course. Target course must be active |
| `/quizzes/<quiz_id>/clone` | POST | Admin, or the course owner. Course must be active |
| `/courses/<course_id>/audit` and `/audit/export` | GET | Admin, or the course owner |
| `/admin/audit` and `/admin/audit/export` | GET | Admin only |

The POST routes also check the `_csrf` token and return 403 if it's wrong.

The service and repository functions don't check roles. They only record `actor_id` in audit events.

## Reports

- **Page:** `GET /reports/<quiz_id>?status=all|active|submitted`. Any other value returns a 400 error.
- **Attempts:** the number of attempts that match the status filter.
- **Average mark:** the mean score of submitted attempts in the filter, rounded to 2 decimals. With `active`, there are no submitted attempts, so it shows 0.
- **Total points:** the sum of the points of the quiz's questions.
- **Score distribution:** each submitted score as a % of the total points, in four bands: 0–49%, 50–69%, 70–89%, 90–100%.
- **Per-question full credit:** for each question, the number of responses in submitted attempts that got full points, out of the total number of responses in submitted attempts. The total includes responses that are not graded yet.
- **CSV:** `GET /reports/<quiz_id>/export?status=...` returns the columns `Attempt ID`, `Student`, `Status`, `Submitted UTC`, `Score` and `Released UTC`. The score is only filled in for submitted attempts. The file is named `quiz_<id>_<status>.csv`. It has no row limit.
- The report queries are in the controller (`report_rows()` and the stats query), not in the repository.

## Roster import and export

- **Import:** `POST /courses/<course_id>/roster/import` with a file in the `file` field.
  - UTF-8 CSV (a BOM is allowed), at most 1 MB and 500 data rows.
  - Must have an `email` column. Header names are not case-sensitive. Duplicate headers and files with no data rows are rejected.
  - Each row is matched by email (trimmed, not case-sensitive) to an active student account.
  - Each row gets one result: `imported` (a new enrollment, or an inactive one set back to active with a new `joined_at`), `skipped` (already actively enrolled), or `error` (no matching active student).
  - The whole import runs in one transaction. Each imported row writes a `roster.bulk_enroll` audit event, and the import ends with one `roster.bulk_import` event holding the summary.
- **Export:** `GET /courses/<course_id>/roster/export` returns the active students with the columns `email`, `full_name`, `status` and `joined_at`, sorted by full name, then email. The file is named `course-<id>-roster.csv`.

## Audit log

- **Course view** (`/courses/<course_id>/audit`): events for the course itself, and for its questions, quizzes, quiz attempts and responses.
- **System view** (`/admin/audit`): events for all courses.
- **Filters:**
  - `start` and `end`: dates in `YYYY-MM-DD` format, matched against the event date (UTC)
  - `actor_id`: a positive whole number
  - `action` and `entity`: case-insensitive "contains" match
  - `search`: case-insensitive "contains" match across action, target, detail and actor name
- **Limit:** the newest 500 matching events. Export uses the same filters and the same limit.
- **CSV columns:** `id`, `actor_id`, `actor_name`, `action`, `target`, `detail`, `created_at`. Events with no actor show `System`.
- **Errors (400):** an invalid date, a start date after the end date, or an invalid `actor_id`.

## Copy question and clone quiz

**Copy question** (`POST /questions/<question_id>/copy`, field `target_course_id`)
- Copies an active question into another active course as a new active question (version 1, no parent).
- Copies the topic, type, prompt, options, answer key, points and rubric.
- Rejects inactive questions, and copying into the same course.
- Audit: `question.copy_out` on the source course, and `question.copy_in` on the new question.

**Clone quiz** (`POST /quizzes/<quiz_id>/clone`, optional field `title`)
- Creates a draft in the same course, with the same instructions, open and close times, duration, attempt limit, release policy and shuffle settings.
- Links the same questions, with the same question IDs, positions, points and snapshots. Attempts are not copied.
- If the title is empty, the copy is named `<original title> (copy)`. Titles can be at most 200 characters.
- Redirects to the quiz editor. Audit: `quiz.clone`.

## CSV safety

- A text cell that starts with `=`, `+`, `-` or `@` (ignoring leading spaces), or with a tab, CR or LF, gets a `'` in front. Spreadsheet apps then show it as text and don't run it as a formula.
- Applied to every cell of the roster and audit exports, and to the student name in the report export.
- Numbers and empty values are written unchanged.

## Data

These are the tables the Part 4 features read or write. Only the columns they use are listed. Full definitions are in `src/database/schema.py`. The `attempt_items` table is not used by these features.

| Table | Used by | Key columns and constraints |
|---|---|---|
| `users` | Roster import, audit actor names | `id`, `email`, `full_name`, `role` (import matches `student`), `status` (import matches `active`) |
| `courses` | Enrollments, questions, quizzes, course audit | `id`, `code`, `title`, `status`, `instructor_id` |
| `enrollments` | Roster import and export | `course_id`, `student_id`, `status`, `joined_at`. Unique on (`course_id`, `student_id`) |
| `questions` | Question copy | `course_id`, `topic`, `type`, `prompt`, `options`, `answer_key`, `points` (> 0), `rubric`, `status`, `version`, `parent_id` |
| `quizzes` | Quiz clone, reports | `course_id`, `title`, `instructions`, `opens_at`, `closes_at`, `duration`, `attempt_limit` (> 0), `release_policy`, `shuffle_questions`, `shuffle_choices`, `status` (default `draft`), `published_at` |
| `quiz_questions` | Quiz clone, report totals and per-question stats | `quiz_id`, `question_id`, `position`, `points` (> 0), `snapshot`. Unique on (`quiz_id`, `question_id`) |
| `attempts` | Reports, course audit | `quiz_id`, `enrollment_id`, `state`, `score`, `submitted_at`, `released_at` |
| `responses` | Reports, course audit | `attempt_id`, `quiz_question_id`, `awarded_points`. Unique on (`attempt_id`, `quiz_question_id`) |
| `audit_events` | Every audit write and audit search | `actor_id` (nullable), `action`, `target`, `detail`, `created_at` |

## Audit actions

| Action | Written by |
|---|---|
| `roster.bulk_enroll` | Roster import, once per imported row |
| `roster.bulk_import` | Roster import, once with the summary |
| `question.copy_out` | Question copy, on the source course |
| `question.copy_in` | Question copy, on the new question |
| `quiz.clone` | Quiz clone |

## Tests

From the project root, with `PYTHONPATH=src` set first, as CI does. In PowerShell:

```powershell
$env:PYTHONPATH="src"
python -m unittest discover -s tests -v
```

CI (`.github/workflows/tests.yml`) runs this command, then a pytest coverage check that needs 80% coverage for `controllers` and `repositories`.

**Bonus HTTP tests** (`tests/test_bonus_http.py`):
- `test_roster_upload_download_csrf`: roster import and export, a bad CSRF token (403), and another instructor's course (403).
- `test_copy_clone_publish_and_student_attempt`: copying into another instructor's course (403), copy, clone, publish, a student attempt, and a student blocked from the course audit (403).
- `test_audit_scoping_and_admin_export`: course audit filters and export, an instructor blocked from the system audit (403), another instructor's course blocked (403), and the admin export.
- `test_report_filters_csv_export_and_invalid_filters`: report page and CSV export, an invalid report status (400), and an invalid audit date (400).

**Bonus service tests** (`tests/test_bonus_services.py`):
- `test_import_repeat_restore_and_export`
- `test_invalid_roster`
- `test_copy_independent_question`
- `test_clone_preserves_snapshots_not_attempts`
- `test_audit_scopes_filters_and_export`
- `test_formula_escaping`

**Related:** `CSVAdapterTests` in `tests/test_phase5_patterns.py` covers roster parsing (BOM and header names) and formula escaping in the adapter.

**Not covered by a test:** students and other instructors getting 403 on the report pages. This was checked by hand. Adding a test would close the gap.

## Demo

Demo accounts (passwords are in `src/models/seed.py`):
- `instructor@demo.edu`: owns the demo course, CSAI203
- `student@demo.edu`: enrolled in CSAI203
- `admin@demo.edu`: administrator

1. Sign in as `instructor@demo.edu` and open **CSAI203** from Courses.
2. **Roster import:** on the course page, choose a CSV with an `email` column containing `student@demo.edu`, `newstudent@demo.edu` and `unknown@demo.edu`. Click **Import student roster CSV**. The summary shows 1 imported, 1 skipped (already enrolled) and 1 error (no account).
3. Click **Export student roster CSV**. The columns are `email`, `full_name`, `status` and `joined_at`.
4. **Copy question:** create a second active course from the Courses page. Back in CSAI203, open **Question bank**, use **Copy question** on an active question, and choose the new course. The copy appears in the new course's question bank.
5. **Clone quiz:** open **Quizzes & reports** and click **Clone quiz** on a quiz. You can enter a title. The clone opens in the editor as a draft. Click **Publish quiz**.
6. Sign in as `student@demo.edu`, start the published quiz, answer, and submit.
7. Sign in as the instructor again and click **Report** on the quiz. Change the **Status** filter to All, Active or Submitted to see the table and score bands change. Click **Export CSV**.
8. Click **Audit log** on the course page. Set a date range (UTC), enter `roster` in the action filter, click **Search**, and then **Export audit CSV**.
9. Sign in as `admin@demo.edu` and open **Search / export audit log** from the admin page. This is the system view, across all courses.
10. **Permission check:** sign in as `student@demo.edu` and open `/courses/1/audit`. The page returns 403.

## Limits

- Roster import: 1 MB and 500 data rows per file.
- Audit search and export: the newest 500 matching events, with no pagination.
- Report export: all attempts that match the filter, with no row limit.

## Notes for review

- Students and other instructors get 403 on the report pages. This was checked by hand, not by a test.
- The "responses" count in the per-question stats includes responses that are not graded yet.
- `reports()` checks the status value before the sign-in check, so a signed-out request with an invalid status gets a 400 error instead of a login redirect. This is minor.
- `repositories/bonus_repository.py` and `adapters/csv_adapter.py` are not in the team README's file table. They should be added there.