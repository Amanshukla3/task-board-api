"""Check that both databases in .env can be reached. Never prints passwords.

Run from the project folder:
    python -m scripts.check_db
"""

import sys
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class DatabaseUrls(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    database_url: str
    test_database_url: str


def check(label, url):
    """Connect once and print safe details. Return True if it worked."""
    try:
        engine = create_engine(url, connect_args={"connect_timeout": 5})
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT current_database(), current_user, "
                    "current_setting('server_version'), "
                    "(SELECT rolsuper FROM pg_roles WHERE rolname = current_user)"
                )
            ).one()
    except SQLAlchemyError as error:
        # Print only the error type: the full message may contain connection details.
        print(f"FAIL {label}: {type(error).__name__}")
        return False

    print(f"OK   {label}: db={row[0]} user={row[1]} version={row[2]} superuser={row[3]}")
    return True


def main():
    if not ENV_FILE.exists():
        sys.exit("STOPPED: .env not found. Run: python -m scripts.setup_local_db")

    urls = DatabaseUrls()
    if urls.database_url == urls.test_database_url:
        sys.exit("STOPPED: development and test database URLs must be different.")

    results = [
        check("development", urls.database_url),
        check("test", urls.test_database_url),
    ]
    if not all(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
