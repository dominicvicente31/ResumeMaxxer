# The FastAPI backend as a small non-root container (public demo, render.yaml).
#   docker build -t resume-maxxer-api .
#   docker run -p 8000:8000 --env-file .env -e DEMO_MODE=replay resume-maxxer-api
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt

COPY resume_maxxer ./resume_maxxer
COPY demo_fixtures ./demo_fixtures

# llm.py counts daily API use in /app/.api_usage, so the app user owns /app.
RUN useradd --create-home --shell /usr/sbin/nologin app && chown -R app /app
USER app

EXPOSE 8000
CMD ["sh", "-c", "uvicorn resume_maxxer.api:app --host 0.0.0.0 --port ${PORT}"]
