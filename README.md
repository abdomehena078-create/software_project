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
- `docs/` - SRS, design document, diagrams and team division (`docs/team_parts/`)
- `src/` - source code (MVC)
  - `controllers/` - Controller layer: routes and request handling
  - `core/` - Flask app, middleware, permission helpers, view helpers
  - `models/` - Model layer: SQLite persistence, schema and seed data
  - `bonus.py` - bonus services (CSV, clone/copy, audit)
- `templates/` - View layer: Jinja2 pages
- `static/` - CSS and JavaScript
- `tests/` - test cases
- `deployment/` - deployment instructions and configuration
- `app.py` - application entry point

## Setup
```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py          # open http://127.0.0.1:8000
.venv/bin/python -m unittest discover -s tests -v
```
