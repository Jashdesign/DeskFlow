# CLAUDE.md — DESKFLOW DEVELOPMENT GUIDELINES

These guidelines apply to all development work performed on the DeskFlow project.

Claude must follow these instructions unless the user explicitly overrides them.

---

# 1. PROJECT OVERVIEW

Project Name: DeskFlow

Project Type: Multi-Tenant Customer Support & Helpdesk SaaS.

Primary Objective:

Build a professional, maintainable SaaS application that allows multiple companies to manage their employees, customers, support tickets, conversations and customer support operations.

Technology Stack:

- Python 3.13
- Django 5.2
- Django REST Framework
- PostgreSQL 19
- Simple JWT
- Redis
- Celery
- React
- TypeScript
- Docker
- Docker Compose
- GitHub Actions

Backend Architecture:

Use a modular Django monolith.

Do not introduce microservices unless explicitly requested.

---

# 2. CODE QUALITY & SIMPLICITY

Follow these rules throughout development:

1. Write clean, readable and maintainable code.
2. Prefer simple solutions over unnecessarily complicated implementations.
3. Avoid overengineering and unnecessary abstractions.
4. Do not write code that is not required by the current feature.
5. Avoid unnecessary utility classes, helper functions and wrapper methods.
6. Reuse existing implementations wherever appropriate.
7. Follow Django conventions and PEP 8.
8. Use meaningful and descriptive variable, class and function names.
9. Keep functions and methods focused on their responsibilities.
10. Avoid duplicate business logic.
11. Avoid overly long views and serializers.
12. Keep business logic organised in appropriate service modules.
13. Do not introduce unnecessary dependencies.

The goal is production-quality code that is also understandable and maintainable by a developer with intermediate Django experience.

Do not make the architecture unnecessarily advanced merely to demonstrate technical knowledge.

---

# 3. COMMENTS & DOCUMENTATION

Comments should be used only when they genuinely improve understanding.

Follow these rules:

1. Do not write comments explaining obvious code.
2. Avoid commenting every line or method.
3. Do not add unnecessary comments above simple variables, conditions or model fields.
4. Add comments only for non-obvious business logic, complex operations, security decisions or important architectural behaviour.
5. Use docstrings where they provide meaningful information.
6. Do not generate excessive documentation for straightforward implementations.
7. Keep README.md updated with important project-level information.
8. Document architectural decisions when they affect future development.

Example of an unnecessary comment:

    # Get all users
    users = User.objects.all()

Avoid comments like this.

A comment explaining why a particular security restriction exists is useful.

---

# 4. TESTING GUIDELINES

Do not create unnecessary test files, standalone testing scripts or throwaway Python files for minor checks.

Examples of things to avoid:

- Creating a separate test_login.py in the project root just to test login.
- Creating temporary scripts to test simple model operations.
- Creating unnecessary files for testing individual lines of code.
- Writing multiple redundant tests that verify exactly the same behaviour.

Instead:

1. Maintain tests inside the appropriate Django app.
2. Group related tests logically.
3. Write meaningful tests for actual application behaviour.
4. Prioritise business logic, security, permissions, validation and integration scenarios.
5. Include important failure and edge cases.
6. Avoid redundant test cases.
7. Do not sacrifice important security coverage merely to reduce test count.

Use the existing testing framework.

Preferred tools:

- pytest
- pytest-django
- Django TestCase
- DRF APIClient

Do not create a new testing framework without a good reason.

Before running the test suite, understand which database it will use.

Never delete, reset or modify production or existing development data to make tests pass.

Report actual test results. Never claim that tests passed without executing them.

---

# 5. DJANGO DEVELOPMENT GUIDELINES

## A. Class-Based Views Only

DeskFlow must use Class-Based Views throughout its Django REST Framework implementation.

Preferred approaches:

- APIView
- GenericAPIView
- CreateAPIView
- ListAPIView
- RetrieveAPIView
- UpdateAPIView
- DestroyAPIView
- ListCreateAPIView
- RetrieveUpdateAPIView
- ModelViewSet

Choose the appropriate class based on the operation.

Do not use function-based API views.

