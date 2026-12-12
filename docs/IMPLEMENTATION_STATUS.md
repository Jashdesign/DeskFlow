# DeskFlow - Implementation Status

Legend: `[x]` done **and verified** · `[ ]` not done / not verified

Last verified: 2026-12-13

---

## Module 01 - Project Setup & Configuration

### Tasks

- [x] **1. GitHub repository** created and connected (`origin` remote configured)
- [x] **2. Python virtual environment** configured (Python 3.13)
- [x] **3. Django 5.2 and Django REST Framework** installed
- [x] **4. PostgreSQL** installed and configured (`deskflow_db` / `deskflow_user`)
- [x] **5. Environment variables** in `.env`, loaded with django-environ
- [x] **6. Django project** (`config`) and six apps under `apps/`: accounts,
      organizations, tickets, notifications, automation, reporting
- [x] **7. Custom User model** (`accounts.User`, email login)
- [x] **8. Docker & Docker Compose** (`Dockerfile`, `docker-compose.yml`, `.dockerignore`)
- [x] **9. Health-check API** (`GET /api/health/`)

### Configuration checks

- [x] `DJANGO_SETTINGS_MODULE = config.settings` (manage.py, wsgi.py, asgi.py)
- [x] `ROOT_URLCONF = config.urls`, `WSGI_APPLICATION = config.wsgi.application`
- [x] PostgreSQL connection through django-environ (`DB_*` variables)
- [x] `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` read from the environment
- [x] `INSTALLED_APPS` contains DRF and all six apps (AppConfig names `apps.<app>`)
- [x] `AUTH_USER_MODEL = "accounts.User"`
- [x] `.env` ignored by Git (`git check-ignore .env`)
- [x] `.env.example` with placeholder values
- [x] `requirements.txt` matches the installed packages (no new dependencies)
- [x] README documents local setup, PostgreSQL, Docker Compose and the health check

### Task 7 - Custom User model

- [x] `User(AbstractUser)` with `username = None`, unique `email`, `USERNAME_FIELD = "email"`
- [x] `UserManager` with `create_user()` / `create_superuser()`
- [x] Passwords hashed by Django (PBKDF2-SHA256, confirmed in PostgreSQL)
- [x] Built-in auth and permission fields kept (`is_staff`, `is_superuser`, `groups`, ...)
- [x] Emails normalised to lower case; login is case-insensitive
- [x] Admin registration adapted to email login (list, add, change pages)
- [x] Single User model for admins, agents and customers (roles come with Membership in Module 02)
- [x] Migration safety: `deskflow_db` was empty before migrating (no default-User migrations)
- [x] `accounts/0001_initial` created and all migrations applied to PostgreSQL
- [x] `makemigrations --check` reports no pending changes

### Task 8 - Docker & Docker Compose

- [x] `Dockerfile`: `python:3.13-slim-trixie`, non-root user, port 8000
- [x] `.dockerignore` keeps `.env`, virtual environments, `.git` and `db.sqlite3` out of the image
- [x] `docker compose config` validates
- [x] Image builds (`deskflow-web:dev`) and contains no secrets
- [x] `web` connects to host PostgreSQL via `host.docker.internal` (no PostgreSQL container)
- [x] `redis` service healthy (`redis-cli ping`)
- [x] Both services report `healthy` in `docker compose ps`
- [x] Source code bind-mounted into the container
- [x] Native development still uses `DB_HOST=127.0.0.1` (unchanged)

### Task 9 - Health-check API

- [x] `GET /api/health/` is public (no authentication, permission or throttling)
- [x] Runs `SELECT 1` against PostgreSQL
- [x] `200 {"status": "healthy", "database": "connected"}` against real PostgreSQL
- [x] `503 {"status": "unhealthy", "database": "disconnected"}` during a simulated outage
- [x] No credentials, hosts or tracebacks in responses (details go to the server log only)
- [x] Stays public when JWT/`IsAuthenticated` become project defaults (tested)

### Automated tests

- [x] 20 tests (accounts + health check) pass
- [ ] Test suite run against **PostgreSQL**: blocked because `deskflow_user`
      lacks `CREATEDB`. Verified with an in-memory SQLite override instead.
      Fix: `ALTER ROLE deskflow_user CREATEDB;` (run as `postgres`).

### Housekeeping (manual)

- [ ] Grant `CREATEDB` to `deskflow_user` so `python manage.py test` runs on PostgreSQL
- [ ] Delete the unused `db.sqlite3` (left over from the original `startproject`; git-ignored)
- [ ] Commit the Module 01 work (nothing has been committed or pushed yet)

---

## Module 02 - Organisations, Memberships & Authentication

- [ ] Not started
