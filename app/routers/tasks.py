"""Task board routes. The rules about whose task it is are in app/services/tasks.py."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import (
    Page,
    RowId,
    TaskFilters,
    TaskListType,
    get_current_user,
    require_super_admin,
)
from app.models import TaskStatus, User
from app.schemas import (
    NEW_TASK_EXAMPLES,
    SHARE_EXAMPLES,
    STATUS_HELP,
    BoardResponse,
    StatusUpdate,
    TaskCreate,
    TaskDeleted,
    TaskPage,
    TaskResponse,
    TaskShareWith,
    TaskUpdate,
    UserKey,
)
from app.services import tasks

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.post("", status_code=201)
def create_task(
    data: Annotated[TaskCreate, Body(openapi_examples=NEW_TASK_EXAMPLES)],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    """Create a task. It starts in 1 = TODO.

    The task is for yourself. Only a SUPER_ADMIN can give it to someone else, with
    `assigned_to`.
    """
    return tasks.create_task(db, user, data)


@router.get("")
def list_tasks(
    status: TaskStatus | None = Query(default=None, description=STATUS_HELP),
    list_type: TaskListType | None = Query(
        default=None,
        description="TASKS = the normal list, SHARED_TASKS = only shared tasks, "
        "empty = both together",
    ),
    filters: TaskFilters = Depends(),
    page: Page = 1,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskPage:
    """List tasks, newest first, 10 on each page.

    A SUPER_ADMIN sees all of them. A USER sees their own and those that others have
    shared with them. `shared_with` says who shared a task with whom, and what they may
    do: VIEW = only look, EDIT = also change it.

    One day: `date`. Several days: `from_date` and `to_date`. Any words: `search`.
    """
    return tasks.list_tasks(db, user, status, list_type, filters, page)


# "/board" must stand above "/{task_id}", otherwise they would be read as an id.
@router.get("/board")
def show_board(
    filters: TaskFilters = Depends(),
    page: Page = 1,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BoardResponse:
    """Show the board. Its columns are the statuses:
    1 = TODO, 2 = IN_PROGRESS, 3 = DEV_COMPLETED, 4 = IN_TESTING, 5 = DONE.

    A SUPER_ADMIN sees all tasks, or those of one person with `assigned_to`.
    A USER sees only their own. Every column shows 10 tasks on each page.
    """
    return tasks.get_board(db, user, filters, page)


@router.get("/{task_id}")
def get_task(
    task_id: RowId,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    """Show one task: your own, or one that is shared with you."""
    return tasks.get_task(db, user, task_id, tasks.CAN_LOOK)


@router.patch("/{task_id}")
def update_task(
    task_id: RowId,
    data: TaskUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    """Change the title or the description. Send only what should change.

    A SUPER_ADMIN can also send `assigned_to`, to give the task to someone else.
    """
    return tasks.update_task(db, user, task_id, data)


@router.patch(
    "/{task_id}/status",
    description=f"Move a task to another column of the board: {STATUS_HELP}",
)
def change_status(
    task_id: RowId,
    data: StatusUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    return tasks.change_status(db, user, task_id, data.status)


@router.post(
    "/{task_id}/share",
    status_code=201,
    responses={409: {"description": "This person has this permission already"}},
)
def share_task(
    task_id: RowId,
    data: Annotated[TaskShareWith, Body(openapi_examples=SHARE_EXAMPLES)],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    """Share your task with another user.

    `VIEW`: they can only look at it. `EDIT`: they can also change the title, the
    description and the status. Share it again to change the permission.
    """
    return tasks.share_task(db, user, task_id, data.share_with, data.permission)


@router.delete("/{task_id}/share/{user}")
def stop_sharing_task(
    task_id: RowId,
    user: UserKey,
    me: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    """Stop sharing your task with this user."""
    return tasks.stop_sharing_task(db, me, task_id, user)


@router.delete("/{task_id}")
def delete_task(
    task_id: RowId,
    user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> TaskDeleted:
    """Delete a task. SUPER_ADMIN only.

    It disappears from the API, but the row stays in the database (soft delete).
    """
    return tasks.delete_task(db, user, task_id)