Avoid:

    @api_view
    def my_view(request):
        ...

Use a suitable class-based alternative instead.

Remember that function-based utility functions and service functions are allowed. This restriction applies to API views.

## B. Serializers

Use serializers for:

- Request validation.
- Data validation.
- Response representation.
- Input and output transformation.

Avoid putting large amounts of business logic inside serializers.

## C. Service Layer

Use service modules for substantial business operations.

Examples:

- Company registration.
- Customer account creation.
- Employee invitation.
- Ticket assignment.
- SLA escalation.

Do not create service functions for trivial operations that Django models or serializers can handle directly.

## D. Models

Follow these rules:

- Use appropriate Django model fields.
- Use ForeignKey and ManyToManyField relationships correctly.
- Use database constraints for important data integrity requirements.
- Add indexes when there is a genuine query-performance benefit.
- Use meaningful related_name values.
- Avoid duplicating data unnecessarily.
- Keep model methods focused.

## E. Permissions

Never depend exclusively on frontend restrictions.

All access control must be enforced by the backend.

Use appropriate DRF permission classes and queryset filtering.

---

# 6. API DEVELOPMENT GUIDELINES

All APIs must follow consistent REST API conventions.

API versioning:

    /api/v1/

Use appropriate HTTP methods:

- GET
- POST
- PUT
- PATCH
- DELETE

Follow these rules:

1. Use appropriate HTTP status codes.
2. Return meaningful validation errors.
3. Maintain consistent response structures.
4. Implement pagination for list endpoints where appropriate.
5. Support filtering and searching where required.
6. Avoid exposing unnecessary database fields.
7. Never expose passwords, password hashes or secret credentials.
8. Apply authentication and permissions appropriately.
9. Use drf-spectacular for API documentation.
10. Keep API endpoints organised through app-level URL configurations.

Do not create unnecessary endpoints when an existing endpoint can appropriately handle the operation.

---

# 7. MULTI-TENANCY & SECURITY

Multi-tenancy is a fundamental requirement of DeskFlow.

Multiple organisations will use the same Django backend and PostgreSQL database.

Every organisation must have access only to its own data.

Strictly follow these rules:

1. Never trust an organisation ID supplied directly by an unauthenticated customer.
2. Resolve organisation context through trusted request information.
3. Scope tenant-specific querysets appropriately.
4. Verify that users belong to the organisation they are accessing.
5. Validate employee assignments against the relevant organisation.
6. Prevent customers from accessing other customers' tickets.
7. Prevent agents from accessing another organisation's tickets.
8. Protect internal ticket notes.
9. Enforce permissions at the backend.
10. Use database transactions for operations that must succeed or fail together.

Platform-level Super Admin permissions must remain separate from organisation-level roles.

Organisation-level roles:

- ADMIN
- AGENT
- CUSTOMER

Do not introduce SUPER_ADMIN as an ordinary Membership role.

---

# 8. PROJECT STRUCTURE

Maintain the existing Django application structure:

    deskflow/
    |
    |-- apps/
    |   |-- accounts/
    |   |-- organizations/
    |   |-- tickets/
    |   |-- notifications/
    |   |-- automation/
    |   |-- reporting/
    |
    |-- config/
    |-- docs/
    |-- manage.py
    |-- requirements.txt
    |-- Dockerfile
    |-- docker-compose.yml
    |-- README.md

Keep responsibilities separated across the existing apps.

Do not create additional Django apps unless there is a strong architectural reason.

Do not move or rename existing applications without an explicit requirement.

---

# 9. DEPENDENCIES & ENVIRONMENT VARIABLES

Follow these rules:

1. Check whether a package is already installed before installing it.
2. Avoid adding unnecessary dependencies.
3. Use compatible and stable package versions.
4. Update requirements.txt whenever dependencies change.
5. Keep secrets in environment variables.
6. Never hardcode passwords, API keys or secret tokens.
7. Never print secret values in terminal output or implementation reports.
8. Never commit .env to GitHub.
9. Maintain .env.example with placeholder values.
10. Preserve existing environment configurations unless a change is necessary.

