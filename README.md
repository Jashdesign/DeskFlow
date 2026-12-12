# DeskFlow

DeskFlow is a **multi-tenant customer support SaaS** built with Django and
Django REST Framework. Organisations will be able to manage support tickets,
agents, customers, notifications, automation rules and reports from a single
REST API.

> **Status:** Module 01 (project setup & configuration) is complete.
> See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).

---

## Technology stack

| Layer | Technology |
|---|---|
| Language | Python 3.13 |
| Web framework | Django 5.2 |
| API | Django REST Framework 3.18 |
| Database | PostgreSQL (driver: psycopg 3) |
| Configuration | django-environ (`.env` file) |
| Containers | Docker + Docker Compose |
| Cache / broker (reserved) | Redis 7, for Celery in a later module |

## Project structure

```
DeskFlow/
├── apps/
│   ├── accounts/        # Custom User model (email login)
│   ├── organizations/   # Tenants & memberships   (Module 02)
│   ├── tickets/         # Support tickets         (later module)
│   ├── notifications/   # Notifications           (later module)
│   ├── automation/      # Automation rules        (later module)
│   └── reporting/       # Reports & analytics     (later module)
├── config/
│   ├── settings.py      # Settings, read from environment variables
│   ├── urls.py          # Root URL configuration
│   ├── views.py         # Project-level views (health check)
│   ├── tests.py         # Health-check tests
│   ├── wsgi.py / asgi.py
├── docs/
│   └── IMPLEMENTATION_STATUS.md
├── .env.example         # Template for your local .env
├── Dockerfile
├── docker-compose.yml
├── manage.py
└── requirements.txt
```

---

## Local setup (Windows)

The commands below use **PowerShell**. macOS/Linux equivalents are noted where
they differ.

### 1. Prerequisites

- Python 3.13
- PostgreSQL (running locally on port 5432)
- Git
- *(optional)* Docker Desktop, for the Docker Compose workflow

### 2. Clone the repository

```powershell
git clone https://github.com/<your-username>/DeskFlow.git
cd DeskFlow
```

### 3. Create and activate a virtual environment

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

macOS/Linux: `python3 -m venv venv` then `source venv/bin/activate`.

If PowerShell refuses to run the activation script, allow local scripts for
your user once:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Your prompt now starts with `(venv)`. Run `deactivate` to leave the
environment.

### 4. Install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 5. Configure environment variables

```powershell
copy .env.example .env
```

Then open `.env` and fill in real values:

| Variable | Description | Example |
|---|---|---|
| `DB_NAME` | PostgreSQL database name | `deskflow_db` |
| `DB_USER` | PostgreSQL user | `deskflow_user` |
| `DB_PASSWORD` | That user's password | *(secret)* |
| `DB_HOST` | Database host for native development | `127.0.0.1` |
| `DB_PORT` | Database port | `5432` |
| `SECRET_KEY` | Django secret key, long and random | *(secret)* |
| `DEBUG` | `True` for development, `False` in production | `True` |
| `ALLOWED_HOSTS` | Comma-separated host names (optional) | `localhost,127.0.0.1` |
| `DOCKER_DB_HOST` | *(Docker only, optional)* how the container reaches PostgreSQL | `host.docker.internal` |

Generate a secret key with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

`.env` is listed in `.gitignore` and must never be committed. Only
`.env.example` (placeholders) belongs in Git.

### 6. Create the PostgreSQL database

Open **SQL Shell (psql)** or pgAdmin as the `postgres` superuser and run
(use your own password):

```sql
CREATE ROLE deskflow_user WITH LOGIN PASSWORD 'your-password';
CREATE DATABASE deskflow_db OWNER deskflow_user;

-- Optional, but required to run the test suite (Django creates a
-- temporary test_deskflow_db database):
ALTER ROLE deskflow_user CREATEDB;
```

### 7. Apply migrations and create an admin user

```powershell
python manage.py migrate
python manage.py createsuperuser
```

`createsuperuser` asks for an **email address** (there is no username) and a
password.

### 8. Run the development server

```powershell
python manage.py runserver
```

- API health check: <http://127.0.0.1:8000/api/health/>
- Django admin: <http://127.0.0.1:8000/admin/>

### 9. Run the tests

```powershell
python manage.py test
```

The PostgreSQL user needs the `CREATEDB` privilege (see step 6). Without it,
Django stops with `permission denied to create database`.

---

## Custom User model

