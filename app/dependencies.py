"""Checks that run before a protected route, and the query values that routes share."""

import datetime as dt
from enum import Enum
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Role, User
from app.pagination import PAGE_SIZE
from app.schemas import SearchText, UserKey
from app.security import read_access_token
from app.tracking import remember_user

# auto_error=False: we send our own 401 answer when the token is missing.
bearer_scheme = HTTPBearer(auto_error=False)


def unauthorized(detail):
    """401: we do not know who you are."""
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def forbidden(reason):
    """403: we know who you are, but you may not do this."""
    return HTTPException(status_code=403, detail=f"You are not authorized {reason}")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Return the logged-in user, or answer 401.

    The user is read from the database on every request, so the token of a
    deleted user stops working immediately.
    """
    user_id = read_access_token(credentials.credentials) if credentials else None
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise unauthorized("Not authenticated")
    remember_user(db, user)  # for created_by and updated_by
    return user


def require_super_admin(user: User = Depends(get_current_user)) -> User:
    """For routes that only the SUPER_ADMIN may use."""
    if user.role != Role.SUPER_ADMIN:
        raise forbidden("to do this. Only a SUPER_ADMIN may do it")
    return user


class TaskListType(str, Enum):
    """The two lists of GET /tasks. In Swagger UI this is a dropdown."""

    TASKS = "TASKS"
    SHARED_TASKS = "SHARED_TASKS"


# The id of a row in a path. The limit is the largest number that fits into the id column.
RowId = Annotated[int, Path(ge=1, le=2_147_483_647)]

# The page number, shared by all list routes
Page = Annotated[
    int,
    Query(ge=1, le=1_000_000, description=f"One page shows {PAGE_SIZE}. 2 = the next {PAGE_SIZE}"),
]


class TaskFilters:
    """The filters shared by the task list and the board. All of them can be combined."""

    def __init__(
        self,
        assigned_to: UserKey | None = None,
        search: SearchText | None = Query(
            default=None,
            description="Looks in the title, description, status and the names of the "
            "people (assigned_to, created_by). Capital or small letters do not matter.",
        ),
        date: dt.date | None = Query(default=None, description="Tasks created on this one day"),
        from_date: dt.date | None = Query(default=None, description="First day of a range"),
        to_date: dt.date | None = Query(default=None, description="Last day of a range"),
    ):
        if date and (from_date or to_date):
            raise HTTPException(422, "Use either date, or from_date and to_date")
        if from_date and to_date and from_date > to_date:
            raise HTTPException(422, "from_date must not be after to_date")
        self.assigned_to = assigned_to
        self.search = search
        # One single day is a range that starts and ends on the same day.
        self.first_day = date or from_date
        self.last_day = date or to_date
