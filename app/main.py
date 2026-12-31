"""FastAPI application entry point."""

import logging

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers import auth, comments, tasks, users
from app.swagger import swagger_page

logger = logging.getLogger("uvicorn.error")

app = FastAPI(
    title="Task Board",
    version="1.0.0",
    docs_url=None,  # we make this page ourselves, see below
    # Swagger UI keeps you logged in when the page is reloaded.
    swagger_ui_parameters={"persistAuthorization": True},
)


@app.get("/docs", include_in_schema=False)
def docs():
    """Swagger UI with calendars in the date fields."""
    return swagger_page(app)


@app.exception_handler(RequestValidationError)
def validation_error(request, error):
    """Answer 422 without repeating the input, because it may hold a password."""
    details = [
        {"loc": item["loc"], "msg": item["msg"], "type": item["type"]} for item in error.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": details})


# Every endpoint of this project lives under /api/v1.
api_router = APIRouter(prefix="/api/v1")


@api_router.get(
    "/health",
    tags=["Health"],
    responses={503: {"description": "Database unavailable"}},
)
def health(db: Session = Depends(get_db)):
    """Check that the API is running and can reach PostgreSQL."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        # Log only the error type: the full text contains connection details.
        logger.error("Health check failed: %s", type(error).__name__)
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "ok", "database": "connected"}


api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(tasks.router)
api_router.include_router(comments.router)
app.include_router(api_router)
