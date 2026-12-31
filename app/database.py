"""Database connection (engine) and one session per request."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings

# The engine keeps a small pool of open connections and reuses them.
# pool_pre_ping tests a connection before use, so a dropped one is replaced.
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    hide_parameters=True,  # keep values such as password hashes out of error logs
    connect_args={"connect_timeout": 5},
)

SessionLocal = sessionmaker(bind=engine)


def get_db():
    """Give a route its own session, and always close it after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