Existing PostgreSQL database:

    Database: deskflow_db
    User: deskflow_user
    Host: 127.0.0.1
    Port: 5432

The PostgreSQL database is installed directly on the Windows host.

Do not assume PostgreSQL runs inside Docker.

---

# 10. GIT & VERSION CONTROL

Follow the existing Git workflow.

Rules:

1. Always check the current branch before making changes.
2. Do not switch branches without permission.
3. Do not commit automatically.
4. Do not push automatically.
5. Do not overwrite existing uncommitted changes.
6. Do not rewrite Git history without permission.
7. Avoid unnecessary changes to unrelated files.
8. Keep changes focused on the current task.

The user will manage commits and pushes manually.

---

# 11. DEVELOPMENT WORKFLOW

Follow this workflow for every new task:

STEP 1: INSPECT

- Inspect existing files.
- Understand the current implementation.
- Identify existing models, serializers, views and services.
- Check existing migrations and dependencies.

STEP 2: PLAN

- Identify which files need to be created or modified.
- Consider existing architecture.
- Avoid unnecessary structural changes.

STEP 3: IMPLEMENT

- Implement only the requested functionality.
- Reuse existing components where appropriate.
- Follow all project guidelines.

STEP 4: VERIFY

Run appropriate checks:

    python manage.py check

    python manage.py makemigrations --check

    python manage.py test --keepdb --noinput

Use the checks relevant to the changes made. Do not run unnecessary commands repeatedly.

PostgreSQL is the project's actual database. SQLite may be used for selected lightweight tests, but PostgreSQL-specific tests must run against PostgreSQL (for example apps/organizations/tests/test_postgresql_concurrency.py, which is skipped on SQLite).

deskflow_user does not have CREATEDB permission, so Django cannot create the test database itself. For PostgreSQL test runs, first create test_deskflow_db manually as postgres, owned by deskflow_user:

    CREATE DATABASE test_deskflow_db OWNER deskflow_user;

Then run the tests with --keepdb, so Django reuses that database instead of trying to create it.

STEP 5: REPORT

Provide a concise summary containing:

- What was implemented.
- Files created or modified.
- Important implementation decisions.
- Actual testing results.
- Any remaining issues.

Do not claim unverified functionality as complete.

---

# 12. DATABASE & MIGRATION SAFETY

These rules are mandatory:

1. Never drop the existing database.
2. Never reset the database automatically.
3. Never delete existing migration files.
4. Inspect migration history before modifying existing models.
5. Do not create unnecessary migrations.
6. Preserve existing data.
7. Report migration conflicts before attempting risky fixes.
8. Never change PostgreSQL permissions without explicit permission.

If an operation could destroy or compromise existing data, stop and explain the issue before proceeding.

---

# 13. SCOPE CONTROL

Work only on the functionality requested by the user.

Do not independently start implementing future modules or optional features.

Do not introduce unnecessary integrations or advanced functionality just because they may be useful later.

Do not make architectural changes outside the current task unless they are necessary to prevent a technical or security problem.

If a change is needed outside the requested scope, explain why before implementing it.

---

# 14. COMMUNICATION STYLE

When explaining implementations:

1. Use simple, understandable technical explanations.
2. Explain important architectural decisions.
3. Avoid unnecessary lengthy explanations.
4. Do not repeatedly explain basic Django concepts when they are not relevant.
5. Clearly mention potential security or migration risks.
6. Provide the exact commands needed for manual operations.
7. Distinguish completed work from pending work.

The user wants to understand the project while developing it, so explanations should be informative without being unnecessarily complicated.

---

# FINAL DEVELOPMENT PRINCIPLE

Build DeskFlow as a realistic, secure and maintainable SaaS backend.

Prioritise:

- Clean architecture.
- Simplicity.
- Security.
- Database integrity.
- Reusability.
- Proper API design.
- Meaningful testing.
- Maintainability.

Avoid:

- Overengineering.
- Redundant code.
- Excessive comments.
- Unnecessary files.
- Throwaway testing scripts.
- Unnecessary dependencies.
- Unrequested features.

Always inspect the existing implementation before making changes.

These guidelines apply to every future DeskFlow development task.