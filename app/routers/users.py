"""User management. Every route here is for the SUPER_ADMIN only."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import Page, require_super_admin
from app.models import User
from app.schemas import UserCreate, UserKey, UserPage, UserResponse, UserUpdate
from app.services import users

# The check stands here once, so no route can forget it.
router = APIRouter(
    prefix="/users",
    tags=["Users (SUPER_ADMIN only)"],
    dependencies=[Depends(require_super_admin)],
)


@router.post("", status_code=201, responses={409: {"description": "Email or name is already used"}})
def create_user(data: UserCreate, db: Session = Depends(get_db)) -> UserResponse:
    """Create an account. The new account is always a normal USER."""
    return users.create_user(db, data)


@router.get("")
def list_users(page: Page = 1, db: Session = Depends(get_db)) -> UserPage:
    """List all users, 10 on each page."""
    return users.list_users(db, page)


@router.get("/{user}")
def get_user(user: UserKey, db: Session = Depends(get_db)) -> UserResponse:
    """Show one user."""
    return users.find_user(db, user)


@router.patch("/{user}", responses={409: {"description": "Email or name is already used"}})
def update_user(user: UserKey, data: UserUpdate, db: Session = Depends(get_db)) -> UserResponse:
    """Change the name, email or password of a user. Send only what should change."""
    return users.update_user(db, user, data)


@router.delete("/{user}", status_code=204)
def delete_user(
    user: UserKey,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> None:
    """Delete a user. Their tasks stay on the board, without a person."""
    users.delete_user(db, admin, user)