DeskFlow uses one custom user model, `accounts.User`
(`AUTH_USER_MODEL = "accounts.User"`):

- extends Django's `AbstractUser`, so passwords are hashed with Django's
  password hashers (PBKDF2-SHA256 by default) and all built-in permission
  fields (`is_staff`, `is_superuser`, `groups`, `user_permissions`, ...)
  are kept;
- the `username` field is removed and **email is the unique login
  identifier**;
- emails are stored in lower case, so `Jane@Example.com` and
  `jane@example.com` are the same account, and login ignores letter case;
- `UserManager` provides `create_user()` and `create_superuser()`.

Admins, agents and customers all use this **same** model. Organisation
roles will be stored on a Membership model in Module 02.

---

## Health-check endpoint

```
GET /api/health/
```

- Public: no authentication required (it will stay public after JWT is
  added).
- Runs `SELECT 1` against PostgreSQL.
- Always returns JSON and never exposes error details. Failures are written
  to the server log only.

| Situation | HTTP status | Body |
|---|---|---|
| Django and database OK | `200 OK` | `{"status": "healthy", "database": "connected"}` |
| Database unreachable | `503 Service Unavailable` | `{"status": "unhealthy", "database": "disconnected"}` |

```powershell
curl.exe http://127.0.0.1:8000/api/health/
```

---

## Running with Docker Compose

`docker-compose.yml` defines two services:

| Service | Image | Port | Purpose |
|---|---|---|---|
| `web` | built from `Dockerfile` (Python 3.13 slim) | `8000` | Django development server |
| `redis` | `redis:7-alpine` | `127.0.0.1:6379` | Reserved for Celery (later module) |

**PostgreSQL is not containerised.** The `web` container uses the PostgreSQL
server already running on your machine, so native and Docker development
share one database.

### How the database connection works

- `web` loads your `.env` file, then overrides **one** value:
  `DB_HOST=host.docker.internal`. Inside a container `127.0.0.1` means the
  container itself, and `host.docker.internal` means your computer.
- Your `.env` keeps `DB_HOST=127.0.0.1`, so `python manage.py runserver`
  outside Docker keeps working unchanged.
- To use a different host, set `DOCKER_DB_HOST` in `.env` or in your shell.

### Host PostgreSQL requirements

The container connects to your PostgreSQL server over TCP from Docker's
network. PostgreSQL must allow this. DeskFlow does **not** change these
settings for you:

1. **`listen_addresses`** in `postgresql.conf` must include an address the
   container can reach. The Windows installer's default `*` is fine.
2. **`pg_hba.conf`** must allow `deskflow_user` to connect to `deskflow_db`
   from the address the connection arrives from.
   - **Docker Desktop on Windows (WSL 2):** connections to
     `host.docker.internal` are relayed through the Windows host, so
     PostgreSQL sees them coming from **`127.0.0.1`**. The installer's default
     rule `host all all 127.0.0.1/32 scram-sha-256` already covers this, and
     no changes are needed. (Verified for this project with Docker Desktop
     28.1 and PostgreSQL 19.)
   - **Docker Engine on Linux:** connections arrive from the Docker bridge
     network (for example `172.17.0.0/16`). You would need to add a matching
     `host deskflow_db deskflow_user <subnet> scram-sha-256` line and make
     PostgreSQL listen on the bridge address.
3. **Firewall:** with Docker Desktop on Windows, traffic stays on the host
   loopback and Windows Firewall isn't involved. On Linux, allow port 5432
   from the Docker bridge network.

If the database can't be reached, the `web` container exits at startup with
`django.db.utils.OperationalError` (Django's `runserver` checks migrations
on startup). Run `docker compose logs web` to see the reason.

### Commands

```powershell
# Build the image and start web + redis in the background
docker compose up --build -d

# Status, including health
docker compose ps

# Follow the Django logs
docker compose logs -f web

# Run management commands inside the container
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py test

# Stop and remove the containers (the Redis volume is kept)
docker compose down
```

Your source code is bind-mounted into the container, so code changes reload
automatically, just like native `runserver`.

> Native `runserver` and the Docker `web` service both use port 8000. Run
> only one of them at a time, or change the published port in
> `docker-compose.yml` (for example `"8001:8000"`).

### What is kept out of the image

`.dockerignore` excludes `.env`, virtual environments, `.git`, caches and
`db.sqlite3`. Configuration reaches the container at runtime through
`env_file`, never through the image.
