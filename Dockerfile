# DeskFlow - development image for the Django web service.
FROM python:3.13-slim-trixie

# Don't write .pyc files, and send Python output straight to the container log.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies first: this layer is reused until requirements.txt changes.
# psycopg-binary ships its own libpq, so no system packages are needed.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Run as an unprivileged user instead of root.
RUN useradd --create-home --uid 1000 deskflow

# .dockerignore keeps .env, virtual environments and .git out of the image.
COPY --chown=deskflow:deskflow . .

USER deskflow

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
