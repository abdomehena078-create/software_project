# Deployment

The app runs as a container image built from the `Dockerfile` in the repository root.
The image installs the requirements, creates the SQLite tables on first start and serves
the app with gunicorn on port 8000.

## Run it with Docker

Build the image from the repository root:

```
docker build -t quiz-app .
```

Run it, keeping the database on a volume so it survives a restart:

```
docker run -d --name quiz-app -p 8000:8000 \
  -e QUIZ_SESSION_SECRET="$(python3 -c 'import secrets;print(secrets.token_hex(32))')" \
  -e QUIZ_DB=/data/quiz.sqlite3 \
  -v quiz-data:/data \
  quiz-app
```

Open http://localhost:8000. Follow the gunicorn log with `docker logs -f quiz-app`.

## Run it with docker compose

`deployment/docker-compose.yml` is the same setup in one file:

```
cd deployment
export QUIZ_SESSION_SECRET=$(python3 -c 'import secrets;print(secrets.token_hex(32))')
docker compose up -d --build
```

## Settings

| variable | default | what it does |
| --- | --- | --- |
| `QUIZ_SESSION_SECRET` | random value saved in `instance/.cookie_secret` | Flask session signing key. Set it in production so sessions survive a restart. |
| `QUIZ_DB` | `src/instance/quiz.sqlite3` | path of the SQLite file. Point it at the volume. |
| `QUIZ_COOKIE_SECURE` | `0` | set to `1` when the site is served over HTTPS. |
| `QUIZ_NO_DEMO` | unset | set to `1` to skip the demo accounts and the sample quiz. |
| `PORT` | `8000` | port gunicorn listens on inside the container. |
| `WEB_WORKERS` | `2` | number of gunicorn workers. |
| `QUIZ_HOST`, `QUIZ_PORT` | `127.0.0.1`, `8000` | only used by `python src/app.py` (the development server). |

## Deploying on a server

1. Install Docker (with the compose plugin) on the server.
2. Clone the repository there and start it: `docker compose -f deployment/docker-compose.yml up -d --build`.
3. Put a reverse proxy with TLS in front of port 8000 (nginx or Caddy), then set `QUIZ_COOKIE_SECURE=1`.
4. Back up the database volume: `docker run --rm -v deployment_quiz-data:/data -v "$PWD":/backup alpine tar czf /backup/quiz-data.tgz -C /data .`
5. Update with `git pull` and `docker compose -f deployment/docker-compose.yml up -d --build`.

## Notes and limits

- No secrets in the repository. `QUIZ_SESSION_SECRET` comes from the environment, or from a `.env` file next to the compose file (`.env` is git ignored).
- SQLite is one file, so run a single container. For more than a small class, move the database to Postgres.
- The deadline worker (`start_deadline_worker()` in `src/controllers/exam_controller.py`) only starts with `python src/app.py`. Under gunicorn it does not run, so overdue attempts are finalized the next time `expire_overdue()` is called. If that matters, run it from a cron job or a separate worker process.
