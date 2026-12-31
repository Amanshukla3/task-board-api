"""One-time local setup: create the databases, their users and the .env file.

Run from the project folder:
    python -m scripts.setup_local_db

It asks for your PostgreSQL admin password on your own screen. That password
is only used to connect; it is never printed or saved.
"""

import getpass
import secrets
import sys
from pathlib import Path

import psycopg
from psycopg import sql

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

# database name -> the user that owns it
DATABASES = {
    "taskboard_db": "taskboard_app",
    "taskboard_test_db": "taskboard_test",
}


def find_existing(conn):
    """Return the names of our databases/users that already exist."""
    db_rows = conn.execute(
        "SELECT datname FROM pg_database WHERE datname = ANY(%s)",
        [list(DATABASES.keys())],
    ).fetchall()
    user_rows = conn.execute(
        "SELECT rolname FROM pg_roles WHERE rolname = ANY(%s)",
        [list(DATABASES.values())],
    ).fetchall()
    return [row[0] for row in db_rows + user_rows]


def create_user_and_database(conn, db_name, user_name, password):
    """Create a normal (non-admin) user and a database only it can use."""
    user = sql.Identifier(user_name)
    database = sql.Identifier(db_name)

    conn.execute(
        sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}").format(
            user, sql.Literal(password)
        )
    )
    conn.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(database, user))
    # By default every user may connect to every database. Turn that off.
    conn.execute(sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(database))


def write_env_file(passwords):
    # token_urlsafe() passwords have no special characters, so they are safe in a URL.
    lines = [
        "DATABASE_URL=postgresql+psycopg://"
        f"taskboard_app:{passwords['taskboard_app']}@localhost:5432/taskboard_db",
        "TEST_DATABASE_URL=postgresql+psycopg://"
        f"taskboard_test:{passwords['taskboard_test']}@localhost:5432/taskboard_test_db",
        f"JWT_SECRET={secrets.token_urlsafe(48)}",
        "JWT_ALGORITHM=HS256",
        "ACCESS_TOKEN_EXPIRE_MINUTES=30",
    ]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    if ENV_FILE.exists():
        sys.exit("STOPPED: .env already exists. Nothing was changed.")

    print("Logging in as the PostgreSQL admin user 'postgres'.")
    admin_password = getpass.getpass("Type its password, then Enter (nothing shows while typing): ")

    try:
        # CREATE DATABASE cannot run inside a transaction, so use autocommit.
        conn = psycopg.connect(
            host="localhost",
            port=5432,
            dbname="postgres",
            user="postgres",
            password=admin_password,
            connect_timeout=5,
            autocommit=True,
        )
    except psycopg.OperationalError:
        sys.exit("STOPPED: could not log in to PostgreSQL. Check the password.")

    with conn:
        existing = find_existing(conn)
        if existing:
            sys.exit(f"STOPPED: already exists: {', '.join(existing)}. Nothing was changed.")

        passwords = {user: secrets.token_urlsafe(24) for user in DATABASES.values()}
        for db_name, user_name in DATABASES.items():
            create_user_and_database(conn, db_name, user_name, passwords[user_name])
            print(f"Created database {db_name} with user {user_name}")

    write_env_file(passwords)
    print("Created .env (secrets are inside it and are not shown here)")
    print("Next: python -m scripts.check_db")


if __name__ == "__main__":
    main()
