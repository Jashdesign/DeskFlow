# DeskFlow - Implementation Status

Legend: `[x]` done **and verified** · `[ ]` not done / not verified

Last verified: 2026-12-18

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

- [x] 20 tests (accounts + health check) pass (in-memory SQLite override at the time)
- [x] Test suite run against **PostgreSQL**: done in Module 02 (2026-12-14), see
      "PostgreSQL verification (Module 02)"

### Housekeeping (manual)

- [x] Run `python manage.py test` on PostgreSQL: done without granting `CREATEDB`
      (pre-created `test_deskflow_db` + `--keepdb`, see "PostgreSQL verification (Module 02)")
- [ ] Delete the unused `db.sqlite3` (left over from the original `startproject`; git-ignored)
- [x] Commit the Module 01 work (merged to `main` via PR #1)

---

## Module 02 - Organisations, Memberships & Authentication

### Stage 2.1 - JWT Authentication

Last verified: 2026-12-13 on branch `feat/module-2-auth-org` (not committed)

#### Configuration (existing, verified and kept)

- [x] Simple JWT `JWTAuthentication` + `IsAuthenticated` as REST_FRAMEWORK defaults
- [x] Access token 15 min, refresh token 1 day
- [x] Refresh rotation + blacklist after rotation
- [x] Separate `JWT_SIGNING_KEY` from `.env` (differs from `SECRET_KEY`)
- [x] `token_blacklist` installed; all 13 migrations applied to PostgreSQL
- [x] `.env.example` now includes `JWT_SIGNING_KEY` (it was missing)

#### Login - `POST /api/v1/auth/login/`

- [x] Email + password return access and refresh tokens
- [x] Invalid password, unknown email and inactive user get an identical 401
- [x] Email matching ignores case and surrounding spaces
- [x] `last_login` updated

#### Refresh - `POST /api/v1/auth/refresh/`

- [x] New access token + rotated refresh token
- [x] Old refresh token blacklisted and rejected (401) once its replacement is used
- [x] **Fixed:** reloading a page mid-refresh signed the user out; for 30 seconds the old token is now
      accepted again while its replacement is unused, and it gets that same replacement
- [x] Expired, blacklisted, malformed and access-type tokens rejected (401)
- [x] Inactive user rejected (401)
- [x] **Fixed:** deleted user's token returned HTTP 500 (Simple JWT 5.5.1); now 401

#### Logout - `POST /api/v1/auth/logout/`

- [x] **Replaced** Simple JWT's `TokenBlacklistView`, which needed no authentication
      and let anyone blacklist anyone's token
- [x] Requires a valid access token (401 without)
- [x] Refresh token must belong to the authenticated user (403 otherwise)
- [x] Invalid, expired, wrong-type and already-blacklisted tokens rejected (400)
- [x] Documented: existing access tokens stay valid until expiry (max 15 min)

#### Password reset

- [x] `POST /api/v1/auth/password-reset/`: generic response, no account enumeration
- [x] Django `default_token_generator` + base64 `uid`; link valid 1 hour
- [x] Only active users with a usable password receive emails
- [x] Email via Django mail API (console backend in development); modular for Resend
- [x] Token never in API responses or logs; email failures don't change the response
- [x] Rate limited: 5 requests/hour per IP
- [x] `POST /api/v1/auth/password-reset/confirm/`: validates uid, token, expiry
- [x] Django password validators applied
- [x] Token single-use (password change invalidates it); reuse rejected
- [x] All of the user's refresh tokens revoked on successful reset
- [x] New password works for login; old password rejected

#### Current user - `GET /api/v1/auth/me/`

- [x] Authenticated only (401 otherwise, including expired, invalid or refresh-type tokens)
- [x] Returns `id, email, first_name, last_name, is_active, date_joined` only
- [x] User always taken from the token; request parameters ignored
- [x] Read-only (POST/PUT/PATCH/DELETE → 405)

#### API documentation

- [x] drf-spectacular added (no docs setup existed); `/api/schema/` and `/api/docs/`
- [x] All auth endpoints documented with request bodies, responses and errors
- [x] `jwtAuth` Bearer scheme on protected endpoints; public endpoints unsecured
- [x] `manage.py spectacular --validate --fail-on-warn` passes

#### Tests

- [x] 79 tests pass (23 existing + 56 new) using in-memory SQLite
- [x] 28 end-to-end checks pass against **PostgreSQL** (in-process, rolled back)
- [x] Live `runserver` HTTP smoke test (non-mutating endpoints)
- [x] Django test suite on PostgreSQL (2026-12-14, see "PostgreSQL verification (Module 02)")

#### Housekeeping

- [x] `requirements.txt` converted from UTF-16 to UTF-8 (Git showed it as binary)
- [x] Docker image rebuilt (`deskflow-web:dev`, 2026-12-13): contains `djangorestframework-simplejwt` 5.5.1
      and `drf-spectacular` 0.30.0 (checked in the `web` container on 2026-12-14)
- [ ] Commit Stage 2.1

### Stage 2.2 - Organization & Membership Models

Last verified: 2026-12-13 on branch `feat/module-2-auth-org` (not committed)

- [x] `Organization`: name, slug, email, contact_number, website, is_active, timestamps
- [x] Slug generated from the name on creation; numbered suffixes for duplicates
- [x] Unusual names handled (accents → ASCII, symbols-only/non-Latin → `organization`)
- [x] Long names truncated so slug + suffix fit 50 characters
- [x] Slug kept when the organisation is renamed
- [x] `UNIQUE (slug)` in PostgreSQL
- [x] `Membership`: user, organization, role, is_active, timestamps
- [x] Roles via TextChoices: ADMIN, AGENT, CUSTOMER (no SUPER_ADMIN)
- [x] `UNIQUE (user, organization)` in PostgreSQL
- [x] `CHECK` constraint: role must be one of the three choices
- [x] related_name `memberships` on both User and Organization
- [x] Admin for both models (list columns, search, filters)
- [x] Migration `organizations.0001_initial` applied; no pending model changes
- [x] 11 model tests; full suite 90/90 passing (in-memory SQLite)
- [x] Concurrent slug collisions: retried in the registration service (Stage 2.3)

### Stage 2.3 - Company Registration API

Last verified: 2026-12-13 on branch `feat/module-2-auth-org` (not committed)

#### Registration - `POST /api/v1/organizations/register/`

- [x] Public (no JWT; a stale `Authorization` header is ignored)
- [x] Serializer validation → `services.register_company()` → `CreateAPIView`; app-level URLs
- [x] Required fields, email formats, URL, contact number (7–15 digits, optional `+`)
- [x] Emails lower-cased; contact number stored without separators
- [x] Password confirmation + Django password validators (including similarity to name/email)
- [x] Existing account email rejected with a generic message; no duplicate users
- [x] Organization + inactive Company Admin + `ADMIN` membership in one `transaction.atomic()`
- [x] No `is_staff` / `is_superuser`, no `SUPER_ADMIN` role; extra request fields ignored
- [x] Failure part-way rolls everything back (no orphaned organisations or users)
- [x] Slug collision from a concurrent registration retried (max 3 attempts); existing slugs never changed
- [x] Email claimed by a concurrent registration after validation → same generic 400
- [x] 201 response matches the agreed shape (plus `portal_url`); no password, hash or token
- [x] `password`/`confirm_password` marked as sensitive POST parameters for error reports
- [x] Portal URL built from `ORGANIZATION_PORTAL_URL` (`{slug}` pattern); no hard-coded domain

#### Email verification - `POST /api/v1/organizations/verify-email/`

- [x] Signed token (`django.core.signing`, dedicated salt); no new package or model
- [x] Sent only after the registration commits; send failure logged, registration kept
- [x] Expires after 24 hours (`EMAIL_VERIFICATION_TIMEOUT`)
- [x] Invalid, tampered, other-purpose and expired tokens rejected (400)
- [x] Single use; can't reactivate an admin who was deactivated after logging in
- [x] Activates the user without logging them in; login then works via `/api/v1/auth/login/`
- [x] Token never in API responses or application logs

#### Documentation & tests

- [x] Both endpoints documented in drf-spectacular; `spectacular --validate --fail-on-warn` passes
- [x] 20 new registration/verification tests; model tests moved to `organizations/tests/`
- [x] Full suite 110/110 passing (in-memory SQLite)
- [x] No migrations needed (`makemigrations --check`)
- [ ] Live HTTP test against PostgreSQL (not run: it would create real rows in `deskflow_db`)
- [x] Django test suite on PostgreSQL (2026-12-14, see "PostgreSQL verification (Module 02)")

#### Recommended follow-ups (not implemented, out of scope)

- [x] Rate-limit registration (done in "API Rate Limiting & Security" below)
- [ ] Resend-verification endpoint (a lost or expired link currently can't be replaced)
- [ ] Clean-up of registrations that are never verified (their admin email stays reserved)

### API Rate Limiting & Security

Last verified: 2026-12-13 on branch `feat/module-2-auth-org` (not committed)

#### Configuration

- [x] `ScopedRateThrottle` as `DEFAULT_THROTTLE_CLASSES`; only views with a `throttle_scope` are limited
- [x] Existing authentication, permission and schema settings kept
- [x] Rates: login 5/min, token_refresh 30/min, logout 10/min, password_reset 5/h,
      password_reset_confirm 10/h, registration 5/h, email_verification 10/h, user 100/min,
      invitation 10/h (reserved at the time; now used, see Module 02 completion below)
- [x] `CACHES` uses Django's `RedisCache`, `REDIS_CACHE_URL` (default `redis://127.0.0.1:6379/1`)
- [x] Docker Compose: `web` gets `REDIS_CACHE_URL=redis://redis:6379/1`; Redis service unchanged;
      database 0 still reserved for Celery
- [x] `redis==8.2.0` added (wasn't installed; checked compatible with Django 5.2's `RedisCache`)
- [x] **Fixed:** DRF's default `NUM_PROXIES=None` trusted any client-sent `X-Forwarded-For`,
      so IP limits could be bypassed. Now `NUM_PROXIES` from env, default 0 (header ignored)
- [x] `.env.example` and README updated (`REDIS_CACHE_URL`, `NUM_PROXIES`, rate-limiting section)

#### Endpoints

- [x] Login, refresh, password reset, reset confirm, registration, email verification: per IP
- [x] Logout and `/me`: per authenticated user
- [x] Password reset keeps 5/hour. It already used `ScopedRateThrottle`, but Django's default
      local-memory cache made the counter per process. Now shared in Redis; its view-level
      `throttle_classes` was removed because the default covers it
- [x] Reset confirmation has its own scope, so failed confirmations don't block new reset requests
- [x] 429 with DRF's standard message and `Retry-After`; documented on all 8 throttled endpoints
- [x] Health check not throttled (`throttle_classes = []`, no scope); behaviour unchanged

#### Tests

- [x] 11 new tests (one replaces the old password-reset throttle test): each throttled endpoint, per-IP vs per-user identity, forged `X-Forwarded-For`,
      429 body + `Retry-After`, allowed again after the window, health check not limited,
      Redis connectivity
- [x] API tests use a local-memory cache (deterministic; never touch Redis data)
- [x] Redis connectivity test passes against the Compose Redis (`127.0.0.1:6379/1`)
- [x] Full suite 120/120 passing (in-memory SQLite for the database, real Redis for the connectivity test)
- [x] Docker image rebuilt with `redis` 8.2.0; the `web` container reaches Redis through
      `REDIS_CACHE_URL` (PING from `deskflow-web-1`, checked 2026-12-14)

#### Known limitations (documented in README)

- Throttling is approximate under concurrent requests (non-atomic counters)
- Not DDoS protection: keep reverse-proxy / WAF / CDN rate limiting in production
- Throttled endpoints return 500 if Redis is down (they don't fail open)
- No account-level lockout against distributed login guessing

### Organisation Identification & Tenant Context

Last verified: 2026-12-13 on branch `feat/module-2-auth-org` (not committed)

- [x] `OrganizationContextMixin` (`apps/organizations/mixins.py`) for DRF class-based views
- [x] Slug taken from the URL kwarg `organization_slug`, never from query parameters or the body
- [x] Active organisation loaded with one query; `request.organization` and `self.organization`
      set before authentication and permission checks
- [x] Available to serializers through the request in the serializer context
- [x] Unknown and inactive organisations: identical `404 {"detail": "Organization not found."}`
- [x] Malformed slugs don't match `<slug:...>` routes (404, no database query)
- [x] Route shapes for both portals: `/api/v1/public/<slug>/...` (customer) and
      `/api/v1/organizations/<slug>/...` (staff). No production endpoints use them yet
- [x] JWT authentication unchanged on tenant routes (anonymous staff request → 401)
- [x] Identification kept separate from authorisation (documented in code and README)
- [x] Applies only to views using the mixin (no global middleware)
- [x] **Fixed:** slug generation now skips reserved slugs (`admin`, `api`, `app`, `register`,
      `verify-email`, `www`). They clashed with the fixed `register/` / `verify-email/` routes
      and the planned `app.` staff-portal host. No existing organisations were affected (0 in the database)
- [x] Subdomain support prepared: slug source isolated in `get_organization_slug()`; steps in README
- [x] 6 new tests (5 tenant-context, 1 reserved slugs); full suite 126/126 passing
      (in-memory SQLite for the database, real Redis for the connectivity test)
- [x] Registration, authentication and health-check behaviour unchanged (their existing tests pass)
- [x] Test suite on PostgreSQL (2026-12-14, see "PostgreSQL verification (Module 02)")
- [ ] Production subdomains / custom domains (later; not configured)

### Module 02 completion - Roles, Permissions, Employees & Invitations

Last verified: 2026-12-13 on branch `feat/module-2-auth-org` (not committed)

#### Role management

- [x] Existing `MembershipRole` (ADMIN, AGENT, CUSTOMER) reused; no new role system, no SUPER_ADMIN,
      User model unchanged
- [x] `EMPLOYEE_ROLES` (ADMIN, AGENT): the only roles assignable through invitations and employee APIs
- [x] Role changes validated against those choices; customers can't be given staff roles (their
      memberships are invisible to employee endpoints → 404)
- [x] Only Company Admins change roles; agents can't promote themselves (403)
- [x] Last active Company Admin (active membership **and** active account) can't be demoted or
      deactivated (400); changes lock the organisation row (`SELECT ... FOR UPDATE`) so concurrent
      demotions can't both pass

#### Permissions (`apps/organizations/permissions.py`)

- [x] `IsOrganizationMember`, `IsOrganizationStaff`, `IsOrganizationAdmin`, `IsOrganizationAgent`,
      `IsOrganizationCustomer`
- [x] Require authentication (401), the organisation from `OrganizationContextMixin` (inactive → 404)
      and an active membership in it (403)
- [x] Membership looked up once per request, cached as `request.membership` (query count tested)
- [x] `is_staff` / `is_superuser` grant no tenant access (tested with a superuser)
- [x] A role in one organisation grants nothing in another (tested)
- [x] Object-level check on `organization_id` as a safety net (tested with an unscoped view)

#### Data isolation

- [x] `OrganizationScopedMixin` (extends the existing `OrganizationContextMixin`, not a copy):
      `get_queryset()` always filters by `request.organization`
- [x] Employee and invitation querysets scoped; other organisations' IDs → 404, their routes → 403
- [x] Organisation never taken from the request body; set from the URL context on create
- [x] README documents the rules for future ticket querysets, including the extra ownership filter
      for customer-owned records

#### Invitations

- [x] `Invitation` model: organization, email, role, invited_by, token_digest, status, expires_at,
      accepted_at, revoked_at, timestamps
- [x] Constraints: one `PENDING` invitation per (organization, email) (partial unique index),
      role ∈ {ADMIN, AGENT}, valid status, unique token digest
- [x] Migration `organizations.0002_invitation` (new table only) reviewed with `sqlmigrate` and
      applied to PostgreSQL; `makemigrations --check` clean
- [x] Only active Company Admins invite (agents and customers → 403)
- [x] Emails normalised; members of the organisation (any role, active or not) and duplicate pending
      invitations rejected; expired pending invitations don't block a new one
- [x] Concurrent duplicate caught by the database constraint (tested by bypassing the app check)
- [x] Accounts from other organisations can be invited; no user or membership created before acceptance
- [x] Token: `secrets.token_urlsafe(32)`, only the SHA-256 digest stored; never in responses, logs or admin
- [x] 72-hour expiry (`INVITATION_TIMEOUT`); email sent after commit via Django's mail API
      (console backend locally); templates `invitation_subject.txt` / `invitation_body.txt`
- [x] List (newest first, `?status=` filter, paginated), resend (new token, old one invalid,
      expiry restarted), revoke; accepted/revoked invitations can't be resent or revoked
- [x] Django admin: invitations visible read-only (token digest hidden, no add/change)

#### Invitation acceptance - `POST /api/v1/invitations/accept/`

- [x] New account: token + names + password + confirmation → active user (no staff/superuser),
      membership, invitation ACCEPTED with `accepted_at`; can log in afterwards
- [x] Existing account: JWT for the invited email + token → membership added, other memberships kept,
      no duplicate user
- [x] Wrong account → 403; existing account without JWT → 400 "log in"; already a member → 400
- [x] Inactive/unverified account: not activated, password unchanged, its JWT rejected (401)
- [x] Invalid, expired, revoked and reused tokens rejected; deactivated organisation → invalid
- [x] Password confirmation and Django validators (including similarity to the invited email)
- [x] One transaction, invitation row locked; re-checked under the lock (interleaved acceptance tested)
- [x] Row-lock behaviour under real parallel requests on PostgreSQL (see "PostgreSQL verification" below)

#### Employee management

- [x] `GET/PATCH/POST /api/v1/organizations/<slug>/members/...`: list, detail, role, deactivate, reactivate
- [x] Customers excluded; pagination (project default `PageNumberPagination`, 20 per page);
      `?role=`, `?is_active=`, `?search=` (name, email); invalid filters → 400
- [x] Deactivation changes the membership only: user stays active, other organisations unaffected,
      access to this organisation lost on the next request
- [x] Reactivation restores access with the previous role

#### Rate limiting

- [x] `invitation` (10/h per admin) on create and resend, shared counter; listing/revoking use `user`
- [x] New `invitation_accept` scope (10/h, per IP for anonymous requests)
- [x] Employee endpoints use the existing `user` scope; existing scopes unchanged

#### Documentation & verification

- [x] drf-spectacular: all 9 new endpoints with request/response schemas, filters, pagination, auth,
      permission notes and 400/401/403/404/429 responses; `spectacular --validate --fail-on-warn` passes
- [x] README: roles & permissions, data isolation, employee API, invitations, rate limits
- [x] Registration password checks now share `_validate_new_password()` with acceptance (behaviour unchanged)
- [x] 47 new tests (permissions 7, employees 12, invitations 17, acceptance 11); full suite **173/173**
      (in-memory SQLite for the database, real Redis for the connectivity test)
- [x] `manage.py check` clean
- [x] Test suite on PostgreSQL (see "PostgreSQL verification" below)
- [ ] Live HTTP test against PostgreSQL (not run: it would create real rows in `deskflow_db`)

#### Known limitations

- Invitations stay valid if the admin who sent them is later deactivated (other admins can revoke them)
- Deactivated employees are reactivated, not re-invited (re-inviting a member is rejected)
- Stored `EXPIRED` status is updated lazily (listing, inviting, resending); expiry itself is
  enforced from `expires_at`. A periodic Celery task could do this later
- Access tokens aren't revoked on membership deactivation; they don't need to be, because
  membership is checked on every tenant request
- Agents can't list employees yet; ticket assignment (Module 03) may need a staff directory for them

### PostgreSQL verification (Module 02)

Last verified: 2026-12-14 on PostgreSQL 19.0, branch `feat/module-2-auth-org` (not committed)

- [x] Test database `test_deskflow_db` created by `postgres` with owner `deskflow_user`; tests run with
      `python manage.py test --keepdb --noinput`. No role privileges changed (`deskflow_user` still has no
      `CREATEDB`)
- [x] All 33 migrations applied to the empty test database (including `organizations.0002_invitation`)
- [x] Full suite on PostgreSQL: **178 passed, 0 skipped, 0 failed** (4 PostgreSQL-only concurrency tests ran)
- [x] `test_deskflow_db` dropped by the user after verification; confirmed absent from the server
      (2026-12-14). Recreate it as `postgres` before the next `--keepdb` run (see README, "Run the tests")
- [x] Concurrent acceptance (two HTTP requests, separate threads and connections): one 201, one 400
      "already been used"; one user, one membership. The loser waited on the invitation row lock
      (`SELECT ... FOR UPDATE`), observed in `pg_stat_activity` as a ~0.5 s `transactionid` lock wait
- [x] Concurrent last-admin changes (two admins demoting/deactivating each other): one succeeds, one
      gets `LastActiveAdminError`; exactly one active admin remains. The loser waited ~0.5 s on the
      organisation row lock (observed in `pg_stat_activity`)
- [x] Simultaneous invitations to one email: both passed the application check; the partial unique
      index rejected the second insert; one invitation, one email
- [x] Acceptance failing after the account and membership were written: real rollback, no user or
      membership left, invitation still `PENDING`, the same link works afterwards
- [x] Tokens absent from logs (email failure traceback, 400 request log) and API responses (tested)
- [x] `deskflow_db` untouched by the runs: row counts and PostgreSQL insert/update/delete counters
      identical before and after for all 15 tables
- [x] `check`, `makemigrations --check`, `migrate --check`, `spectacular --validate --fail-on-warn` pass

### Remaining stages

- [x] Employee invitations (above)
- [x] Tenant identification (above)
- [x] Tenant-level permissions (above)

---

## Module 03 - Customer Onboarding & Ticket Management

Branch `feat/module-3-customer-ticket-management` (not committed). Verified 2026-12-16 on PostgreSQL 19.0.

### Stage 03.1 / 03.2 - Design, models and ticket numbers

- [x] Models: `Category`, `Ticket`, `TicketComment`, `TicketAttachment`, `TicketHistory` (migration
      `tickets.0001_initial`), with database constraints for unique numbers per organisation, unique
      category names per organisation (case-insensitive), valid status/priority/event values
- [x] Deletion rules: organisation deletion removes all ticket data; `RESTRICT` stops direct deletion of
      customers, comment authors, uploaders and categories in use; `SET_NULL` on assignee and history actor
- [x] `allocate_ticket_number()`: organisation row lock + `MAX(number) + 1`; no duplicates, no gaps from
      rolled-back tickets, organisations don't block each other (PostgreSQL tests with `pg_blocking_pids`)

### Stage A - Categories

- [x] `GET/POST organizations/<slug>/categories/`, `PATCH/DELETE .../categories/<id>/` (list: admins and
      agents, including inactive; changes: admins)
- [x] Names trimmed, unique per organisation ignoring case; concurrent duplicates stopped by the constraint
      (`IntegrityError` → 400); deleting a category used by a ticket → 400
- [x] `GET public/<slug>/categories/`: no authentication, active categories, `id` and `name` only

### Stage B - Staff tickets

- [x] `GET tickets/`, `GET/PATCH tickets/<number>/` for active admins and agents
- [x] Ordered by latest activity; filters `status`, `priority`, `category`, `assigned_to`, `unassigned`
      (validated by a serializer, no django-filter) and `search` (subject, customer name, email)
- [x] PATCH changes only `status`, `priority`, `category`, `assigned_to`; other fields ignored
- [x] Assignees: active `ADMIN`/`AGENT` membership and active account in the same organisation;
      categories: active and same organisation
- [x] History for every real change (old/new value, actor); no entries for repeated values
- [x] Fixed query counts (list 5, detail 7), checked with `assertNumQueries`

### Stage C - Customer portal

- [x] `POST/GET public/<slug>/tickets/`, `GET tickets/<number>/`, `POST .../close/`, `POST .../reopen/`
- [x] First ticket creates the `CUSTOMER` membership in the ticket's transaction; active customer
      membership reused; staff and deactivated customers → 403; deactivated memberships never reactivated
- [x] Customers see only `customer == request.membership`; other tickets → 404; no internal notes, their
      files, assignee, priority or history; staff emails hidden
- [x] Close: any status except `CLOSED`; reopen: `RESOLVED` → `OPEN` only; both recorded in history

### Stage D - Visitor ticket requests (`TicketSubmission`, migration `tickets.0002_ticketsubmission`)

- [x] `POST public/<slug>/ticket-submissions/`: always `202`; stores the request and emails a 24-hour link
      (portal URL + raw token); no user, membership or ticket; no files; email contains no visitor text
- [x] 256-bit token, only the SHA-256 digest stored; never returned or logged
- [x] At most 3 open requests per email and organisation, counted under the organisation row lock; extra
      requests get the same `202` with nothing stored or sent
- [x] `POST public/<slug>/ticket-submissions/confirm/` (JWT optional, `AllowAny`): request row locked,
      one transaction; scenarios A (new account) to F (invalid/expired/used token) implemented and tested;
      inactive accounts never activated; an invalid JWT → 401
- [x] Races: same link twice, two requests for one new email, confirmation vs company registration, and
      confirmation vs invitation acceptance all end with one user and a clean 400 for the loser
- [x] Shared helpers: `hash_invitation_token` → `hash_token` (organizations/services.py) and
      `_validate_new_password` → `validate_new_password` (organizations/serializers.py); all references updated

### Stage E - Comments

- [x] Staff `GET/POST organizations/<slug>/tickets/<number>/comments/` (replies and internal notes);
      customer `GET/POST public/<slug>/tickets/<number>/comments/` (public replies only)
- [x] No editing or deleting; author from the membership; every comment updates the ticket's activity time
- [x] Customer reply: `WAITING_ON_CUSTOMER`/`RESOLVED` → `OPEN` (with history); `CLOSED` → 400

### Stage F - Attachments

- [x] Customer ticket creation and staff/customer comments; never anonymous; max 5 files, 10 MB each
- [x] Allowed: pdf, png, jpg/jpeg, gif, txt, csv, docx, xlsx; extension and content checked (signatures,
      DOCX/XLSX package parts, no NUL bytes in text); client MIME type and file name never trusted
- [x] Stored as `ticket_attachments/<org id>/<uuid><ext>` under `MEDIA_ROOT` (git-ignored); no `MEDIA_URL`
- [x] Authenticated downloads (`FileResponse`, `Content-Disposition: attachment`, `nosniff`): staff any file,
      customers ticket-level and public-reply files only
- [x] Files deleted when the ticket or comment transaction fails (tested for both)

### Stage G - History

- [x] `GET organizations/<slug>/tickets/<number>/history/`: staff only, oldest first, append-only (no write
      endpoints); text snapshots stay readable after renames and deletions

### Module 02 change

- [x] `GET members/` and `GET members/<id>/` open to active agents (`IsOrganizationStaff`) so they can choose
      assignees; role changes, deactivation, reactivation and invitations stay admin-only; customers still 403.
      Resolves the Module 02 limitation "Agents can't list employees yet"

### Rate limiting

- [x] New scopes: `ticket_submission` 5/h (IP), `ticket_submission_confirm` 10/h (IP or user),
      `ticket_create` 20/h (user); other ticket endpoints use `user`; existing scopes unchanged

### Verification

- [x] drf-spectacular: 16 new paths with request/response schemas, multipart uploads, binary downloads and
      error responses; `spectacular --validate --fail-on-warn` passes
- [x] Full suite on PostgreSQL (`config.settings`, `test_deskflow_db`, `--keepdb`): **276 passed, 0 skipped,
      0 failed**, including all 15 PostgreSQL-only concurrency tests and the Redis connectivity test;
      95 of them in `apps/tickets/tests/`
- [x] Tokens and passwords absent from logs (email failure traceback, 400 request log) and responses (tested)
- [x] PostgreSQL concurrency tests (11 ticket + 4 Module 02) passed 5 of 5 repeated runs; overlaps are forced
      with thread barriers, not timing
- [x] `tickets.0002_ticketsubmission` applied to `deskflow_db` after checking settings, database name,
      `migrate --plan` and `sqlmigrate`; row counts of all existing tables unchanged (2 users, no
      organisations, memberships or tickets)
- [x] `check`, `makemigrations --check`, `migrate --check` pass

### Known limitations

- No virus scanning and no cloud storage; attachments live on the local disk (a container needs a volume
  for `media/`)
- Django reads an upload before the 10 MB check: cap the request body size at the reverse proxy
- Expired and unconfirmed `TicketSubmission` rows are not deleted yet (a periodic Celery task could do it)
- Customers can't add files to a visitor request; they can add them in a reply after confirming
- No notifications to staff or customers about new tickets or replies (later module)

---

## Module 04 - Notifications & Automation

Branch `feat/module-4-notifications-automation` (not committed). Verified 2026-12-16 on PostgreSQL 19.0,
Redis 7 and Celery 5.7.0. Resolves the Module 03 limitation "No notifications to staff or customers".

### Notifications (`notifications.0001_initial`)

- [x] Models: `Notification` (per membership; `unique(recipient, idempotency_key)`, valid event types, index
      on recipient + newest first), `NotificationPreference` (one per membership, both channels on by
      default), `EmailDelivery` outbox (`PENDING`/`SENDING`/`SENT`/`FAILED`, attempts, next attempt, last
      error; partial index on due rows)
- [x] Events and recipients: new ticket → active admins (or only the assignee when a rule assigned it);
      assignment/reassignment → new assignee; customer reply, close, reopen → assignee or admins; staff reply
      and staff status changes → customer; SLA breach → assignee and admins; reminder and automatic closing →
      customer
- [x] The actor is never notified; internal notes notify nobody; inactive memberships/accounts and other
      organisations' members are skipped; no comment text in notifications or emails (tested)
- [x] Notifications and outbox rows are created inside the ticket transaction; emails are queued only after
      commit (rollback leaves nothing, tested)
- [x] Staff `organizations/<slug>/notifications/` and customer `public/<slug>/notifications/`: list (newest
      first, paginated), `unread-count/`, `<id>/read/`, `read-all/`; always the requester's own membership;
      other notifications → 404
- [x] `GET/PATCH .../notification-preferences/` for staff and customers; only the requester's membership,
      no IDs accepted from the client
- [x] Plain-text email templates; links from `FRONTEND_URL` (staff) and `ORGANIZATION_PORTAL_URL`
      (customers); no hard-coded domains

### Email delivery

- [x] Claim with `SELECT ... FOR UPDATE SKIP LOCKED`, 10-minute `SENDING` lease, send outside any
      transaction, record the result only if the attempt is still the current one
- [x] Retries after 1, 2, 4, 8 minutes (doubling, capped at 1 hour), at most 5 attempts; permanent SMTP
      errors fail at once; deactivated recipients → `FAILED`; failed rows kept, retried from the Django
      admin action
- [x] Outbox task sends emails that were never queued (Redis down), retries and expired leases
- [x] At-least-once delivery (documented; no exactly-once claim)
- [x] Redis down: a request waits about 1 second at most per event (measured 1.2 s on Windows, previously
      about 4 s per email); one failed publish stops the rest of that event's queueing
- [x] Logs carry IDs only, no addresses or content (tested)

### Automation (`automation.0001_initial`)

- [x] Models: `OrganizationAutomationSettings` (one per organisation; ranges as validators and check
      constraints), `CategoryAssignmentRule` (one active rule per category, partial unique constraint),
      `TicketSLA` (deadlines and timestamps; partial indexes for each scheduled query)
- [x] `GET/PATCH organizations/<slug>/automation/settings/` (admins; row locked on PATCH; resolution not
      shorter than first response)
- [x] `organizations/<slug>/automation/assignment-rules/` list, create, `PATCH`/`DELETE <rule_id>/` (admins;
      no PUT); category and assignee validated against the URL's organisation
- [x] Category auto-assignment for portal tickets and confirmed visitor requests; history without actor;
      skipped when off, inactive rule or assignee no longer able to take tickets
- [x] SLA: deadlines fixed at creation; first response stopped by the first public staff reply; resolution
      stopped by resolve/close, not restarted by reopening; breaches recorded once, escalated if enabled
- [x] Customer reminders once per waiting period; automatic closing of `RESOLVED` tickets (off by default),
      cancelled by reopening, replies or status changes
- [x] Scheduler: due tickets in batches of 100, one transaction each, ticket row locked with `SKIP LOCKED`,
      condition re-checked under the lock; feature switches and organisation status checked at run time

### Celery, Redis and Docker

- [x] `config/celery.py`; broker Redis database 0, cache database 1; no result backend; JSON only;
      `acks_late`, prefetch 1, time limits 120/180 s; Beat runs the outbox and automation every minute
- [x] Test runner runs tasks in-process (`task_always_eager`), so tests never reach Redis or a worker
- [x] Docker Compose: `worker` and `beat` services share the `web` settings (`x-django` anchor);
      `CELERY_BROKER_URL=redis://redis:6379/0`; no migrations at startup; no PostgreSQL container
- [x] Verified in Docker: worker connected to `redis://redis:6379/0` with 3 tasks registered; Beat sent both
      scheduled tasks after one minute and the worker ran them against the host PostgreSQL; a
      `send_email_delivery` task published from the `web` container was consumed by the worker; `web`
      healthy. No development data was created (no tickets exist in `deskflow_db`)

### Verification

- [x] Full suite on PostgreSQL (`config.settings`, `test_deskflow_db`, `--keepdb`): **357 passed, 0 skipped,
      0 failed** (276 from Modules 01-03 unchanged, 81 new)
- [x] All 22 PostgreSQL concurrency tests (7 new: two workers on one email, a locked email skipped without
      waiting, one duplicate event, two schedulers on one breach, two workers on one automatic closing, a
      ticket locked by a request skipped, simultaneous rules) passed 5 of 5 repeated runs
- [x] drf-spectacular: 18 new operations with request/response schemas and error responses;
      `spectacular --validate --fail-on-warn` passes
- [x] Both migrations applied to `deskflow_db` after checking settings, database name, `migrate --plan` and
      `sqlmigrate` (only new tables, indexes and constraints); row counts of existing tables unchanged
- [x] `check`, `makemigrations --check`, `migrate --check` pass

### Known limitations

- No "SLA about to be breached" warnings; only breaches are reported
- Calendar time in UTC only: no business hours or holiday calendars
- SLA deadlines are fixed when a ticket is created; reminder and closing deadlines when the period starts
- Tickets created before Module 04 get SLA tracking without deadlines
- Emails are plain text and can be delivered twice in rare worker failures (at least once)
- No notification UI or real-time push; clients poll the API

---

## Module 05 - Frontend (Public Website, Staff App, Customer Portals)

Branch: `feat/module-5-frontend-staff-customer-portal`. `frontend/` is a React 19 + TypeScript (strict) + Vite
single-page app; see the README's "Frontend (React)" section.

### Foundation

- [x] Vite, Tailwind CSS 4, React Router 7 (lazy pages), TanStack Query 5, Axios, React Hook Form + Zod,
      Lucide; `package-lock.json` committed, `node_modules/` and `dist/` ignored
- [x] Site resolution from the host (`VITE_ROOT_DOMAIN`): website, `app.` staff host, `<slug>.` portals; path
      mode locally (`/`, `/app/`, `/portal/<slug>/`); reserved and malformed labels never become portals
- [x] One typed API layer (`src/api/`); pages never call Axios directly; DRF `next` links never followed
- [x] Errors: field errors mapped onto forms, per-file attachment errors, throttling turned into a wait time,
      server error bodies never shown
- [x] Vite dev proxy for `/api` (no CORS change); `frontend/.env.example` with public-only variables

### Authentication

- [x] Access token in memory, refresh token in `sessionStorage` (never `localStorage`, cookies or URLs)
- [x] Single-flight refresh for concurrent `401`s, one retry per request, no loop; a rejected refresh token ends
      the session with a notice; network errors and rate limits keep it
- [x] Session restored on reload; sign-out revokes the refresh token on the server
- [x] **Fixed:** Chrome's "Duplicate tab" signed one of the two tabs out about 15 minutes later; a refreshed
      token is now handed to the other tabs of the same sign-in over a `BroadcastChannel` (random name per
      sign-in), and taken only by a tab still holding the token it replaced
- [x] Staff sign-in checks the membership of the chosen workspace (`organizations/<slug>/membership/`);
      customer accounts are pointed to their portal
- [x] Email-link pages: email verification (explicit button), password reset request and confirmation,
      invitation acceptance (new account without a token; existing account signs in first)

### Public website

- [x] Landing page (product, features, how it works, staff and customer use cases, calls to action) without
      pricing, testimonials, logos, customer counts or invented claims
- [x] Company registration mirroring the API's validation; shows the workspace and portal address and asks for
      email verification

### Staff app

- [x] Shell: sidebar and mobile drawer, organisation name and role, notification bell, user menu
      (preferences, switch workspace, sign out); navigation by role
- [x] Dashboard: six ticket counts and recent tickets, each a real API count
- [x] Tickets: debounced search, status/priority/category/assignee/unassigned filters and page kept in the URL
- [x] Ticket detail: description, conversation, internal notes, attachments (authenticated downloads), history
      (automatic changes shown as "DeskFlow automation"); status, priority, category and assignee updates;
      replies and internal notes with attachments; comment text never rendered as HTML
- [x] Team: members with search, role and status filters; Company Admins invite, resend, revoke, change roles,
      deactivate and reactivate (with confirmations; last-admin errors shown); agents see the list only
- [x] Categories: create, rename, activate/deactivate, delete with the API's "in use" error; read-only for agents
- [x] Notifications centre and preferences; automation settings (API ranges, resolution not shorter than first
      response, calendar-time explanation, auto-close off by default) and assignment rules (Company Admins)

### Customer portal

- [x] Organisation name from `public/<slug>/organization/`; unknown or inactive organisations show "not found"
- [x] Sign-in, overview with counts by status, ticket list with status filter, ticket conversation with reply,
      close and reopen; closed tickets can't be answered
- [x] New ticket: visitors send a request confirmed by email (no attachments); signed-in users create the
      ticket with attachments; staff of the organisation are pointed to the staff app
- [x] Request confirmation: new account with a password (no token sent); an existing account signs in and
      confirms with its token; never a second account
- [x] Shows only what the customer API returns: no internal notes, priority, assignee, history or staff emails

### Backend changes (minimal, additive)

- [x] `GET organizations/<slug>/membership/`: the caller's own membership (any active member; `403` otherwise)
- [x] `GET public/<slug>/organization/`: name and slug of an active organisation, no authentication
- [x] Optional `status` filter on the customer ticket list (invalid values `400`)
- [x] Local defaults: `FRONTEND_URL=http://localhost:5173`, `ORGANIZATION_PORTAL_URL=http://localhost:5173/portal/{slug}`
- [x] drf-spectacular enum names pinned (`MembershipRoleEnum`, `RoleEnum`) so the schema stays warning-free
- [x] Tests: `apps/organizations/tests/test_organization_info.py` (new), status filter in
      `apps/tickets/tests/test_customer_tickets.py`, documented paths and security in `config/tests.py`
- [x] No migrations; no changes to Celery, PostgreSQL or Docker Compose services; `frontend/` excluded from the
      backend image (`.dockerignore`)

### Deployment

- [x] `frontend/Dockerfile` (Node build, Nginx runtime) and `frontend/nginx.conf.template` (SPA fallback, `/api/`
      proxy to `API_UPSTREAM`, `Referrer-Policy: no-referrer`, long caching for hashed assets)
- [ ] Image built and run (not done in this module: it needs the Node and Nginx base images)
- [ ] DNS, TLS and wildcard hosts for subdomain routing (infrastructure, out of scope)

### Verification

- [x] Frontend: `npm run lint` (0 problems), `npm run typecheck`, `npm test` (8 files, **48 tests passed**) and
      `npm run build` all pass; tests use MSW mocks of the documented API, in jsdom
- [x] Tests cover site resolution, token refresh (single flight, no loop, session end), sign-in, session restore,
      sign-out revocation, registration, email verification, invitations, dashboard counts, URL filters, ticket
      detail (plain-text comments, internal notes, history), agent restrictions, invitations, last-admin and
      category errors, automation ranges, the portal (visitor request, conversation, closed tickets, staff
      notice, confirmation with a new or existing account) and notifications
- [x] Backend on PostgreSQL (`test_deskflow_db`, `--keepdb`): 364 tests (357 before, 7 new), **363 passed, 0 skipped**;
      `config.tests.RedisCacheTests` errored because Redis wasn't running (Docker Desktop stopped). It needs a
      live Redis and passed in the earlier full run of this module
- [x] `config.tests.RedisCacheTests` re-run with Redis running: passed in the Module 06 full runs (`deskflow-redis-1` healthy)
- [x] `check`, `makemigrations --check`, `migrate --check` and `spectacular --validate --fail-on-warn` pass
- [x] Real HTTP: `/api/health/` answered through the `vite preview` proxy exactly as Django answered directly;
      deep links fall back to the app; unknown `/api` paths reach Django, not the app
- [ ] Full browser flows against the real API (not run: no browser automation in this module, and no test data
      was created in `deskflow_db`)

### Known limitations

- Sessions are per tab (`sessionStorage`), except that a duplicated tab shares its original's session;
  signing out ends that session, so its duplicates are signed out at their next refresh
- One staff workspace per tab
- No real-time push: the unread count is polled every 60 seconds
- After a password reset the page links to the staff sign-in; customers sign in from their portal
- Automated tests run in jsdom; layouts were not checked in real browsers or devices in this module

---

## Module 06 - Platform Admin & SaaS Management

Branch `feat/module-6-platform-admin-saas-features` (not committed). New app `apps/platform_admin`, platform
pages in `frontend/src/platform/`. Verified 2026-12-18 on PostgreSQL 19.0. DeskFlow takes no payments: no
payment gateway, checkout, invoices or automatic card charging; Platform Admins administer subscriptions by
hand.

### Access

- [x] Platform Admin = active `User.is_superuser` (`IsPlatformAdmin`); anonymous `401`; `is_staff` alone,
      organisation members and inactive superusers `403`. Created only with `createsuperuser` or the Django
      admin; no API can grant it (registration tested)
- [x] No tenant access for Platform Admins: tenant permissions still require an active membership (tested)
- [x] Platform UI at `/platform/` locally and `admin.<root domain>` in production (the frontend now treats the
      `admin` host as the platform, never a portal); sign-in with the existing JWT and no workspace; access
      checked with the dashboard API; a refused account's new session is revoked

### Models and migrations (`platform_admin.0001_initial`, `tickets.0003_ticket_org_created_idx`)

- [x] `Plan`: code, name, description, optional monthly and annual prices with a currency, limits for active
      staff, tickets per month and storage (`null` unlimited, `0` none, staff at least 1), attachments,
      automation and SLA features, active and default flags. Check constraints on prices, currency format,
      prices needing a currency, the staff limit and an active default; partial unique constraint: one default
- [x] `OrganizationSubscription`: one per organisation, plan (`PROTECT`), status, billing cycle, start, current
      period, trial end, grace period end, cancel at period end, end. Check constraints on status, cycle, trial
      end, grace period, period-end cancellation and period order
- [x] `PlatformAuditLog`: action, target, actor and organisation (`SET_NULL`, so entries outlive them),
      previous and new values, time (indexed); check constraints on action and target type
- [x] `tickets.0003`: index on (organisation, created) for the monthly ticket count
- [x] Additive only: no data migration, no plans created, existing organisations got no subscription
- [x] Applied to `deskflow_db` after confirming `config.settings`, the database name, `migrate --plan` (only these
      two) and `sqlmigrate` (only new tables, their indexes and constraints, and the ticket index). Row counts
      before and after: only `auth_permission`, `django_content_type` and `django_migrations` grew, the 3 new
      tables are empty, no existing row changed

### Platform API (`/api/v1/platform/`, class-based views, documented with drf-spectacular)

- [x] Dashboard: organisation, user and ticket totals, subscriptions by status, organisations per plan, recent
      audit activity; real counts only
- [x] Organisations: search, status, plan and subscription filters (including none), ordering, pagination;
      detail with profile, subscription, member and ticket counts, usage and recent activity; members
      (read-only); idempotent suspend and activate (data kept, tenant endpoints answer `404`); no delete
- [x] Plans: list, create, retrieve, `PATCH`, deactivate, delete (unused, non-default plans only); a new default
      replaces the previous one in the same transaction
- [x] Subscriptions: list (search, status, plan, cycle), assign (active plan, organisation without one), `PATCH`
      (plan, cycle, dates, allowed status changes), cancel now or at the end of the period, renew
- [x] Audit log: read-only list with action, organisation, actor and date filters; no passwords, tokens or
      other secrets stored

### Subscriptions and quotas

- [x] Registration creates the default plan's `ACTIVE` subscription in its transaction (none without a default
      plan), including during a concurrent default change (tested)
- [x] Changes allowed: `ACTIVE` always, `TRIAL` until the trial end, `PAST_DUE` until the grace period end,
      a period-end cancellation until the period end; otherwise the organisation is read-only
- [x] Read-only organisations can still read everything; tickets, replies, files, categories, invitations,
      automation settings and employee reactivation are refused with `403`
- [x] Limits checked in the service layer under a lock on the organisation row: staff (inviting, resending,
      accepting, reactivating), tickets per month (portal tickets, visitor requests and their confirmation),
      storage (attachments); features checked when used and when automation runs
- [x] Lapsed trials and grace periods stored as `EXPIRED` on the next platform or tenant subscription read
- [x] Company Admins: `GET organizations/<slug>/subscription/` and `usage/` (agents and customers `403`)

### Frontend

- [x] Platform pages: sign-in, dashboard, organisations (search, filters, ordering and page in the URL; suspend
      and reactivate with confirmation), organisation detail, plans (create, edit, make default, activate,
      deactivate, delete, each with confirmation), subscriptions (assign, edit, renew, cancel, mark past due or
      expired) and the audit log; breadcrumbs, loading, empty and error states, toasts
- [x] Staff app **Plan & usage** (`/app/settings/plan-usage`, Company Admins only): plan, status, dates (UTC),
      usage meters, features, notices for a read-only workspace and for limits close to or at their maximum;
      no upgrade or payment flow
- [x] Fixed: an API error on a form field named `code` was dropped and shown as a generic message
- [x] Staff app and platform pages use the full screen width, aligned with the header (they were centred at
      1280px with wide empty margins on large screens); automation settings keep a readable width
- [x] Dark mode everywhere (public website, sign-in pages, staff app, portals, platform administration):
      follows the device setting, with a Light / Dark / System choice in every header, kept in
      `localStorage` and applied before the first paint; implemented by flipping the colour scales in
      `src/index.css`, so components stay written for light mode (README, "Light and dark mode")

### Changes to Modules 01-05

- [x] `organizations`: registration creates the default subscription; invitations, acceptance and employee
      reactivation check the staff limit and read-only state (the `admin` slug was already reserved)
- [x] `tickets`: ticket creation, visitor request confirmation and attachments check limits, features and
      read-only state; categories and ticket changes refused when read-only
- [x] `automation`: settings and assignment rules refused when read-only; assignment, SLA, reminders and
      auto-close skipped when the plan doesn't include them
- [x] `config`: app registered, URLs included, `SubscriptionStatusEnum` pinned for the schema, documented paths
      and security in `config/tests.py`
- [x] No changes to authentication, tenant resolution or Celery tasks; no new dependencies or Compose services

### Verification

- [x] Full suite on PostgreSQL (`config.settings`, `test_deskflow_db`, `--keepdb`, no SQLite overrides): **433
      passed, 0 skipped, 0 failed** (364 from Modules 01-05, 69 new), in three separate full runs
- [x] All 30 PostgreSQL concurrency tests passed 3 of 3 repeated runs, 0 skipped. The 8 new ones run real
      simultaneous transactions on separate connections: invitations, acceptances, tickets and uploads against
      their limits, two default-plan changes, a registration during a default-plan change, two assignments to
      one organisation and two suspensions. Each checks the stored rows afterwards (the one-default and
      one-subscription constraints back them up); no timing thresholds
- [x] `check`, `makemigrations --check`, `migrate --check` and `spectacular --validate --fail-on-warn` pass
- [x] Redis: `deskflow-redis-1` healthy; `config.tests.RedisCacheTests` passed in the full runs. Celery
      configuration loads with the Redis broker, 3 tasks and 2 Beat entries (unchanged); `docker compose config
      --quiet` passes with the same 4 services
- [x] Frontend: `npm run lint` (0 problems), `npm run typecheck`, `npm test` (10 files, **68 tests passed**, 20
      new) and `npm run build` pass
- [x] Dark and light mode checked in headless Chrome screenshots of the public website, staff sign-in and a
      customer portal (signed-in pages share the same components but were not screenshotted)
- [x] Frontend tests cover platform sign-in, refusal of other accounts, dashboard numbers, the admin host,
      organisation list (search, filters, pages, empty and error states, confirmation before suspending),
      suspension, plan creation, editing and deletion, the default-plan confirmation, subscription assignment
      and cancellation, the audit log, Plan & usage (agents refused, read-only, no plan, limit reached) and
      the theme switch
- [ ] Browser flows against the real API (not run: no browser automation, and no test data was created in
      `deskflow_db`)
- [ ] Worker and Beat containers (not started in this module; Module 06 adds no tasks)

### Known limitations

- No payment gateway, invoices or automatic card charging; billing-provider integration and business-hours
  SLA are future enhancements
- Lapsed statuses are stored on the next read, without an audit entry; access always follows the dates
- The monthly ticket limit counts calendar months in UTC, not billing periods
- **Assign subscription** on the Subscriptions page lists up to 200 organisations without a subscription
- The Django admin can change an organisation's `is_active` without an audit entry
