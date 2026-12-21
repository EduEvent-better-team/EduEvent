# EduEvent

[Project overview and group responsibilities](Project%20Overview.md)

## Current scope

The project uses Django 5.2, PostgreSQL 17 and HTML templates. It includes the `core` module, URL routing, a shared `base.html` layout and a home page. The layout contains a header, a Home link, a content block and a footer. Backend code, frontend templates, database migrations and documentation have separate directories.

The Group 3 events module provides organiser event management, categories, participant limits, and in-app notifications and reminders. See [Events and communication](docs/events.md) for its interfaces, permissions, routes and setup.

The Group 2 accounts module provides registration, e-mail login, profiles, the roles Participant, Organiser and Administrator, user administration and basic settings. See [Accounts and permissions](docs/accounts.md) for roles, permissions, the user context, routes and setup.

The participant catalogue supports search, filters and seat availability. Participants can register, cancel and join a waiting list. Organisers can record attendance and export reports, and participants can browse their history and the event calendar.

## Local setup on Windows

Use Python 3.12 and Docker Desktop with Linux containers. Start Docker Desktop first. Run the following commands from the repository folder in PowerShell, one at a time:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Ustaw DB_PASSWORD i DB_HOST=127.0.0.1 w .env przed uruchomieniem bazy.
docker compose up -d --wait db
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Open http://127.0.0.1:8000/ in your browser. Stop the server with Ctrl+C.

The development setup uses PostgreSQL 17. Each contributor has their own database in Docker. Django reads connection settings from `.env`; only the `.env.example` template is shared. Keep your existing `.env`; the setup command only creates it when it is missing. Database data is stored in a persistent Docker volume. Stop the database with `docker compose stop db` and start it again with `docker compose up -d --wait db`. To start Django again, run the final `runserver` command above.

## Shared PostgreSQL database on Neon

Run this setup from the `integration` branch. In the Neon console, select the
shared branch and database, then choose a direct connection. In your local
`.env`, set `DB_HOST` to that hostname and copy the matching `DB_NAME`,
`DB_USER` and `DB_PASSWORD`. Set `DB_PORT=5432`.

Enable the `PGSSLMODE`, `PGSSLROOTCERT` and `PGCHANNELBINDING` settings from
`.env.example`. If psycopg cannot verify the server certificate using
`PGSSLROOTCERT=system` on Windows, install `certifi` in your virtual
environment and set `PGSSLROOTCERT` to the absolute path printed by
`python -m certifi`.

From the activated virtual environment, run:

```powershell
python manage.py migrate --noinput
python manage.py runserver 127.0.0.1:8002
```

Open http://127.0.0.1:8002/. The local Django server now reads and writes to
the shared database. Have one team member apply migrations when updating the
shared schema. On a new demo database, run
`python manage.py loaddata catalogue_demo` once to add sample events.
Keep the connection details in the ignored `.env` file.

## Project structure

```text
eduevent/
  frontend/
    app/
      templates/base.html
      static/
    features/
      core/
        templates/core/home.html
        static/
  backend/
    app/                     # Django settings, main URLs, ASGI and WSGI
    modules/
      core/                  # Home page view and its URL configuration
    shared/                  # Small shared interfaces and error classes
  database/
    migrations/
      core/
    demo-data/
  docs/
  manage.py
  compose.yaml
  requirements.txt
  .env.example
```

`manage.py` is the command-line entry point in the project root. The `core` module is registered as `backend.modules.core.apps.CoreConfig`, with the Django app label `core`.

## Adding module pages

Each team develops its assigned Django app in `backend/modules/<module>/`. Set its `AppConfig.name` to `backend.modules.<module>`, register the app in `backend/app/settings.py`, and connect its URLs in `backend/app/urls.py`.

Put module templates in `frontend/features/<module>/templates/<module>/` and use `{% extends "base.html" %}`. Put module assets in `frontend/features/<module>/static/<module>/`. Restart Django after adding a new template or static directory so it reloads the directory list. Shared templates and assets belong in `frontend/app/`.

For each module, create the Python package `database/migrations/<module>/` with an `__init__.py` file, then add `<app_label>: "database.migrations.<module>"` to `MIGRATION_MODULES`. Run `makemigrations` and `migrate` through the root `manage.py`. Built-in Django migrations remain in the framework's installed packages.

Place initial JSON fixtures in `database/demo-data/`. Django can load them with `manage.py loaddata <filename>`. Keep requirements, UML diagrams and other documentation in `docs/`.

Agree on shared models and relationships before adding database fields. Keep application text and identifiers in English. Code comments may be in Polish.

## Development settings

This skeleton is configured for local development with `DEBUG=True`. `DJANGO_SECRET_KEY` can be supplied as an environment variable; the fallback is a public development-only value. Production deployment requires a private key and separate deployment configuration.
