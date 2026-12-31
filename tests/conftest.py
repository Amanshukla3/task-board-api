"""Shared test setup. Tests use only the PostgreSQL test database.

Each test runs inside one database transaction that is rolled back at the end,
so tests never see each other's data.
"""

import argparse
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.main import app
from app.models import SUPER_ADMIN_ID, Role, User
from app.security import create_access_token, hash_password

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"
PASSWORD = "Correct-Horse-42"  # made-up value, only for test accounts
PASSWORD_HASH = hash_password(PASSWORD)  # hashing is slow, so do it only once


@pytest.fixture(scope="session")
def engine():
    """Prepare the test database once: check its name and create the tables."""
    if not settings.test_database_url:
        pytest.exit("TEST_DATABASE_URL is missing in .env", returncode=1)

    engine = create_engine(settings.test_database_url, hide_parameters=True)
    with engine.connect() as connection:
        name = connection.scalar(text("SELECT current_database()"))
    if not name.endswith("_test_db"):
        pytest.exit(f"Refusing to run tests on database {name}", returncode=1)

    config = Config(ALEMBIC_INI)
    config.cmd_opts = argparse.Namespace(x=["db=test"])  # same as: -x db=test
    command.upgrade(config, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def connection(engine):
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()


def new_session(connection):
    # create_savepoint: commit() and rollback() in the app act normally, but
    # stay inside the outer transaction that the fixture rolls back.
    return Session(connection, join_transaction_mode="create_savepoint")


@pytest.fixture
def db(connection):
    """A session for preparing and checking data in tests."""
    with new_session(connection) as session:
        yield session


@pytest.fixture
def client(connection):
    """Send real HTTP-style requests to the app, using the test database."""

    def get_test_db():
        with new_session(connection) as session:
            yield session

    app.dependency_overrides[get_db] = get_test_db
    # raise_server_exceptions=False: a crash becomes a 500 answer, as in real use.
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def account(client, db):
    """Make a logged-in user. Its get, post, patch and delete send that user's token."""

    def make(name, role=Role.USER):
        email = f"{name.lower()}@gmail.com"
        user = User(name=name, email=email, password_hash=PASSWORD_HASH, role=role)
        if role == Role.SUPER_ADMIN:
            user.id = SUPER_ADMIN_ID
        db.add(user)
        db.commit()
        headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}

        def sender(method):
            def send(path, body=None):
                return client.request(method, f"/api/v1{path}", json=body, headers=headers)

            return send

        return SimpleNamespace(
            id=user.id,
            name=name,
            email=email,
            get=sender("GET"),
            post=sender("POST"),
            patch=sender("PATCH"),
            delete=sender("DELETE"),
        )

    return make


@pytest.fixture
def admin(account):
    return account("Boss", Role.SUPER_ADMIN)


@pytest.fixture
def aman(account):
    return account("Aman")


@pytest.fixture
def atulya(account):
    return account("Atulya")
