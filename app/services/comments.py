"""Comment rules.

Everybody who can see a task can write a comment: the owner, the people it is shared with
(VIEW is enough) and the SUPER_ADMIN.
Only the owner and the SUPER_ADMIN read all comments. The others read only their own.
A comment is changed only by the person who wrote it, and deleted by that person or by
the SUPER_ADMIN. This is a soft delete: the row stays in the table.
"""

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.dependencies import forbidden
from app.models import TaskComment
from app.pagination import paginate
from app.services.tasks import CAN_LOOK, get_task, is_admin


def add_comment(db, user, task_id, data):
    task = get_task(db, user, task_id, CAN_LOOK)
    comment = TaskComment(task_id=task.id, comment=data.comment)
    db.add(comment)
    db.commit()
    return comment


def list_comments(db, user, task_id, page):
    """The comments of one task that are not deleted, newest first."""
    task = get_task(db, user, task_id, CAN_LOOK)
    query = (
        select(TaskComment)
        .options(joinedload(TaskComment.creator), joinedload(TaskComment.updater))
        .where(TaskComment.task_id == task.id, TaskComment.deleted_at.is_(None))
        .order_by(TaskComment.id.desc())
    )
    if not task.shows_all_comments_to(user.id):
        query = query.where(TaskComment.created_by_id == user.id)
    return paginate(db, query, page, "total_comments")


def find_comment(db, user, task_id, comment_id):
    """Return the comment of this task, if it exists and is not deleted."""
    task = get_task(db, user, task_id, CAN_LOOK)
    comment = db.get(TaskComment, comment_id, with_for_update=True)
    if comment is None or comment.task_id != task.id:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment.deleted_at is not None:
        raise HTTPException(status_code=404, detail="This comment is deleted")
    return comment


def update_comment(db, user, task_id, comment_id, data):
    """Not even the SUPER_ADMIN may do this: nobody changes the words of someone else."""
    comment = find_comment(db, user, task_id, comment_id)
    if comment.created_by_id != user.id:
        raise forbidden("to change this comment. Only its writer may do it")
    comment.comment = data.comment
    db.commit()
    return comment


def delete_comment(db, user, task_id, comment_id):
    """Soft delete: only write down the time. The row stays in the table."""
    comment = find_comment(db, user, task_id, comment_id)
    if comment.created_by_id != user.id and not is_admin(user):
        raise forbidden("to delete this comment. Only its writer or a SUPER_ADMIN may do it")
    comment.deleted_at = func.now()
    db.commit()
    return comment
