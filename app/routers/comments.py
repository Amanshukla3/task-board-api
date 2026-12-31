"""Comment routes. The rules are in app/services/comments.py."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import Page, RowId, get_current_user
from app.models import User
from app.schemas import CommentDeleted, CommentPage, CommentResponse, CommentWrite
from app.services import comments

router = APIRouter(prefix="/tasks/{task_id}/comments", tags=["Comments"])


@router.post("", status_code=201)
def add_comment(
    task_id: RowId,
    data: CommentWrite,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommentResponse:
    """Write a comment under a task: your own, or one that is shared with you."""
    return comments.add_comment(db, user, task_id, data)


@router.get("")
def list_comments(
    task_id: RowId,
    page: Page = 1,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommentPage:
    """List the comments of a task, newest first, 10 on each page.

    The person who has the task and a SUPER_ADMIN see all of them. If the task is only
    shared with you, you see the ones that you wrote.
    """
    return comments.list_comments(db, user, task_id, page)


@router.patch("/{comment_id}")
def update_comment(
    task_id: RowId,
    comment_id: RowId,
    data: CommentWrite,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommentResponse:
    """Change the text of a comment that you wrote yourself."""
    return comments.update_comment(db, user, task_id, comment_id, data)


@router.delete("/{comment_id}")
def delete_comment(
    task_id: RowId,
    comment_id: RowId,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommentDeleted:
    """Delete a comment: your own, or any comment as SUPER_ADMIN.

    It disappears from the API, but the row stays in the database (soft delete).
    """
    return comments.delete_comment(db, user, task_id, comment_id)
