# Online Quiz & Auto-Grading System

CSAI 203 - Introduction to Software Engineering, Fall 2026 (Team 11)

A Flask web application for running online quizzes. Instructors create courses, build a
question bank and publish timed quizzes; students take attempts that save answers while
they work and are graded automatically for the objective question types; administrators
manage accounts and read the audit log. Data is stored in SQLite, the pages are Jinja
templates with plain CSS and JavaScript, and the application is packaged as a Docker image.

## Team
- Abdelrahman Sabry - 202612548
- Mohamed Ismael - 202402049
- Saeed Mohamed (Representative) - 202400436
- Loai Mohamed - 202400433

## Documents
- Phase 2 SRS: `docs/phase2_srs/CSAI203_SRS_Team11_202400436.pdf`
- Phase 3 Design: `docs/phase3_design/CSAI203_Design_Team11_202400436.pdf`
- Final project report: `docs/FinalReport.pdf`
- Bonus documents (SRS v2, Design v2, bonus report): `docs/phase5/`
- Team division and file ownership: `docs/team_parts/README.md`
- Deployment guide: `deployment/README.md`
- Index of every document: `docs/README.md`

## Repository Structure

- `src/` - application code
  - `src/controllers/` - Flask Blueprints and request handling
  - `src/models/` - model functions and business rules
  - `src/database/` - SQLite connection and schema
  - `src/repositories/` - persistence for Phase 5 workflows
  - `src/adapters/` - CSV input and output conversion
  - `src/services/` - grading strategies
  - `src/views/` - Jinja templates
  - `src/static/` - CSS and JavaScript
- `tests/` - automated tests
- `docs/` - project documents
- `deployment/` - deployment instructions and configuration

## Local setup

Windows (PowerShell):
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python src/app.py
```

macOS or Linux:
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/app.py
```

Open http://127.0.0.1:8000. The first start creates the SQLite database and the demo
accounts.

## Configuration

The application reads these environment variables; `.env.example` lists the same names with
non-sensitive defaults.

| variable | default | what it does |
| --- | --- | --- |
| `QUIZ_CONFIG` | `development` | `development`, `testing` or `production`. |
| `QUIZ_DB` | `src/instance/quiz.sqlite3` | path of the SQLite file. |
| `QUIZ_SESSION_SECRET` | random key saved in `src/instance/.cookie_secret` | session signing key. Required when `QUIZ_CONFIG=production`. |
| `QUIZ_COOKIE_SECURE` | `0` | set to `1` when the site is served over HTTPS. |
| `QUIZ_NO_DEMO` | unset | set to `1` to skip the demo accounts and the sample quiz. |
| `QUIZ_HOST`, `QUIZ_PORT` | `127.0.0.1`, `8000` | address of the development server. |
| `QUIZ_DEBUG` | `0` | set to `1` to turn on Flask debug mode in development. |

## Tests

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m unittest discover -s tests -v
pytest --cov=controllers --cov=repositories --cov-report=term-missing
```

The workflow in `.github/workflows/tests.yml` runs both commands on every push and pull
request, and then builds the Docker image.

## Database schema and seed data

- Tables: `src/database/schema.py`
- Connection and helpers: `src/database/connection.py`
- Demo accounts and the sample quiz: `src/models/seed.py`, created by `init_db()`

The seed data contains synthetic demo accounts for an administrator, instructor and
student. These demo credentials are defined in `src/models/seed.py` and must not be used in
production.

## Docker

```powershell
docker build -t quiz-app .
docker run --rm -p 8000:8000 -e QUIZ_SESSION_SECRET=replace-with-a-long-random-value -e QUIZ_DB=/data/quiz.sqlite3 -v quiz-data:/data quiz-app
```

Open http://localhost:8000. In deployment, use a private session secret, enable secure
cookies behind HTTPS, and back up the database volume. `deployment/README.md` has the full
steps and the docker compose file.
