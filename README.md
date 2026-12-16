# DeskFlow

DeskFlow is a **multi-tenant customer support SaaS** built with Django and
Django REST Framework. Organisations will be able to manage support tickets,
agents, customers, notifications, automation rules and reports from a single
REST API.

> **Status:** Modules 01 (project setup), 02 (authentication & organisation
> management) and 03 (customer onboarding & ticket management) are complete:
> JWT authentication, company registration, rate limiting, tenant
> identification, role-based permissions, employees and invitations, ticket
> categories, the staff ticket queue, the customer portal, visitor ticket
> requests with email confirmation, comments, internal notes, attachments and
> ticket history.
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
| Cache | Redis 7 (API rate-limit counters); also reserved for Celery |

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
│   ├── notifications/   # Notifications           (later module)
│   ├── automation/      # Automation rules        (later module)
│   └── reporting/       # Reports & analytics     (later module)
├── config/
│   ├── settings.py      # Settings, read from environment variables
│   ├── urls.py          # Root URL configuration
│   ├── views.py         # Project-level views (health check)
│   ├── tests.py         # Health-check, API-docs and Redis tests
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
- Redis 7 on `127.0.0.1:6379`. The easiest way is Docker Desktop with
  `docker compose up -d redis` (see [Rate limiting](#rate-limiting))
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
| `FRONTEND_URL` | *(optional)* base URL used in password-reset, email-verification and invitation links | `http://localhost:3000` |
| `ORGANIZATION_PORTAL_URL` | *(optional)* portal URL pattern; `{slug}` is replaced with the organisation's slug | `https://{slug}.your-domain.com` |
| `REDIS_CACHE_URL` | *(optional)* Redis cache for rate-limit counters | `redis://127.0.0.1:6379/1` |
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
password.

### 8. Run the development server

```powershell
docker compose up -d redis   # rate-limit cache, if it isn't running yet
python manage.py runserver
```

- API health check: <http://127.0.0.1:8000/api/health/>
- API documentation (Swagger UI): <http://127.0.0.1:8000/api/docs/>
- Django admin: <http://127.0.0.1:8000/admin/>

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

`apps/organizations/tests/test_postgresql_concurrency.py` and
`apps/tickets/tests/test_postgresql_concurrency.py` check row locks,
constraints and rollbacks with real concurrent transactions (separate
threads, each with its own connection). They run only on PostgreSQL and are
skipped elsewhere, so run the suite on PostgreSQL before merging.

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
replacing `{slug}` (default `http://localhost:3000/{slug}`), so no production
domain is hard-coded.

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

Employee management and invitations (below) use the staff route shape.
Tickets and the customer portal will follow in later modules.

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
| Platform Super Admin | `User.is_superuser` / `is_staff` | Django admin. **No** tenant API access unless they also hold a membership |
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
stays separate from tenant administration.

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
| `GET public/<slug>/tickets/` | Your tickets in this organisation |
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
| `user` | `GET /api/v1/auth/me/`, employee management, listing and revoking invitations, categories, staff tickets, customer portal reads, comments, downloads | 100/minute | user (IP address for the public category list) |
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

## Running with Docker Compose

`docker-compose.yml` defines two services:

| Service | Image | Port | Purpose |
|---|---|---|---|
| `web` | built from `Dockerfile` (Python 3.13 slim) | `8000` | Django development server |
| `redis` | `redis:7-alpine` | `127.0.0.1:6379` | Rate-limit cache (database 1); Celery later (database 0) |

**PostgreSQL is not containerised.** The `web` container uses the PostgreSQL
server already running on your machine, so native and Docker development
share one database.

### How the database connection works

- `web` loads your `.env` file, then overrides `DB_HOST=host.docker.internal`
  and `REDIS_CACHE_URL=redis://redis:6379/1`. Inside a container `127.0.0.1`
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
# Build the image and start web + redis in the background
docker compose up --build -d

# Status, including health
docker compose ps

# Follow the Django logs
docker compose logs -f web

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
