# Online Quiz & Auto-Grading System

CSAI 203 - Introduction to Software Engineering, Fall 2026 (Team 1)

## Team Members
- Abdelrahman Sabry - 202612548
- Mohamed Ismael - 202402049
- Saeed Mohamed (Representative) - 202400436
- Loai Mohamed - 202400433

## Description
A browser-based platform where instructors build question banks and timed quizzes, and students take assessments with auto-graded results.

## Documents
- [SRS (Phase 2)](docs/phase2_srs/CSAI203_SRS_Team1_202400436.pdf)
- [Design Document (Phase 3)](docs/phase3_design/CSAI203_Design_Team1_202400436.pdf)
- [Design Diagrams (draw.io)](docs/phase3_design/CSAI203_Design_Diagrams_Team1.drawio)

## Repository Structure
- `src/` - all application code
  - `src/controllers/` - Controller layer: Flask blueprints and request handling (one file per team part)
  - `src/models/` - Model layer: users, audit trail, demo data, bonus services
  - `src/database/` - SQLite connection helpers and schema
  - `src/views/` - View layer: Jinja2 pages
  - `src/static/` - CSS and JavaScript
  - `src/app.py` - application entry point, `src/config.py` - configuration
- `docs/` - SRS, design document, diagrams and team division (`docs/team_parts/`)
- `tests/` - test cases
- `deployment/` - deployment instructions and configuration

## Setup
```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python src/app.py          # open http://127.0.0.1:8000
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
```
The application modules live in `src/`, so the run commands put that folder on the import path. `python src/app.py` does this automatically; the tests need `PYTHONPATH=src` (`pytest` picks it up from `pytest.ini`).

## Deployment
The `Dockerfile` in the repository root builds the app image and runs it with gunicorn.
`deployment/README.md` has the exact run and deploy steps, and `deployment/docker-compose.yml` starts it with one command.
