# Online Quiz & Auto-Grading System

CSAI 203 - Introduction to Software Engineering, Fall 2026 (Team 11)

## Team
- Abdelrahman Sabry - 202612548
- Mohamed Ismael - 202402049
- Saeed Mohamed (Representative) - 202400436
- Loai Mohamed - 202400433

## Documents
- Phase 2 SRS: `docs/phase2_srs/CSAI203_SRS_Team11_202400436.pdf`
- Phase 3 Design: `docs/phase3_design/CSAI203_Design_Team11_202400436.pdf`
- Final Project Report: `docs/FinalReport.pdf`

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

## Local setup (PowerShell)
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python src/app.py
```
Open http://127.0.0.1:8000. Run tests with `$env:PYTHONPATH='src'; python -m unittest discover -s tests -v`.

## Docker
```powershell
docker build -t quiz-app .
docker run --rm -p 8000:8000 -e QUIZ_SESSION_SECRET=replace-with-a-long-random-value -e QUIZ_DB=/data/quiz.sqlite3 -v quiz-data:/data quiz-app
```
Open http://localhost:8000. In deployment, use a private session secret, enable secure cookies behind HTTPS, and back up the database volume.

The seed data contains synthetic demo accounts for an administrator, instructor, and student. These demo credentials are defined in `src/models/seed.py` and must not be used in production.
