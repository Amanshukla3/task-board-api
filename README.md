# Task Board API

[![Tests](https://github.com/Amanshukla3/task-board-api/actions/workflows/tests.yml/badge.svg)](https://github.com/Amanshukla3/task-board-api/actions/workflows/tests.yml)

A REST API for a team's task board, built with FastAPI and PostgreSQL. A super admin gives out
the tasks, and every user moves their own tasks through the board:

`TODO` → `IN_PROGRESS` → `DEV_COMPLETED` → `IN_TESTING` → `DONE`

## Features

- **Login with JWT** and two roles, `SUPER_ADMIN` and `USER`. The database itself allows only
  one super admin.
- **Users**: create, list, change and delete, with rules for passwords and emails.
- **Tasks**: create, assign, change, move to another status, and a board with all five columns.
- **Sharing** a task with other users, with the permission `VIEW` or `EDIT`.
- **Comments** on tasks. The owner of the task sees all of them, others only their own.
- **Search, filters and pages** on the lists.
- **Soft delete** for tasks and comments, and a record of who created and changed every row.
- **Swagger UI** with a calendar for dates.

## Built with

| Tool | Used for |
|---|---|
| Python 3.14, FastAPI, Pydantic | Routes, and checking what comes in |
| PostgreSQL, SQLAlchemy 2, Alembic | Data, queries and migrations |
| PyJWT, pwdlib (Argon2) | Tokens and password hashes |
| pytest, Ruff, GitHub Actions | Tests, code style, and running both on every push |

## Getting started

You need Python 3.14 and PostgreSQL running on `localhost:5432`.

```bat
git clone https://github.com/Amanshukla3/task-board-api.git
cd task-board-api
```

### Windows

```bat
.\setup
.\run
```

`setup` asks for the password of your PostgreSQL user `postgres` (it is not saved), and for the
name, email and password of the super admin. Nothing shows while you type a password. It
installs the packages and creates the databases, the `.env` file, the tables and the super admin.

If port 8000 is busy, use another one: `.\run --port 8001`

### Linux and macOS

The same steps by hand:

```bash
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m scripts.setup_local_db
python -m alembic upgrade head
python -m scripts.create_super_admin
python -m uvicorn app.main:app --reload
```

Then open http://127.0.0.1:8000/docs. The [API guide](docs/api.md) shows the first steps in Swagger.

## Settings

`setup` writes them into `.env`, which is never committed. [.env.example](.env.example) shows the format.

| Name | Meaning |
|---|---|
| `DATABASE_URL` | The database of the app |
| `TEST_DATABASE_URL` | A different database, only for the tests |
| `JWT_SECRET` | Signs the tokens, at least 32 characters |
| `JWT_ALGORITHM` | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | How long a login works, normally 30 |

## API

All routes start with `/api/v1`.

| Area | Routes |
|---|---|
| Login | `POST /auth/login`, `GET /auth/me` |
| Users | `POST` and `GET /users`, `GET`, `PATCH` and `DELETE /users/{user}` |
| Tasks | `POST` and `GET /tasks`, `GET /tasks/board`, `GET`, `PATCH` and `DELETE /tasks/{task_id}`, `PATCH /tasks/{task_id}/status` |
| Sharing | `POST /tasks/{task_id}/share`, `DELETE /tasks/{task_id}/share/{user}` |
| Comments | `POST` and `GET /tasks/{task_id}/comments`, `PATCH` and `DELETE /tasks/{task_id}/comments/{comment_id}` |
| Health | `GET /health` |

Who may do what, all rules and all filters are in the [API guide](docs/api.md).

## Project structure

```text
app/
  main.py          Starts the app and connects the routers
  config.py        Reads and checks the settings from .env
  database.py      Connection to PostgreSQL
  models.py        The tables: users, tasks, task_shares, task_comments
  schemas.py       The JSON that goes in and out, and its rules
  dependencies.py  Login check, super admin check, filters
  security.py      Password hashes and tokens
  tracking.py      Fills in created_by and updated_by
  pagination.py    Pages of 10 rows
  swagger.py       The Swagger page
  routers/         The routes
  services/        The rules: whose task is it, who may change it
docs/              API guide
migrations/        Changes to the tables (Alembic)
scripts/           Create the databases and the super admin
tests/             Automated tests
```

A request goes from the **router** through the **dependencies** (who is asking?) to the
**service** (is it allowed?) and from there to the **models** and PostgreSQL.

## Tests and code style

With the virtual environment active (`.venv\Scripts\activate` on Windows):

```bash
python -m pytest -q
ruff check .
ruff format --check .
```

The tests use only the test database, never your real data.
