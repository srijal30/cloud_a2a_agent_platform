# Backend service: API, agent loop, A2A endpoints, and the frontend's static files.
# Build from the repo root so the image gets db/ and frontend/ too:
#   docker build -f backend/Dockerfile -t backend .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY db/ db/
COPY backend/ backend/
COPY frontend/ frontend/

RUN useradd --create-home --uid 10001 app
USER app

# Cloud Run sets PORT; locally it defaults to 8000.
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
