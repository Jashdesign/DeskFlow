# DeskFlow

DeskFlow is a **multi-tenant customer support SaaS** built with Django and
Django REST Framework, with a React frontend in `frontend/`. Organisations
manage support tickets, agents, customers, notifications and automation rules
through a single REST API; reports come in a later module.

> **Status:** Modules 01 (project setup), 02 (authentication & organisation
> management), 03 (customer onboarding & ticket management) and 04
> (notifications & automation) are complete: JWT authentication, company
> registration, rate limiting, tenant identification, role-based permissions,
> employees and invitations, ticket categories, the staff ticket queue, the
> customer portal, visitor ticket requests with email confirmation, comments,
> internal notes, attachments, ticket history, in-app and email
> notifications, category-based assignment, SLA tracking and escalation,
> customer reminders and automatic closing, run in the background by Celery.
> Module 05 adds the [frontend](#frontend-react): the public website with
> company registration, the staff app and the customer portals. Module 06 adds
> [platform administration](#platform-administration--plans): plans with
> limits, organisation subscriptions, quotas enforced by the API, an audit log
> and the platform admin UI.
> See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).

---

## Technology stack

| Layer | Technology |
|---|---|
| Language | Python 3.13 |
| Web framework | Django 5.2 |
| API | Django REST Framework 3.18 |
| Authentication | JWT via djangorestframework-simplejwt 5.5 |
| API documentation | OpenAPI 3 via drf-spectacular (Swagger UI) |
| Database | PostgreSQL (driver: psycopg 3) |
| Configuration | django-environ (`.env` file) |
| Containers | Docker + Docker Compose |
| Background tasks | Celery 5.7 (worker + Beat scheduler) |
| Cache & broker | Redis 7: API rate-limit counters (database 1), Celery broker (database 0) |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, React Router 7, TanStack Query 5 (see [Frontend](#frontend-react)) |

## Project structure

```
DeskFlow/
├── apps/
│   ├── accounts/        # User model + authentication API
│   │   ├── models.py, managers.py   # Custom User (email login)
│   │   ├── serializers.py           # Validation & representation
│   │   ├── services.py              # Password reset, token revocation
│   │   ├── emails.py                # Email composition (backend-agnostic)
│   │   ├── views.py, urls.py        # Class-based API views, /api/v1/auth/
│   │   ├── templates/accounts/emails/
│   │   └── tests/                   # Model, JWT, reset, current-user, throttling tests
│   ├── organizations/   # Organisations, memberships, registration, employees, invitations
│   │   ├── models.py                # Organization, Membership, Invitation
│   │   ├── mixins.py                # Tenant identification + organisation-scoped querysets
│   │   ├── permissions.py           # IsOrganizationMember / Staff / Admin / Agent / Customer
│   │   ├── serializers.py           # Input validation & output
│   │   ├── services.py              # Registration, verification, roles, invitations
│   │   ├── emails.py                # Verification and invitation emails
│   │   ├── views.py, urls.py        # /api/v1/organizations/..., /api/v1/invitations/accept/
│   │   ├── templates/organizations/emails/
│   │   └── tests/                   # Models, registration, tenant context, permissions,
│   │                                # employees, invitations, invitation acceptance
│   ├── tickets/         # Categories, tickets, comments, attachments, history, visitor requests
│   │   ├── models.py                # Category, Ticket, TicketComment, TicketAttachment,
│   │   │                            # TicketHistory, TicketSubmission
│   │   ├── services.py              # Numbering, creation, updates, comments, files, onboarding
│   │   ├── validators.py            # Attachment type and content checks
│   │   ├── serializers.py           # Staff and customer representations, input validation
│   │   ├── emails.py                # Request-confirmation email
│   │   ├── views.py, urls.py        # /api/v1/organizations/<slug>/..., /api/v1/public/<slug>/...
│   │   ├── templates/tickets/emails/
│   │   └── tests/                   # Models, numbering, categories, staff/customer tickets,
│   │                                # onboarding, attachments, PostgreSQL concurrency
│   ├── notifications/   # In-app notifications, preferences, email outbox
│   │   ├── models.py                # Notification, NotificationPreference, EmailDelivery
│   │   ├── services.py              # Who is notified of which event; email delivery and retries
│   │   ├── tasks.py                 # Celery tasks: send one email, process the outbox
│   │   ├── serializers.py, views.py, urls.py, admin.py
│   │   ├── templates/notifications/emails/
│   │   └── tests/                   # Events, API, delivery and retries, PostgreSQL concurrency
│   ├── automation/      # Automation settings, assignment rules, SLA tracking
│   │   ├── models.py                # OrganizationAutomationSettings, CategoryAssignmentRule, TicketSLA
│   │   ├── services.py              # Assignment and timers, run inside ticket operations
│   │   ├── processing.py            # Scheduled work: SLA breaches, reminders, auto-close
│   │   ├── tasks.py                 # Celery task run every minute by Beat
│   │   ├── serializers.py, views.py, urls.py
│   │   └── tests/                   # API, assignment, SLA, reminders and auto-close, concurrency
│   ├── platform_admin/  # DeskFlow's own administration: plans, subscriptions, quotas, audit log
│   │   ├── models.py                # Plan, OrganizationSubscription, PlatformAuditLog
│   │   ├── access.py                # Plan limits, feature switches and the read-only policy
│   │   ├── permissions.py           # IsPlatformAdmin, SubscriptionAllowsChanges
│   │   ├── services.py              # Audited changes to organisations, plans and subscriptions
│   │   ├── serializers.py, views.py, urls.py   # /api/v1/platform/..., tenant subscription and usage
│   │   └── tests/                   # Security, organisations, plans, subscriptions, quotas,
│   │                                # audit log, PostgreSQL concurrency
│   └── reporting/       # Reports & analytics     (later module)
├── config/
│   ├── settings.py      # Settings, read from environment variables
│   ├── celery.py        # Celery application
│   ├── test_runner.py   # Runs Celery tasks in-process during tests
│   ├── urls.py          # Root URL configuration
│   ├── views.py         # Project-level views (health check)
│   ├── tests.py         # Health-check, API-docs, Redis and Celery configuration tests
│   ├── wsgi.py / asgi.py
├── docs/
│   └── IMPLEMENTATION_STATUS.md
├── frontend/            # React single-page app (website, staff app, customer portals)
│   ├── src/
│   │   ├── api/                     # Typed API client: tokens, refresh, errors, one module per area
│   │   ├── auth/                    # Session state, sign-in form
│   │   ├── config/                  # Environment, site resolution (host or path)
│   │   ├── components/              # UI kit, layouts, ticket and notification components
│   │   ├── public/, account/        # Website, registration, email-link pages
│   │   ├── staff/                   # Staff app pages
│   │   ├── portal/                  # Customer portal pages
│   │   ├── platform/                # Platform administration pages
│   │   ├── test/                    # Test setup, MSW server, fixtures
│   │   ├── routes.tsx, main.tsx
│   ├── .env.example                 # VITE_API_BASE_URL, VITE_ROOT_DOMAIN
│   ├── Dockerfile, nginx.conf.template
│   └── package.json, package-lock.json, vite.config.ts, eslint.config.js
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
- Redis 7 on `127.0.0.1:6379`, for rate limiting and Celery. The easiest
  way is Docker Desktop with `docker compose up -d redis` (see
  [Rate limiting](#rate-limiting) and
  [Background tasks](#background-tasks-celery))
- Git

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
| `JWT_SIGNING_KEY` | Signs JWTs; long, random, **different from `SECRET_KEY`** | *(secret)* |
| `EMAIL_BACKEND` | *(optional)* Django email backend; defaults to the console | `django.core.mail.backends.console.EmailBackend` |
| `DEFAULT_FROM_EMAIL` | *(optional)* sender address | `DeskFlow <no-reply@deskflow.local>` |
| `FRONTEND_URL` | *(optional)* frontend origin used in password-reset, email-verification, invitation and staff ticket links; defaults to the Vite dev server | `http://localhost:5173` |
| `ORGANIZATION_PORTAL_URL` | *(optional)* portal URL pattern; `{slug}` is replaced with the organisation's slug; defaults to the local frontend's `/portal/{slug}` | `https://{slug}.your-domain.com` |
| `REDIS_CACHE_URL` | *(optional)* Redis cache for rate-limit counters | `redis://127.0.0.1:6379/1` |
| `CELERY_BROKER_URL` | *(optional)* Redis database for Celery's task queue; must differ from the cache's | `redis://127.0.0.1:6379/0` |
| `NUM_PROXIES` | *(optional)* trusted reverse proxies in front of Django; `0` ignores `X-Forwarded-For` | `0` |
| `DOCKER_DB_HOST` | *(Docker only, optional)* how the container reaches PostgreSQL | `host.docker.internal` |

Generate `SECRET_KEY` and `JWT_SIGNING_KEY` (run it twice) with:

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
```

The test suite uses its own database, `test_deskflow_db`. You can either give
`deskflow_user` the `CREATEDB` privilege or create that database yourself;
`deskflow_user` doesn't need `CREATEDB` for the second option. Step 9
explains both.

### 7. Apply migrations and create an admin user

```powershell
python manage.py migrate
python manage.py createsuperuser
```

`createsuperuser` asks for an **email address** (there is no username) and a
password. An active superuser is also a **Platform Admin**: it can sign in to
[platform administration](#platform-administration--plans) (`/platform/`
locally). Create platform accounts only this way or in the Django admin; no
API can grant them.

### 8. Run the development server

```powershell
docker compose up -d redis   # rate-limit cache, if it isn't running yet
python manage.py runserver
```

- API health check: <http://127.0.0.1:8000/api/health/>
- API documentation (Swagger UI): <http://127.0.0.1:8000/api/docs/>
- Django admin: <http://127.0.0.1:8000/admin/>
- Web app: start it as described in [Frontend](#frontend-react), then open <http://localhost:5173/>

Emails and automation run in Celery, which needs Redis
(`docker compose up -d redis`) and two more terminals with the virtual
environment active:

```powershell
# Sends notification emails (--pool=solo: Celery's default pool doesn't run on Windows)
celery -A config worker --loglevel=info --pool=solo

# Queues the email outbox and the automation every minute; run only one
celery -A config beat --loglevel=info
```

Without them the API still works: notifications are stored and shown in the
app, and emails wait in the outbox until a worker runs. See
[Background tasks (Celery)](#background-tasks-celery).

### 9. Run the tests

Django runs the tests in a separate database, `test_deskflow_db`. It never
writes to `deskflow_db`. Choose one of these setups:

- **`CREATEDB` for `deskflow_user`:** as `postgres`, run
  `ALTER ROLE deskflow_user CREATEDB;` once. Django then creates and drops
  `test_deskflow_db` on every run:

  ```powershell
  python manage.py test
  ```

- **No extra privilege:** as `postgres`, run
  `CREATE DATABASE test_deskflow_db OWNER deskflow_user;` once. Then always
  run the tests with `--keepdb`, which reuses the database instead of
  creating it:

  ```powershell
  python manage.py test --keepdb --noinput
  ```

  With `--keepdb`, Django applies new migrations to the kept database
  automatically. To remove it, run `DROP DATABASE test_deskflow_db;` as
  `postgres`. Create it again before the next test run.

Without either setup, Django stops with `permission denied to create database`.

The `test_postgresql_concurrency.py` modules in `apps/organizations`,
`apps/tickets`, `apps/notifications`, `apps/automation` and
`apps/platform_admin` check row locks, `SKIP LOCKED`, constraints and
rollbacks with real concurrent transactions (separate threads, each with its
own connection). They run only on PostgreSQL and are skipped elsewhere, so
run the suite on PostgreSQL before merging.

To run one app's tests, name it, for example the platform administration
tests:

```powershell
python manage.py test apps.platform_admin --keepdb --noinput
```

The test runner (`config/test_runner.py`) runs Celery tasks in-process, so
tests never publish to Redis or reach a running worker, and emails go to
Django's test outbox. No real email is sent.

Attachment tests write files to a temporary folder per test, removed
afterwards; they never touch `media/`.

API tests count rate limits in local memory, so they don't depend on Redis or
touch its data. One test (`config.tests.RedisCacheTests`) checks the real
Redis connection and needs Redis running.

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

Admins, agents and customers all use this **same** model. What a user may do
inside an organisation is decided by their Membership (below).

---

## Organisations & memberships

`apps/organizations/models.py`:

```
User 1 ──< Membership >── 1 Organization ──< Invitation
            role: ADMIN | AGENT | CUSTOMER     role: ADMIN | AGENT
```

- **Organization:** a tenant (company). Its `slug` is generated from the name
  on creation (`ABC Technologies` → `abc-technologies`, then
  `abc-technologies-2` for a duplicate). Names that produce no ASCII
  characters fall back to `organization`. The slug is unique in the
  database and **does not change when the organisation is renamed**.
- **Membership:** links a user to an organisation with a role. A user can
  belong to several organisations with a different role in each. The
  database enforces one membership per user and organisation, and only the
  three valid roles.
- **Invitation:** an emailed invitation to join an organisation as an
  employee (`ADMIN` or `AGENT` only). See [Employee invitations](#employee-invitations).
- **Platform administration** uses `User.is_staff` / `is_superuser`.
  There is no `SUPER_ADMIN` membership role.

Two registrations with the same name at the same moment can pick the same
slug. The unique constraint rejects the second one, and the company
registration service retries it with a fresh slug (see below).

Each organisation's portal URL is built from `ORGANIZATION_PORTAL_URL` by
replacing `{slug}` (default `http://localhost:5173/portal/{slug}`, the local
frontend), so no production domain is hard-coded.

A few slugs are never generated because they would clash with fixed routes
or platform host names: `admin`, `api`, `app`, `register`, `verify-email`,
`www` (`RESERVED_SLUGS`). A company called "App" gets `app-2`.

---

## Company registration API

Both endpoints live under `/api/v1/organizations/` and are public (no JWT).

| Method & path | Purpose | Success |
|---|---|---|
| `POST register/` | Create an organisation and its Company Admin | 201 |
| `POST verify-email/` | `{token}` → activates the Company Admin | 200 |

### Registration

Request fields: `company_name`, `company_email`, `contact_number` *(optional)*,
`website` *(optional)*, `admin_first_name`, `admin_last_name`, `admin_email`,
`password`, `confirm_password`.

In **one database transaction**, `services.register_company()` creates:

1. the `Organization` (slug generated from the name),
2. the Company Admin `User`, **inactive** until the email is verified, with
   no `is_staff` / `is_superuser` rights,
3. a `Membership` with role `ADMIN`.

If any step fails, nothing is saved. The verification email is sent only after
the transaction commits. If sending fails, the registration is kept and the
error is logged.

Validation:

- Emails are lower-cased; the password must match `confirm_password` and
  pass Django's password validators.
- `contact_number` accepts 7 to 15 digits with an optional leading `+`.
  Spaces, dots, dashes and brackets are allowed and stripped before saving.
- An `admin_email` that already belongs to any account is rejected with a
  generic message that doesn't reveal anything about that account. Company
  names don't have to be unique: a second "Acme" gets the slug `acme-2`.
- If a concurrent registration takes the generated slug first, the whole
  transaction is retried with a new slug (up to 3 attempts).

The response contains the organisation (`name`, `slug`, `email`,
`portal_url`) and the admin's `email` with `verification_required: true`.
It never contains the password, its hash or the verification token.

### Email verification

The email links to `<FRONTEND_URL>/verify-email/<token>/`. The frontend posts
the token to `verify-email/`. After that the admin logs in through
`/api/v1/auth/login/`. Verification doesn't log them in.

- The token is signed with `SECRET_KEY` through Django's `signing` module
  (with a salt specific to email verification), so it can't be forged or
  altered. No database table is needed. In development, the link is printed
  to the `runserver` terminal like other emails.
- It expires after **24 hours** (`EMAIL_VERIFICATION_TIMEOUT`).
- It works only for an inactive user who has never logged in. That makes it
  single-use, and an old link can't reactivate an admin who was deactivated
  later.

---

## Organisation context (tenant identification)

All organisations share one backend and one database, so every
tenant-specific request has to say which organisation it is for. DeskFlow
reads this from the **URL**, never from a client-supplied ID in the query
string or request body.

| Portal | Production (planned) | API route (now) |
|---|---|---|
| Customer portal | `abc-technologies.deskflow.com` | `/api/v1/public/<organization_slug>/...` |
| Staff portal | `app.deskflow.com` | `/api/v1/organizations/<organization_slug>/...` |

Employee management, invitations, staff tickets, notifications and
automation use the staff route shape; the customer portal uses the public
one.

Two lookups let the frontend show the right pages:

| Method & path | Auth | Returns |
|---|---|---|
| `GET organizations/<slug>/membership/` | JWT, any active member | the caller's own membership: `{id, role, organization: {name, slug}}`; `403` for anyone else |
| `GET public/<slug>/organization/` | none | `{name, slug}` of an active organisation, for the portal header; `404` otherwise |

The login response carries no organisation data, so the staff app asks for a
workspace (the organisation slug) and checks the membership with the first
endpoint. Either answer only decides what the frontend shows: every other
endpoint still checks the membership itself.

### How it works

`apps/organizations/mixins.py` provides `OrganizationContextMixin` for DRF
class-based views:

1. The URL captures the slug: `<slug:organization_slug>`. Malformed values
   don't match the route and get a 404 without touching the database.
2. Before authentication and permission checks, the mixin loads the
   organisation with one query: `Organization.objects.get(slug=..., is_active=True)`.
3. It stores the result as `request.organization` and `self.organization`.
   Serializers reach it through `self.context["request"].organization`, which
   generic views pass in automatically. Services should receive it as an
   argument.
4. Unknown **and** inactive organisations get the same response, so it
   doesn't reveal whether a deactivated organisation exists:
   `404 {"detail": "Organization not found."}`.

The mixin must come **before** the DRF view class, and the URL must name the
slug `organization_slug`. Tenant views normally use `OrganizationScopedMixin`
(which includes it) together with a permission class; see
[Organisation-level data isolation](#organisation-level-data-isolation).

### Identification is not authorisation

Knowing a slug grants nothing. Slugs are public: they appear in portal URLs.
The mixin answers only "which organisation is this request about?". It
doesn't authenticate anyone or check memberships. JWT authentication and
permission classes still run as usual: an anonymous request to a staff route
gets `401`. Every tenant-specific view must also:

- check that the user has an active `Membership` in `request.organization`,
  with the right role, using the [permission classes](#roles--permissions);
- filter its queryset by `self.organization`, so one organisation's data
  never appears in another's.

Platform Super Admins (`is_superuser`) are not organisation members, and
this mechanism doesn't change that.

### Adding subdomains later

The slug source is isolated in `get_organization_slug()`. To serve
`abc-technologies.deskflow.com`:

1. Add a setting for the base domain (e.g. `TENANT_BASE_DOMAIN`) and the host
   names in `ALLOWED_HOSTS`. Don't hard-code the domain.
2. Override `get_organization_slug()` to take the first label of
   `request.get_host()` when the host ends with that base domain.
3. Keep the path-based routes for local development.

Custom domains such as `support.abc.com` would need a domain-to-organisation
mapping, such as a model holding verified domains. They're out of scope for
now.

---

## Roles & permissions

| User type | Stored as | Can do |
|---|---|---|
| Platform Admin | Active `User.is_superuser` | Django admin and platform administration (`/api/v1/platform/`). **No** tenant API access unless they also hold a membership |
| Company Admin | Membership `ADMIN` | Everything an agent can, plus employees, invitations and ticket categories |
| Support Agent | Membership `AGENT` | Ticket queue: view, assign, update, reply, internal notes, history; read the employee list. No employee management, invitations or category changes |
| Customer | Membership `CUSTOMER` | Customer portal: their own tickets only. Never staff endpoints |

A user can hold a different role in each organisation. A role in one
organisation grants nothing in another.

`apps/organizations/permissions.py` provides DRF permission classes for
views that use the organisation context:

| Permission | Allows active members with role |
|---|---|
| `IsOrganizationMember` | any |
| `IsOrganizationStaff` | `ADMIN`, `AGENT` |
| `IsOrganizationAdmin` | `ADMIN` |
| `IsOrganizationAgent` | `AGENT` only (use `IsOrganizationStaff` to include admins) |
| `IsOrganizationCustomer` | `CUSTOMER` |

Each one:

- requires an authenticated user (anonymous → `401`);
- requires an **active** membership in `request.organization`. Inactive
  memberships, other organisations' members and platform staff without a
  membership get `403 {"detail": "You are not an active member of this organization."}`;
  a wrong role gets DRF's standard `403`;
- looks the membership up **once per request** and caches it as
  `request.membership`, so several permission classes, and the view
  itself, share one query;
- checks at object level that the object's `organization_id` is the current
  organisation. Scoped querysets already guarantee this; the check is a
  safety net for a view that forgets to scope.

`is_staff` / `is_superuser` are never consulted, so platform administration
stays separate from tenant administration. Platform endpoints have their own
permission, `IsPlatformAdmin` (`apps/platform_admin/permissions.py`): active
superusers only; `is_staff` alone is not enough.

---

## Organisation-level data isolation

All organisations share one database, so **every tenant query must be
filtered by the organisation of the request**. Object-level permissions alone
are not enough: a list endpoint that doesn't filter its queryset would leak
other organisations' rows.

`OrganizationScopedMixin` (`apps/organizations/mixins.py`) extends
`OrganizationContextMixin`. Its `get_queryset()` always adds
`.filter(organization=self.organization)` to the view's `queryset`, for list
and detail endpoints alike. An ID that belongs to another organisation
therefore gets `404`, as if it didn't exist. Overrides must build on
`super().get_queryset()`.

```python
# apps/tickets/views.py (simplified)
class StaffTicketViewSet(OrganizationScopedMixin, ListModelMixin, RetrieveModelMixin, GenericViewSet):
    queryset = Ticket.objects.all()          # filtered by organization=request.organization
    permission_classes = [IsOrganizationStaff]

class CategoryViewSet(OrganizationScopedMixin, ...):
    def perform_create(self, serializer):
        # The organisation comes from the URL, never from the request body.
        serializer.save(organization=self.organization)
```

Rules for future modules:

- Tenant models get an `organization` foreign key, and their views set
  `queryset` and use `OrganizationScopedMixin`.
- Never accept `organization` / `organization_id` from the request body or
  query string. Set it from `self.organization`.
- When a request names another record (an assignee, a related ticket),
  validate that it belongs to the same organisation, e.g. an assignee must
  have an active `ADMIN`/`AGENT` membership in `request.organization`.
- **Customer-owned records** need a second filter: a customer sees only
  their own rows. The customer portal filters by
  `customer=request.membership` (the customer's membership in this
  organisation), so another customer's ticket number gets `404`.
  Organisation scoping alone would show a customer every other customer's
  tickets.

---

## Employee management API

Base path `/api/v1/organizations/<organization_slug>/members/`. Listing and
viewing employees is open to Company Admins and Support Agents
(`IsOrganizationStaff`), so agents can choose ticket assignees. Role
changes, deactivation, reactivation and invitations stay Company Admin only
(`IsOrganizationAdmin`). Customers get `403`.

| Method & path | Purpose |
|---|---|
| `GET members/` | List employees (paginated) |
| `GET members/<membership_id>/` | One employee |
| `PATCH members/<membership_id>/role/` | `{"role": "ADMIN" \| "AGENT"}` |
| `POST members/<membership_id>/deactivate/` | Remove their access to this organisation |
| `POST members/<membership_id>/reactivate/` | Restore it, with their previous role |

- "Employees" are memberships with role `ADMIN` or `AGENT`, active or not.
  **Customers are never listed** and their membership IDs get `404` here, so
  they can't be given staff roles through this API.
- Filters: `?role=ADMIN|AGENT`, `?is_active=true|false`, and
  `?search=` over first name, last name and email (every word must match).
  Invalid filter values get `400`.
- Lists are paginated: `?page=2`, 20 per page, response
  `{"count", "next", "previous", "results"}`. This is the project-wide
  default (`PAGE_SIZE` in `REST_FRAMEWORK`).
- **Deactivation affects one membership only.** The user's account stays
  active and their memberships in other organisations are untouched. They
  lose access to this organisation on their next request.
- **Last admin rule:** the organisation's last active Company Admin (active
  membership and active user account) can't be demoted or deactivated:
  `400 {"non_field_errors": ["An organization must keep at least one active Company Admin."]}`.
  These changes lock the organisation row, so two admins demoting each other
  at the same moment can't both succeed.

---

## Employee invitations

### Sending

`POST /api/v1/organizations/<organization_slug>/invitations/` (Company Admins)
with `{"email": ..., "role": "ADMIN" | "AGENT"}`:

- `CUSTOMER` (or any other role) is rejected. Customers are never created
  through invitations.
- The email is lower-cased. It is rejected if it already belongs to a member
  of the organisation (any role, active or not; reactivate deactivated
  employees instead) or has a pending invitation there.
- An email with a DeskFlow account elsewhere can be invited. Nothing changes
  for that account until the invitation is accepted.
- The invitation stores the organisation, role, inviting admin, status and
  expiry (72 hours, `INVITATION_TIMEOUT`). The email, sent after the
  transaction commits, links to `<FRONTEND_URL>/accept-invitation/<token>/`.
- **Token handling:** 32 random bytes from `secrets`. Only its SHA-256
  digest is stored, and the raw token appears only in the email: never in
  API responses, logs or the Django admin.
- A database constraint allows one `PENDING` invitation per email and
  organisation, so concurrent duplicates fail cleanly.

### Managing

| Method & path | Purpose |
|---|---|
| `GET invitations/?status=PENDING\|ACCEPTED\|EXPIRED\|REVOKED` | List, newest first (paginated) |
| `POST invitations/<invitation_id>/resend/` | New token and a fresh 72 hours. The old link stops working |
| `POST invitations/<invitation_id>/revoke/` | The link can never be used |

Pending and expired invitations can be resent or revoked; accepted and
revoked ones can't. Expiry is decided by `expires_at`. Listing an
organisation's invitations also stores `EXPIRED` on pending ones that have
run out, so status filters are accurate.

### Accepting

`POST /api/v1/invitations/accept/` (public; JWT optional). Rate-limited.

| Situation | Send | Result |
|---|---|---|
| No DeskFlow account for the invited email | `token`, `first_name`, `last_name`, `password`, `confirm_password`, **no** JWT | Active account + membership; then log in |
| Existing account | `token` with that account's JWT | Membership added; other memberships unchanged |

- Token checks: unknown, expired, revoked and already-used tokens get `400`
  on `token`. An invitation of a deactivated organisation is invalid.
- New accounts: the password must match `confirm_password` and pass Django's
  validators (including similarity to the invited email). No `is_staff` /
  `is_superuser`.
- If the invited email already has an account, an anonymous request gets
  `400` asking the person to log in. This tells only the token holder, who
  received the invitation email, that the account exists. Inactive or
  unverified accounts can't log in and are **never activated here**, so
  email verification can't be bypassed.
- A JWT for a different email gets `403`. Someone who is already a member of
  the organisation gets `400`.
- Acceptance runs in one transaction with the invitation row locked
  (`SELECT ... FOR UPDATE`). Two simultaneous acceptances of one token run
  one after the other, and the second sees `ACCEPTED`. The unique
  (user, organization) constraint is the final guard against duplicate
  memberships.

---

## Tickets & customer portal

Staff endpoints live under `/api/v1/organizations/<organization_slug>/`, the
customer portal under `/api/v1/public/<organization_slug>/`. The organisation
always comes from the slug in the URL; organisation, membership, customer,
status, priority and assignee IDs are never taken from a customer's request.
Tickets are addressed by their number, which counts 1, 2, 3, ... within each
organisation.

### Categories

| Method & path | Who |
|---|---|
| `GET organizations/<slug>/categories/` | Admins and agents (active and inactive categories, paginated) |
| `POST organizations/<slug>/categories/` | Admins |
| `PATCH organizations/<slug>/categories/<category_id>/` | Admins (rename, `is_active`) |
| `DELETE organizations/<slug>/categories/<category_id>/` | Admins; `400` if a ticket uses it (deactivate instead) |
| `GET public/<slug>/categories/` | Anyone, no authentication; active categories, `id` and `name` only, not paginated |

Names are trimmed (inner spaces collapsed) and unique per organisation,
ignoring case. A database constraint backs the check, so two simultaneous
requests can't both create "Billing" and "billing".

### Staff ticket queue

Active Company Admins and Support Agents (`IsOrganizationStaff`).

| Method & path | Purpose |
|---|---|
| `GET tickets/` | Queue, most recently active first (any change or comment is activity); paginated |
| `GET tickets/<number>/` | Ticket with customer, assignee, attachments, public replies **and internal notes** |
| `PATCH tickets/<number>/` | Change `status`, `priority`, `category`, `assigned_to` (other fields are ignored) |
| `GET/POST tickets/<number>/comments/` | List, or add a reply or internal note (`is_internal`) |
| `GET tickets/<number>/history/` | Append-only change history |
| `GET tickets/<number>/attachments/<attachment_id>/` | Download any file on the ticket |

- Filters: `?status=`, `?priority=`, `?category=<id>`,
  `?assigned_to=<membership id>`, `?unassigned=true|false`, and `?search=`
  over the subject and the customer's first name, last name and email.
  Invalid values get `400`.
- Assignees must be active `ADMIN`/`AGENT` members (with an active account)
  of the same organisation; categories must be active categories of it.
  Any staff member can assign. Deactivating an employee keeps their existing
  assignments.
- Statuses: `OPEN`, `IN_PROGRESS`, `WAITING_ON_CUSTOMER`, `RESOLVED`,
  `CLOSED`; staff can set any of them. Priorities: `LOW`, `MEDIUM` (default),
  `HIGH`, `URGENT`.

### Customer portal

| Method & path | Purpose |
|---|---|
| `POST public/<slug>/tickets/` | Open a ticket (any logged-in user; JWT required) |
| `GET public/<slug>/tickets/` | Your tickets in this organisation (optional `?status=` filter) |
| `GET public/<slug>/tickets/<number>/` | Your ticket, public replies and their files |
| `POST public/<slug>/tickets/<number>/close/` | Close it (any status except `CLOSED`) |
| `POST public/<slug>/tickets/<number>/reopen/` | `RESOLVED` → `OPEN` only |
| `GET/POST public/<slug>/tickets/<number>/comments/` | Public replies |
| `GET public/<slug>/tickets/<number>/attachments/<attachment_id>/` | Files on the ticket or on public replies |

- A user's first ticket in an organisation creates their `CUSTOMER`
  membership in the same transaction as the ticket. An existing active
  customer membership is reused. Staff members of the organisation, and
  customers whose membership was deactivated, get `403`; a deactivated
  membership is never reactivated.
- Customers see only their own tickets (others get `404`) and never see
  internal notes or their files, the assignee, the priority or the history.
  Staff email addresses aren't shown to customers.

### Ticket lifecycle

- Customer replies put `WAITING_ON_CUSTOMER` and `RESOLVED` tickets back to
  `OPEN`; `OPEN` and `IN_PROGRESS` stay as they are. Replies to `CLOSED`
  tickets get `400` ("Please create a new ticket").
- Customers can close any ticket that isn't closed and reopen `RESOLVED`
  ones. A `CLOSED` ticket can't be reopened.
- Comments can't be edited or deleted. The author is always the requester's
  membership.
- `TicketHistory` records creation and every change of status, priority,
  assignee and category with the old and new value and who made it. Values
  are text snapshots (status code, assignee email, category name), so they
  stay readable after the related rows change. Repeating a value records
  nothing.

### Ticket requests from visitors (no account yet)

1. `POST public/<slug>/ticket-submissions/` (public) with `email`,
   `first_name`, `last_name`, `subject`, `description` and optional
   `category`. The request is stored and a confirmation link is emailed:
   `<portal URL>/confirm-request/<token>/`, valid 24 hours. **No user,
   membership or ticket is created yet**, and no files are accepted. The
   answer is always `202 {"detail": "Check your email to confirm your request."}`,
   so it reveals nothing about the address. The email contains no text the
   visitor typed.
2. `POST public/<slug>/ticket-submissions/confirm/` with `token`:
   - **No account for the email:** send `password` and `confirm_password`
     and no JWT. An active account, a `CUSTOMER` membership and the ticket
     are created together; then log in.
   - **Existing account:** an anonymous request gets `400` asking the owner
     to log in. Logged in (JWT for that email), the ticket is created with
     the existing or a new customer membership. A JWT for another email gets
     `403`; staff members and deactivated customers get `403`. Inactive
     accounts can't log in and are never activated here.
   - Unknown, expired and used links get `400`.

Only a SHA-256 digest of the 256-bit token is stored; the token is never
returned or logged. Confirmation locks the request row, so a link works
once. Each email address can have at most 3 unconfirmed, unexpired requests
per organisation; further requests get the same `202` with nothing stored or
sent (the check runs under the organisation row lock, so simultaneous
requests can't exceed it). If the email gets an account during confirmation
(for example a simultaneous company registration), the confirmation fails
cleanly with "log in to confirm" instead of creating a duplicate.

### Attachments

- Up to **5 files per request, 10 MB each**, on ticket creation by a
  logged-in customer and on staff or customer comments (send
  `multipart/form-data`, field `attachments`, repeated). Never on anonymous
  requests.
- Allowed: PDF, PNG, JPG/JPEG, GIF, TXT, CSV, DOCX, XLSX. Both the extension
  and the content are checked (file signature; DOCX/XLSX must be ZIP
  packages with their expected parts; TXT/CSV must not contain NUL bytes).
  The client's MIME type, file name and path are never trusted.
- Files are stored as `media/ticket_attachments/<organization id>/<random>.<ext>`
  (`MEDIA_ROOT`, git-ignored). The cleaned original name is kept only for the
  download. There is **no public media URL**: files are served only by the
  authenticated download endpoints, as `Content-Disposition: attachment`
  with the allow-listed content type and `X-Content-Type-Options: nosniff`.
- If the database transaction fails, files already written for it are
  deleted.
- Not included: virus scanning and cloud storage. Files live on the local
  disk of the Django process, so a container without a volume for `media/`
  loses them. Production should also cap the request body size at the
  reverse proxy (Django reads an upload before the 10 MB check).

---

## Notifications

Ticket events notify the people concerned, in the app and by email. The
recipient is a membership, so someone who belongs to two organisations has
separate notifications and preferences in each.

### Who is notified

| Event | Recipients |
|---|---|
| New ticket (portal or confirmed visitor request) | The organisation's active admins; if a category rule assigned it, only the assignee |
| Ticket assigned or reassigned | The new assignee |
| Customer reply, customer closes or reopens | The assignee; the admins if there is none or the assignee is inactive |
| Staff public reply | The customer |
| Status changed by staff (resolved, closed, reopened, other) | The customer |
| SLA breached (first response or resolution) | The assignee and the admins |
| Waiting on the customer too long | The customer (reminder) |
| Closed automatically | The customer |

- Nobody is notified of their own action.
- **Internal notes notify nobody.** Notifications and emails never contain
  comment text: only the ticket number and subject, and the customer's name
  for staff. Customers aren't shown staff names or addresses.
- Inactive memberships and accounts, and members of other organisations, are
  skipped.
- Each notification has a key that is unique per recipient (database
  constraint), so a repeated or simultaneous event never notifies anyone
  twice.
- A customer reply to a resolved ticket reopens it and sends "reopened" and
  "new reply"; a reply to a ticket waiting on the customer sends "new reply".

### API

Staff use `organizations/<slug>/...` (active admins and agents), customers
`public/<slug>/...` (their active customer membership). Everyone sees only
their own membership's notifications; anything else is `404`.

| Method & path | Purpose |
|---|---|
| `GET notifications/` | Your in-app notifications, newest first, paginated (20) |
| `GET notifications/unread-count/` | `{"unread_count": 3}` |
| `POST notifications/<notification_id>/read/` | Mark one as read (repeating it changes nothing) |
| `POST notifications/read-all/` | Mark all as read; `{"updated": 3}` |
| `GET/PATCH notification-preferences/` | `in_app_enabled`, `email_enabled`; both on by default |

A notification has `id`, `event_type`, `title`, `message`, `ticket_number`,
`is_read`, `read_at` and `created_at`. Preferences apply to new
notifications. With in-app off, notifications are still recorded for the
email but not listed; with both channels off, nothing is recorded.

### Emails

- Plain text, through Django's `EMAIL_BACKEND` (the console by default).
  Subject: `<organisation name>: <title>`. The link points to
  `<FRONTEND_URL>/organizations/<slug>/tickets/<number>/` for staff and
  `<portal URL>/tickets/<number>/` (`ORGANIZATION_PORTAL_URL`) for
  customers. No domain is hard-coded.
- Each email is an `EmailDelivery` row (an outbox), saved in the same
  transaction as the ticket change and its notification, and queued to
  Celery only after that transaction commits. A rolled-back change sends
  nothing. If Redis is down, the request still succeeds (it waits about a
  second at most per event) and the outbox task sends the email later.
- Status: `PENDING` → `SENDING` → `SENT` or `FAILED`. A worker claims the
  row with `SELECT ... FOR UPDATE SKIP LOCKED`, marks it `SENDING` with a
  10-minute lease and commits, then talks to the mail server outside any
  transaction. It records the result only if the row is still its attempt.
- Failures are retried after 1, 2, 4, 8 minutes (doubling, at most 1 hour),
  up to 5 attempts. Permanent errors (refused recipient, SMTP `5xx`) fail
  at once. A recipient deactivated before sending gets nothing (`FAILED`).
- `FAILED` rows are kept with the last error. Platform staff can send them
  again from the Django admin (**Email deliveries** → "Send selected failed
  emails again").
- Delivery is **at least once**, not exactly once: if a worker dies after
  the mail server accepted an email but before recording it, the lease
  expires and the email is sent again.
- Logs contain delivery and ticket IDs only, never addresses or content.

---

## Automation

Company Admins configure automation for their organisation. All times are
calendar time in UTC: there are no business hours, weekends or holidays.

### Settings

`GET/PATCH organizations/<slug>/automation/settings/` (admins only). The
row is created with the defaults on first use; the ranges are also database
constraints.

| Field | Default | Allowed |
|---|---|---|
| `is_enabled` | `true` | Turns all automation on or off |
| `category_auto_assignment_enabled` | `true` | |
| `sla_enabled` | `true` | |
| `first_response_sla_minutes` | `1440` (24 hours) | 15 minutes to 30 days |
| `resolution_sla_minutes` | `7200` (5 days) | 15 minutes to 90 days, not shorter than first response |
| `sla_escalation_enabled` | `true` | Notify about breaches |
| `customer_reminders_enabled` | `true` | |
| `customer_waiting_reminder_minutes` | `2880` (2 days) | 60 minutes to 30 days |
| `auto_close_enabled` | `false` | |
| `auto_close_resolved_after_days` | `7` | 1 to 90 days |

### Category assignment rules

| Method & path | Purpose |
|---|---|
| `GET organizations/<slug>/automation/assignment-rules/` | List (paginated) |
| `POST organizations/<slug>/automation/assignment-rules/` | `category`, `assignee`, optional `is_active` |
| `PATCH .../assignment-rules/<rule_id>/` | Change any of them |
| `DELETE .../assignment-rules/<rule_id>/` | Delete (assigned tickets keep their assignee) |

- The category must be an active category of the organisation and the
  assignee an active admin or agent of it (the same checks as assigning a
  ticket). A category has at most one active rule; a database constraint
  rejects a simultaneous duplicate with `400`.
- A new ticket in the category, from the portal or a confirmed visitor
  request, is assigned when it is created. History records it without an
  actor, and only the assignee is notified.
- The ticket stays unassigned (and the admins get "new ticket") if the
  feature is off, the rule is inactive, or the assignee has since been
  deactivated, lost their account or is no longer an employee.
- Only new tickets are assigned: changing a ticket's category later doesn't.

### SLA tracking and escalation

Every new ticket gets a `TicketSLA` row.

- Deadlines are the creation time plus the targets, fixed when the ticket is
  created. Changing the settings affects new tickets only.
- **First response** stops at the first public staff reply. Customer
  replies and internal notes don't count. A ticket resolved or closed before
  any reply doesn't breach it.
- **Resolution** stops when the ticket is resolved or closed. Reopening
  clears that, but the deadline stays: the clock isn't restarted.
- A breach is recorded once per ticket and target. With escalation on, the
  assignee and the admins are notified. Turning SLAs or automation off, or
  deactivating the organisation, stops pending breaches.
- Tickets created before this module get a `TicketSLA` without deadlines the
  first time they change.

### Customer reminders and automatic closing

- Each time staff set `WAITING_ON_CUSTOMER`, a reminder is due after the
  configured time. It is sent once per waiting period; a customer reply
  (which reopens the ticket) or another status change cancels it.
- Automatic closing is **off by default**. When on, a ticket that stays
  `RESOLVED` for the configured days is closed, recorded in history without
  an actor, and the customer is told. Reopening, a customer reply or another
  status change cancels it. A closed ticket can't be reopened; the customer
  opens a new one.

### Scheduler

`run_due_automation` runs every minute. It finds due tickets (100 per
action and run) and handles each in its own short transaction: it locks the
ticket row with `SKIP LOCKED` (a ticket that a request is changing is left
for the next run), checks the condition again under the lock, and saves the
change that ends it together with its notifications. Running it twice, or
on two workers at once, never repeats an action.

### Known limitations

- No "SLA about to be breached" warnings; only breaches are reported.
- No business hours or holiday calendars.
- One reminder per waiting period.
- Emails are plain text and can arrive twice in rare failures (see above).
- No real-time push: the frontend polls the unread count every 60 seconds.

---

## Platform administration & plans

DeskFlow's own staff manage organisations, plans and subscriptions through
`/api/v1/platform/` and the platform UI (`/platform/` locally,
`admin.<root domain>` in production). DeskFlow takes **no payments**: plan
prices are for reference only, and there is no checkout, invoice, payment
gateway or automatic card charging. Platform Admins administer subscriptions
**by hand**: they assign plans, change them, extend trials, renew, cancel and
mark subscriptions past due or expired, and every change is audited.

### Platform Admins

- An active superuser (`User.is_superuser`), created with `createsuperuser` or
  in the Django admin. No API can grant it, and `is_staff` alone is not enough.
- Platform Admins get no tenant access: organisation endpoints still require a
  membership.

### Plans

- **Limits:** active staff members (Company Admins and Support Agents), tickets
  per calendar month (UTC) and attachment storage. Empty (`null`) means
  **unlimited**, `0` means **none**; the staff limit is at least 1.
- **Features:** attachments, automation (assignment rules, reminders,
  auto-close) and SLA tracking.
- **Default plan:** at most one (a partial unique constraint), and it must be
  active. A newly registered organisation gets it as an `ACTIVE`, unbilled
  subscription in the registration's transaction. Without a default plan, new
  organisations get no subscription. Choose it with **Make default** on the
  plan's page, or `PATCH platform/plans/<id>/` with `{"is_default": true}`;
  the previous default stops being the default in the same transaction.
- Deactivated plans can't be newly assigned; organisations already on them keep
  them. Only plans that no subscription uses can be deleted. The default plan
  can be neither deactivated nor deleted.
- Migrations create no plans, and organisations that existed before Module 06
  got no subscription.

### Subscriptions

One per organisation: `TRIAL`, `ACTIVE`, `PAST_DUE`, `CANCELLED` or `EXPIRED`,
billed `MONTHLY`, `YEARLY` or not at all (`NONE`).

| Status | Organisation can make changes |
|---|---|
| `ACTIVE` | Yes |
| `TRIAL` | Until `trial_ends_at` |
| `PAST_DUE` | Until `grace_period_ends_at` |
| `CANCELLED` at the end of the period | Until `current_period_end` |
| `CANCELLED` immediately, `EXPIRED` | No |

Access follows these dates. Lapsed trials and grace periods are also marked
`EXPIRED` the next time a platform page or the tenant subscription endpoint is
read. Renewing adds one billing cycle: a period that is still running keeps its
start and ends one cycle later; otherwise a new period starts now.

An organisation that can't make changes is **read-only**: its data stays
readable, but tickets, replies, files, categories, invitations and automation
settings can't be added or changed, and employees can't be reactivated (`403`).
Organisations without a subscription have no limits.

### Enforcement

Limits are checked in the service layer, so every endpoint that creates the
thing is covered, and under a lock on the organisation row, so simultaneous
requests can't overshoot a limit (see the PostgreSQL concurrency tests):

| Limit | Checked when |
|---|---|
| Staff members | Inviting (pending invitations count), resending, accepting an invitation, reactivating an employee |
| Tickets per month | Ticket creation by customers, visitor requests and their confirmation |
| Storage, attachments | Files on tickets and replies |
| Automation, SLA | Assignment, SLA timers, reminders and auto-close, when they run |

Refusals are `403` with a readable `detail`.

### API

| Endpoint | Purpose |
|---|---|
| `GET platform/dashboard/` | Totals, subscriptions by status, organisations per plan, recent activity |
| `GET platform/organizations/` | Search (name, slug, email), filters (status, plan, subscription status including `NONE`), ordering, 20 per page |
| `GET platform/organizations/<id>/` | Profile, subscription, member and ticket counts, usage, recent activity |
| `GET platform/organizations/<id>/members/` | Members, read-only |
| `POST platform/organizations/<id>/suspend/`, `activate/` | Idempotent. A suspended organisation is hidden from tenant endpoints (`404`); all its data is kept |
| `platform/plans/` | List, create, retrieve, `PATCH`, `DELETE` (unused plans only), `POST <id>/deactivate/` |
| `platform/subscriptions/` | List, assign, retrieve, `PATCH` (plan, billing cycle, dates, status), `POST <id>/cancel/`, `POST <id>/renew/` |
| `GET platform/audit-logs/` | Filters: action, organisation, actor, date range |
| `GET organizations/<slug>/subscription/`, `usage/` | The organisation's own plan and usage, for its Company Admins |

### Audit log

Every change a Platform Admin makes is recorded with the actor, the target and
the previous and new values (`PlatformAuditLog`); the application can't change
or delete entries. A new organisation's default subscription is recorded
without an actor; automatic expiry is not recorded. Suspend and reactivate
organisations through the platform API: the Django admin can still edit an
organisation's `is_active` without an audit entry.

### Using it locally

1. Create a Platform Admin with `python manage.py createsuperuser` (step 7).
2. Start Django (step 8) and the frontend (`npm run dev` in `frontend/`).
3. Open `http://localhost:5173/platform/` and sign in with the superuser's
   email and password. There is no workspace to choose.
4. Create a plan and make it the default, so new registrations get a
   subscription. Assign plans to existing organisations from
   **Subscriptions** or from an organisation's page.

| Page | Path |
|---|---|
| Sign-in | `/platform/login` |
| Dashboard | `/platform/dashboard` |
| Organisations | `/platform/organizations`, `/platform/organizations/<id>` |
| Plans | `/platform/plans`, `/platform/plans/<id>` |
| Subscriptions | `/platform/subscriptions`, `/platform/subscriptions/<id>` |
| Audit log | `/platform/audit-logs` |
| Plan & usage (Company Admins, staff app) | `/app/settings/plan-usage` |

On the admin host the same pages are served without the `/platform` prefix.

### Known limitations

- No payment gateway, invoices or automatic card charging. Integrating a
  billing provider is a future enhancement, as are business-hours SLA
  targets.
- Lapsed trials and grace periods are stored as `EXPIRED` only on the next
  platform read or tenant subscription read, and without an audit entry; a
  subscription cancelled at the end of its period stays `CANCELLED`. Access
  always follows the dates.
- The monthly ticket limit counts calendar months in UTC, not billing
  periods.
- **Assign subscription** on the Subscriptions page lists up to 200
  organisations without a subscription; assign others from their
  organisation's page.
- The UI is tested with Vitest against a mocked API; there are no browser
  end-to-end tests.

---

## Background tasks (Celery)

| Task | Runs | Does |
|---|---|---|
| `apps.notifications.tasks.send_email_delivery` | Queued after each commit that creates emails | Sends one email |
| `apps.notifications.tasks.process_email_outbox` | Every minute (Beat) | Sends due emails: never queued, retries and expired leases (100 per run) |
| `apps.automation.tasks.run_due_automation` | Every minute (Beat) | SLA breaches, reminders, automatic closing |

- The broker is Redis **database 0** (`CELERY_BROKER_URL`); the cache stays
  on database 1. There is no result backend: all state is in PostgreSQL.
  Tasks are JSON only.
- Tasks are acknowledged after they finish and are safe to repeat, so a
  crashed worker's task simply runs again. Time limits: 120 seconds (soft),
  180 seconds (hard).
- Run any number of workers but **exactly one Beat**.
- Without a worker, the API keeps working: notifications appear in the app,
  and emails and automation wait until a worker runs.

---

## Authentication API

All endpoints live under `/api/v1/auth/`. Every other API endpoint requires
a JWT access token by default (`IsAuthenticated`):

```
Authorization: Bearer <access token>
```

| Method & path | Auth | Purpose | Success |
|---|---|---|---|
| `POST login/` | public | `{email, password}` → `{access, refresh}` | 200 |
| `POST refresh/` | public | `{refresh}` → new `{access, refresh}` (rotation) | 200 |
| `POST logout/` | **Bearer** | `{refresh}` → blacklists your own refresh token | 200 |
| `POST password-reset/` | public | `{email}` → emails a reset link | 200 |
| `POST password-reset/confirm/` | public | `{uid, token, new_password}` → sets the password | 200 |
| `GET me/` | **Bearer** | profile of the signed-in user | 200 |

### Tokens

- **Access token:** valid for **15 minutes**. Send it in the `Authorization` header.
- **Refresh token:** valid for **1 day**. Each use of `refresh/` returns a
  *new* refresh token and blacklists the old one, so a refresh token works
  only once.
- **Reuse grace period:** for 30 seconds after a refresh, the old token is
  accepted again while its replacement has not been used yet
  (`REFRESH_TOKEN_REUSE_SECONDS`), and it gets that same replacement with a
  new access token. This keeps a user signed in when the page is reloaded
  while a refresh is in flight, and when two tabs of one session refresh at
  the same moment. Using the replacement, logging out with it or resetting
  the password ends the grace period.
- **Login:** email matching ignores letter case. A wrong password, an unknown
  email and an inactive account all get the same `401` response.

### Logout and access tokens

`logout/` requires a valid access token, and the refresh token must belong to
the same user (`403` otherwise). It blacklists the **refresh** token only.

> **Access tokens are not revoked by logout.** They are verified by signature
> alone, without a database lookup, so an access token stays valid until it
> expires (at most 15 minutes). Clients must delete both tokens on logout.
> If your access token has already expired, call `refresh/` first, then
> `logout/` with the new refresh token.

### Password reset

1. `POST password-reset/` with `{"email": ...}`. The response is **always the
   same generic message**, whether or not the account exists. Active accounts
   with a usable password receive an email with a link:
   `<FRONTEND_URL>/reset-password/<uid>/<token>/`.
2. The frontend sends `uid`, `token` and the new password to
   `POST password-reset/confirm/`.

- The token comes from Django's `default_token_generator`. It is valid for
  **1 hour** (`PASSWORD_RESET_TIMEOUT`) and stops working once the password
  changes, so it can be used only once. Logging in also invalidates an
  earlier link.
- The new password must pass Django's `AUTH_PASSWORD_VALIDATORS`.
- A successful reset **revokes all of the user's refresh tokens** (they are
  logged out everywhere; existing access tokens still expire on their own).
- Reset requests and confirmations are rate-limited per IP address (see
  [Rate limiting](#rate-limiting)).
- Tokens never appear in API responses or application logs.

**Email in development:** emails are printed to the `runserver` terminal by
Django's console backend. Copy the `uid` and `token` from the printed link.
The console backend is for development only. In production, set
`EMAIL_BACKEND` to a real provider (Resend is planned for Module 04). Email
code lives in `apps/accounts/emails.py` and uses Django's mail API, so
changing providers is a settings change.

### Example

```powershell
# Log in
curl.exe -X POST http://127.0.0.1:8000/api/v1/auth/login/ `
  -H "Content-Type: application/json" `
  -d '{\"email\": \"you@example.com\", \"password\": \"your-password\"}'

# Call a protected endpoint
curl.exe http://127.0.0.1:8000/api/v1/auth/me/ -H "Authorization: Bearer <access>"
```

---

## Rate limiting

DRF's `ScopedRateThrottle` is the default throttle class
(`REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"]`). It limits only views that set
a `throttle_scope`. Views without one, such as the health check and the API
docs, are never throttled.

| Scope | Endpoint | Limit | Counted per |
|---|---|---|---|
| `login` | `POST /api/v1/auth/login/` | 5/minute | IP address |
| `token_refresh` | `POST /api/v1/auth/refresh/` | 30/minute | IP address |
| `logout` | `POST /api/v1/auth/logout/` | 10/minute | user |
| `password_reset` | `POST /api/v1/auth/password-reset/` | 5/hour | IP address |
| `password_reset_confirm` | `POST /api/v1/auth/password-reset/confirm/` | 10/hour | IP address |
| `registration` | `POST /api/v1/organizations/register/` | 5/hour | IP address |
| `email_verification` | `POST /api/v1/organizations/verify-email/` | 10/hour | IP address |
| `user` | `GET /api/v1/auth/me/`, membership lookup, employee management, listing and revoking invitations, categories, staff tickets, customer portal reads, comments, downloads | 100/minute | user (IP address for the public category list and organisation details) |
| `invitation` | sending and resending invitations (shared counter) | 10/hour | user (admin) |
| `invitation_accept` | `POST /api/v1/invitations/accept/` | 10/hour | IP address (user when a JWT is sent) |
| `ticket_create` | `POST /api/v1/public/<slug>/tickets/` | 20/hour | user |
| `ticket_submission` | `POST /api/v1/public/<slug>/ticket-submissions/` | 5/hour | IP address |
| `ticket_submission_confirm` | `POST /api/v1/public/<slug>/ticket-submissions/confirm/` | 10/hour | IP address (user when a JWT is sent) |

Limits are set in `DEFAULT_THROTTLE_RATES` in `config/settings.py`. A view
opts in with `throttle_scope = "<scope>"`.

**How it works.** For each request the throttle builds a cache key from the
scope and the client: the user's id if the request is authenticated,
otherwise the client IP. Under that key it stores the timestamps of recent
requests (a sliding window). When the window is full, the request is refused
with DRF's standard response:

```
HTTP/1.1 429 Too Many Requests
Retry-After: 42

{"detail": "Request was throttled. Expected available in 42 seconds."}
```

Every request counts, including ones that fail validation or use a wrong
password. That's what slows down guessing attacks.

**Redis.** The counters live in Redis (database 1, `REDIS_CACHE_URL`), so all
Django processes and containers share them. Locally Django uses
`redis://127.0.0.1:6379/1`, the Compose `redis` service published on your
machine. Inside Docker Compose the `web` container uses
`redis://redis:6379/1`. Database 0 stays free for Celery.

**Client IP and proxies.** The client IP is `REMOTE_ADDR`, and
`X-Forwarded-For` is ignored unless `NUM_PROXIES` says how many trusted
proxies sit in front of Django. Behind one reverse proxy that appends to
`X-Forwarded-For`, set `NUM_PROXIES=1`. A higher value than the real number
of proxies lets clients fake their IP and escape the limits.

**Limitations:**

- **Approximate under concurrency.** Reading and updating a counter isn't
  atomic, so simultaneous requests can slightly exceed a limit.
- **Not DDoS protection.** Throttled requests still reach Django. In
  production, add rate limiting at the reverse proxy, load balancer, WAF or
  CDN as well.
- **Shared IP addresses.** Users behind one office or NAT address share the
  IP-based limits. Under Docker Desktop, all requests from your machine
  arrive from the same gateway address.
- **Redis is required.** If Redis is unreachable, throttled endpoints fail
  with HTTP 500 rather than skipping the limit. The health check doesn't use
  the cache and keeps working.
- The per-IP login limit doesn't stop a slow guessing attack on one account
  from many IP addresses. That needs account-level lockout, which isn't built.

---

## API documentation

| URL | Content |
|---|---|
| <http://127.0.0.1:8000/api/docs/> | Swagger UI. Click **Authorize** and paste an access token to try protected endpoints |
| <http://127.0.0.1:8000/api/schema/> | OpenAPI 3 schema (YAML) |

The schema is generated from the code by drf-spectacular. It documents
request bodies, response structures and error responses, and declares the
`jwtAuth` (HTTP Bearer, JWT) security scheme on protected endpoints.

---

## Health-check endpoint

```
GET /api/health/
```

- Public: no authentication required, even though JWT authentication is
  the project-wide default.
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

## Frontend (React)

`frontend/` is a single-page app that only talks to the API above. It has
three parts: the public website (with company registration), the staff app
for Company Admins and Support Agents, and one customer portal per
organisation.

| Concern | Choice |
|---|---|
| Language & build | TypeScript (strict), Vite |
| UI | React 19, Tailwind CSS 4, Lucide icons |
| Routing | React Router 7, pages loaded on first visit |
| Server data | TanStack Query 5 over one Axios client (`src/api/`) |
| Forms | React Hook Form + Zod, mirroring the API's validation (the API stays the authority) |
| Tests | Vitest, Testing Library, user-event, MSW (mocked API) |

### Running it locally

Requires Node.js 22.13 or newer. Start Django on `127.0.0.1:8000` (step 8),
then:

```powershell
cd frontend
npm ci
npm run dev        # http://localhost:5173
```

Vite forwards `/api` to `http://127.0.0.1:8000`, so the browser only talks to
its own origin and Django needs no CORS settings. Django's email links
already point here (`FRONTEND_URL` defaults to `http://localhost:5173`).

| Script | What it does |
|---|---|
| `npm run dev` | Development server with the API proxy |
| `npm run build` | Type-checks, then builds to `frontend/dist/` |
| `npm run preview` | Serves the build on port 4173, with the same proxy |
| `npm run lint` | ESLint (type-aware rules, React hooks rules) |
| `npm run typecheck` | `tsc -b` |
| `npm test` | Vitest, once; `npm run test:watch` to keep it running |

On Windows, run `npm test` from PowerShell or Command Prompt: under Git Bash,
Vitest can fail with "failed to find the runner".

### Configuration (`frontend/.env.example`)

| Variable | Meaning | Default |
|---|---|---|
| `VITE_API_BASE_URL` | Where the browser sends API requests | `/api/v1` |
| `VITE_ROOT_DOMAIN` | Root domain for subdomain routing in production, e.g. `deskflow.com`; empty for path routing | *(empty)* |

`VITE_` variables are compiled into the JavaScript that every visitor
downloads: never put secrets in them. Copy the file to `.env.local` to
override values; real env files are ignored by Git.

### Sites and pages

The host name only decides which pages are shown (`src/config/site.ts`). The
API decides who may see what, on every request.

| Part | Local (`VITE_ROOT_DOMAIN` empty) | Production (`VITE_ROOT_DOMAIN=deskflow.com`) |
|---|---|---|
| Public website, `/register` | `http://localhost:5173/` | `deskflow.com`, `www.deskflow.com` |
| Staff app | `/app/...` | `app.deskflow.com` |
| Platform administration | `/platform/...` | `admin.deskflow.com` |
| Customer portal of `<slug>` | `/portal/<slug>/...` | `<slug>.deskflow.com` |

Host labels that aren't valid slugs, and the reserved `www`, `app`, `api` and
`admin`, are never treated as portals.

- **Staff app:** sign-in (workspace, email, password), dashboard, tickets
  (search and filters kept in the URL), ticket detail (conversation, internal
  notes, attachments, history, status/priority/category/assignee), notifications,
  team (members; invitations for Company Admins), categories (read-only for
  agents), notification preferences, automation and plan & usage (Company
  Admins only; usage meters from the API, a notice when the workspace is
  read-only).
- **Platform administration** (Platform Admins only): sign-in, dashboard,
  organisations (search, filters and ordering kept in the URL; detail with
  usage, members and recent activity; suspend and reactivate), plans (create,
  edit, make default, deactivate, delete when unused), subscriptions (assign,
  edit, renew, cancel, mark past due or expired) and the audit log. Signing in
  checks access with the dashboard API; an account that isn't a Platform Admin
  is refused, and a session started on that page is ended.
- **Customer portal:** home, sign-in, overview with ticket counts, my tickets
  (status filter), ticket conversation (reply, close, reopen), new ticket (a
  request confirmed by email for visitors, attachments for signed-in
  customers), request confirmation, notifications, notification preferences.
- **Email links**, served on every host: `/verify-email/<token>/`,
  `/reset-password/<uid>/<token>/`, `/accept-invitation/<token>/`,
  `/organizations/<slug>/tickets/<number>/` (opens the ticket in the staff
  app), and `<portal>/confirm-request/<token>/` and `<portal>/tickets/<number>/`.

Navigation shows Company Admins and Support Agents only what their role can
use, but that is a convenience: the API refuses the rest regardless.

### Light and dark mode

Every page follows the device's light or dark setting. The theme button in
each header (and on sign-in pages) chooses Light, Dark or System; the choice
is kept in this browser's `localStorage` (`deskflow-theme`, the only value
stored there) and applied before the first paint by a small script in
`index.html`.

Components are written once, for light mode. In dark mode `src/index.css`
flips the colour scales: `slate-50` becomes the darkest background,
`slate-900` the lightest text, light tints (50-300) become dark tints and text
shades (700-900) become light, while the middle steps (400-600) stay the same
for fills and icons. So:

- Use `bg-surface` for cards, panels, menus and dialogs, not `bg-white`
  (which stays white, e.g. for the switch knob).
- A fill behind white text that uses a flipped step, such as a
  `hover:bg-brand-700`, needs its own `dark:` class (see
  `src/components/ui/styles.ts`).

### Sessions and security in the browser

- **Tokens.** The access token is kept in memory only. The refresh token is
  kept in `sessionStorage`, so a reload restores the session but a new tab
  signs in again. Tokens are never written to `localStorage`, cookies, URLs or
  logs.
- **Duplicated tabs.** Chrome's "Duplicate tab" copies `sessionStorage`, so
  both tabs hold the same refresh token. When one of them refreshes, it hands
  the new refresh token to the other over a `BroadcastChannel`; without this,
  the other tab would be signed out about 15 minutes later. The channel name
  is random for each sign-in, so tabs of other sign-ins never receive it.
- **Refreshing.** On a `401`, one refresh request runs at a time and every
  waiting request is retried once with the new token. A rejected refresh
  token ends the session, and the sign-in page says so. Network errors and
  rate limits keep the session for a later try.
- **Signing out** revokes the refresh token with `POST /api/v1/auth/logout/`,
  refreshing first if the access token has expired, so the token that is
  still valid is the one revoked.
- **Workspace.** The login response has no organisation data. The staff app
  asks for the workspace and checks `GET organizations/<slug>/membership/`;
  customers and visitors of a portal never pick an organisation, the URL
  names it.
- **Untrusted text.** Comments, notes and notifications are shown as text,
  never as HTML; line breaks are kept.
- **Files.** Attachments are downloaded with the user's token and saved from
  a temporary `blob:` URL; there are no public file links. Type, size and
  count are checked before uploading, and again by the API.
- **Errors.** Validation messages from the API appear next to their fields.
  Server errors are shown as a generic message, never their body.
- **Referrer.** Email links carry tokens in their paths, so pages send no
  `Referer` header (`<meta name="referrer" content="no-referrer">`).
- **Notifications.** The bell polls the unread count every 60 seconds; a
  changed count reloads the notification lists.

### Production image

`frontend/Dockerfile` builds the app and serves it with Nginx, which sends
every unknown path to `index.html` and forwards `/api/` to `API_UPSTREAM`
(default `http://web:8000`, the `web` service of `docker-compose.yml`). The
`VITE_` values are build arguments:

```powershell
docker build -t deskflow-frontend --build-arg VITE_ROOT_DOMAIN=deskflow.com frontend
```

The image is not part of `docker-compose.yml`. For subdomain routing in
production you also need wildcard DNS and TLS for `*.deskflow.com`, Django's
`ALLOWED_HOSTS` set to those hosts, `FRONTEND_URL=https://app.deskflow.com`
(account and staff links open on the staff host) and
`ORGANIZATION_PORTAL_URL=https://{slug}.deskflow.com`.

### Known limitations

- Sessions are per tab: a new tab needs a new sign-in. A duplicated tab
  shares its original's session, so signing out in either ends both.
- A staff tab works in one workspace at a time ("Switch workspace" in the
  user menu changes it).
- After a password reset the page offers the staff sign-in; customers sign
  in from their organisation's portal.
- No real-time updates: notifications are polled.

---

## Running with Docker Compose

`docker-compose.yml` defines four services:

| Service | Image | Port | Purpose |
|---|---|---|---|
| `web` | built from `Dockerfile` (Python 3.13 slim) | `8000` | Django development server |
| `worker` | same image | – | Celery worker: emails and automation |
| `beat` | same image | – | Celery Beat: queues the outbox and automation tasks every minute |
| `redis` | `redis:7-alpine` | `127.0.0.1:6379` | Celery broker (database 0), rate-limit cache (database 1) |

**PostgreSQL is not containerised.** The Django containers use the
PostgreSQL server already running on your machine, so native and Docker
development share one database. No container runs migrations on startup.

### How the database connection works

- `web`, `worker` and `beat` load your `.env` file, then override
  `DB_HOST=host.docker.internal`, `REDIS_CACHE_URL=redis://redis:6379/1` and
  `CELERY_BROKER_URL=redis://redis:6379/0`. Inside a container `127.0.0.1`
  means the container itself, `host.docker.internal` means your computer, and
  `redis` is the Redis service.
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
# Build the image and start web, worker, beat and redis in the background
docker compose up --build -d

# Status, including health
docker compose ps

# Follow the Django, worker and scheduler logs
docker compose logs -f web
docker compose logs -f worker beat

# Run management commands inside the container
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser

# Tests use the same test database as "9. Run the tests" (drop --keepdb if
# deskflow_user has CREATEDB)
docker compose exec web python manage.py test --keepdb --noinput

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
