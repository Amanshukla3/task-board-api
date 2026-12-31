"""User rules: log in, find, create, change and delete accounts."""

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.dependencies import forbidden
from app.models import User
from app.pagination import paginate
from app.security import DUMMY_HASH, hash_password, verify_password

# Unique rule in the database -> what the user is told.
ALREADY_USED = {
    "uq_users_email": "Email is already used",
    "uq_users_name": "Name is already taken. Change it a little, for example add a surname",
}


def authenticate_user(db, email, password):
    """Return the user if email and password are right, otherwise None."""
    user = db.scalar(select(User).where(User.email == email))
    password_ok = verify_password(password, user.password_hash if user else DUMMY_HASH)
    return user if user and password_ok else None


def find_user(db, key):
    """Find a user by id (2), email (aman@gmail.com) or name (Aman)."""
    if key.isascii() and key.isdigit():
        # Longer numbers do not fit into the id column, so they cannot exist.
        user = db.get(User, int(key)) if len(key) < 10 else None
    elif "@" in key:
        user = db.scalar(select(User).where(User.email == key.lower()))
    else:
        user = db.scalar(select(User).where(func.lower(User.name) == func.lower(key)))
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def list_users(db, page):
    return paginate(db, select(User).order_by(User.id), page, "total_users")


def save(db):
    """Commit. A name or email that is already used becomes a clear 409 answer.

    The database itself checks this, so it also works for two requests at once.
    """
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        detail = ALREADY_USED.get(error.orig.diag.constraint_name)
        if detail:
            raise HTTPException(status_code=409, detail=detail) from None
        raise


def create_user(db, data):
    user = User(name=data.name, email=data.email, password_hash=hash_password(data.password))
    db.add(user)
    save(db)
    return user


def update_user(db, key, data):
    user = find_user(db, key)
    # exclude_unset: change only the fields that were really sent.
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "password":
            user.password_hash = hash_password(value)
        else:
            setattr(user, field, value)
    save(db)
    return user


def delete_user(db, admin, key):
    """Delete the account. Its tasks stay on the board, without a person."""
    user = find_user(db, key)
    if user.id == admin.id:
        # Otherwise nobody could manage the board any more.
        raise forbidden("to delete your own account")
    db.delete(user)
    db.commit()
