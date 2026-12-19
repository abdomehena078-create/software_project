#!/bin/sh
# Create the SQLite tables (and demo accounts unless QUIZ_NO_DEMO=1), then start gunicorn.
set -e

python - <<'PY'
import os
import models
models.init_db(seed=os.environ.get('QUIZ_NO_DEMO') != '1')
PY

exec gunicorn \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WEB_WORKERS:-2}" \
  --access-logfile - \
  --error-logfile - \
  app:app
