"""Login and "who am I" routes. There is no sign up: a SUPER_ADMIN makes the accounts."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user, unauthorized
from app.models import User
from app.schemas import LoginRequest, TokenResponse, UserResponse
from app.security import create_access_token
from app.services.users import authenticate_user

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", responses={401: {"description": "Wrong email or password"}})
def login(data: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Check email and password. The answer says who you are, and has your access token."""
    user = authenticate_user(db, data.email, data.password)
    if user is None:
        # Same answer for both reasons, so nobody can find out which emails exist.
        raise unauthorized("Invalid email or password")
    return TokenResponse(
        user_id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        access_token=create_access_token(user.id),
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> UserResponse:
    """Show the logged-in user."""
    return user
