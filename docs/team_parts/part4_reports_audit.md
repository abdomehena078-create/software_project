# Part 4: Reports and Audit Logs

## Overview
This part covers CSV exports for the Bonus features: the student roster and the audit log. The code is in `bonus.py`.

## Files
- `bonus.py`

## What It Does

### 1. Roster Export
- `roster_csv(course_id)` returns all **active** students enrolled in a course.
- Results are sorted by full name, then email.
- Columns: `email`, `full_name`, `status`, `joined_at`.

### 2. Audit Log Export
- `audit_rows(course_id, filters)` fetches audit events for a course. This includes events on the course itself and on its questions, quizzes, attempts, and responses.
- Supported filters:
  - Date range (`start`, `end`) in `YYYY-MM-DD` format
  - Actor (`actor_id`)
  - Action and entity
  - Free-text search
- Results are capped at 500 rows, newest first.
- `audit_csv(rows)` converts the results to CSV.

### 3. CSV Safety (Formula Injection)
- `csv_cell(value)` adds an apostrophe before text that starts with `=`, `+`, `-`, `@`, tab, CR, or LF. This stops spreadsheet apps from running the cell as a formula.
- `csv_text(headers, rows)` builds the CSV and applies `csv_cell` to every cell.

### 4. Input Validation
- Invalid dates raise `BonusError`.
- The start date must not be after the end date.
- `actor_id` must be a positive integer.

## Notes
- Results are limited to 500 rows. There is no pagination yet.