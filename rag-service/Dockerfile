FROM python:3.13-slim

# No .pyc files in the image; logs go straight to stdout without buffering.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv
# Install dependencies first so this layer is cached until requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app app
COPY ingest ingest

# Run as an unprivileged user, not root.
RUN useradd --system --uid 10001 app
USER app

EXPOSE 8000
# --factory: uvicorn calls create_app(), which reads the settings and stops at once if one is missing.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
