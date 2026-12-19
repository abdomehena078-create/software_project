# Production image for the Online Quiz & Auto-Grading System.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt "gunicorn>=23.0"

COPY src ./src
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

RUN chmod +x /usr/local/bin/docker-entrypoint.sh \
 && useradd --create-home --shell /usr/sbin/nologin appuser \
 && mkdir -p /app/src/instance /data \
 && chown -R appuser:appuser /app /data

USER appuser

EXPOSE 8000

ENTRYPOINT ["docker-entrypoint.sh"]
