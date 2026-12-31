"""Create the one and only SUPER_ADMIN account.

Run from the project folder:
    python -m scripts.create_super_admin

This script is the only way to make a SUPER_ADMIN: the API always creates normal
users. It refuses to run if there is a SUPER_ADMIN already.
"""

import getpass
import sys

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.models import SUPER_ADMIN_ID, Role, User
from app.schemas import UserCreate
from app.security import hash_password


class NotCreated(Exception):
    """A clear reason why the account was not created."""


def check_no_super_admin(db):
    if db.scalar(select(User.id).where(User.role == Role.SUPER_ADMIN)) is not None:
        raise NotCreated("There is a SUPER_ADMIN already. Only one is allowed.")


def create_super_admin(db, name, email, password):
    check_no_super_admin(db)
    try:
        # The same rules as for every other account.
        data = UserCreate(name=name, email=email, password=password)
    except ValidationError as error:
        problem = error.errors()[0]
        raise NotCreated(f"{problem['loc'][0]}: {problem['msg']}") from None

    user = User(
        id=SUPER_ADMIN_ID,
        name=data.name,
        email=data.email,
        password_hash=hash_password(data.password),
        role=Role.SUPER_ADMIN,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise NotCreated("The name or email is already used, or a SUPER_ADMIN exists.") from None
    return user


def main():
    try:
        with SessionLocal() as db:
            check_no_super_admin(db)  # before asking anything
            print("Create the SUPER_ADMIN of the task board.")
            name = input("Name: ")
            email = input("Email: ")
            password = getpass.getpass(
                "New password, 8+ characters with a capital letter, a small letter, "
                "a number and a special character (nothing shows while typing): "
            )
            if password != getpass.getpass("Same password again: "):
                raise NotCreated("The two passwords are different.")
            user = create_super_admin(db, name, email, password)
            print(f"Created SUPER_ADMIN: {user.name} ({user.email}), id {user.id}")
    except NotCreated as error:
        sys.exit(f"STOPPED: {error} Nothing was created.")


if __name__ == "__main__":
    main()
