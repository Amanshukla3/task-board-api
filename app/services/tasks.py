"""Task rules.

SUPER_ADMIN: sees, changes, assigns and deletes every task.
USER: sees and changes only the tasks assigned to them. A task that is shared with
them can be looked at (VIEW) or also changed (EDIT), but not shared further.
Deleted tasks stay in the table, but nobody sees them in the API any more.
"""

from datetime import datetime, time, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload, selectinload

from app.dependencies import TaskListType, forbidden
from app.models import Role, SharePermission, Task, TaskComment, TaskShare, TaskStatus, User
from app.pagination import paginate
from app.services.users import find_user

# A day in the date filters is a day in India, from midnight to midnight.
INDIA = timezone(timedelta(hours=5, minutes=30))

# The reasons in the 403 answers
NOT_YOUR_TASKS = "to see the tasks of other users. You can only see your own"
ONLY_ADMIN_ASSIGNS = "to assign tasks to other users. Only a SUPER_ADMIN may do it"


# Which share permissions are enough for it
CAN_LOOK = (SharePermission.VIEW, SharePermission.EDIT)
CAN_CHANGE = (SharePermission.EDIT,)


def is_admin(user):
    return user.role == Role.SUPER_ADMIN


def choose_person(db, user, key, reason):
    """Return the user meant by "assigned_to". A USER can only choose themselves."""
    if is_admin(user):
        return find_user(db, key)
    if key.lower() in (str(user.id), user.email, user.name.lower()):
        return user
    raise forbidden(reason)


def matches(words):
    """The condition for the filter "search": the words stand anywhere in the task."""
    # autoescape: % and _ are normal characters here, not wildcards.
    in_name = User.name.icontains(words, autoescape=True)
    status_words = words.upper().replace(" ", "_")  # "in progress" -> IN_PROGRESS
    return or_(
        Task.title.icontains(words, autoescape=True),
        Task.description.icontains(words, autoescape=True),
        Task.status.in_([status for status in TaskStatus if status_words in status.name]),
        Task.assignee.has(in_name),
        Task.creator.has(in_name),
    )


def is_name_of_someone_else(db, user, words):
    """True for "atulya" or "aman" (of Aman Shukla), but not for a part such as "at"."""
    if words.lower() in user.name.lower():
        return False
    # Spaces around both, so that only whole words of the name match.
    whole_words = func.concat(" ", User.name, " ").icontains(f" {words} ", autoescape=True)
    query = select(User.id).where(whole_words, User.id != user.id).limit(1)
    return db.scalar(query) is not None


def existing_tasks():
    """All tasks that are not deleted, newest first."""
    # joinedload: read the people in the same query, because their names are shown.
    people = [joinedload(link) for link in (Task.assignee, Task.creator, Task.updater)]
    shared_with = selectinload(Task.shares).options(
        joinedload(TaskShare.user), joinedload(TaskShare.creator)
    )
    comments = selectinload(Task.all_comments).joinedload(TaskComment.creator)
    # A newer task always has a higher id.
    query = select(Task).options(*people, shared_with, comments).order_by(Task.id.desc())
    return query.where(Task.deleted_at.is_(None))


def is_shared(user):
    """The condition for shared tasks: with this user, or with anyone for a SUPER_ADMIN."""
    if is_admin(user):
        return Task.shares.any()
    return Task.shares.any(TaskShare.user_id == user.id)


def tasks_query(db, user, filters, with_shared=False):
    """The tasks this user may see and asked for. The board shows a USER only their own."""
    query = existing_tasks()
    if filters.assigned_to is not None:
        person = choose_person(db, user, filters.assigned_to, NOT_YOUR_TASKS)
        query = query.where(Task.assignee_id == person.id)
    elif not is_admin(user):
        own = Task.assignee_id == user.id
        query = query.where(or_(own, is_shared(user)) if with_shared else own)
    if filters.search is not None:
        query = query.where(matches(filters.search))
        # A USER who looks for another person gets a clear answer, not just an empty list.
        # Own tasks with that name in them (such as created_by) are still shown.
        if (
            not is_admin(user)
            and is_name_of_someone_else(db, user, filters.search)
            and db.scalar(query.limit(1)) is None
        ):
            raise forbidden(NOT_YOUR_TASKS)
    if filters.first_day is not None:
        start = datetime.combine(filters.first_day, time.min, INDIA)  # 00:00
        query = query.where(Task.created_at >= start)
    if filters.last_day is not None:
        end = datetime.combine(filters.last_day, time.max, INDIA)  # 23:59:59.999999
        query = query.where(Task.created_at <= end)
    return query


def list_tasks(db, user, status, list_type, filters, page):
    """Both lists together, or only the one that was chosen in the dropdown."""
    with_shared = list_type != TaskListType.TASKS
    query = tasks_query(db, user, filters, with_shared)
    if status is not None:
        query = query.where(Task.status == status)
    if list_type == TaskListType.SHARED_TASKS:
        query = query.where(is_shared(user))
    return paginate(db, query, page, "total_tasks")


def get_board(db, user, filters, page):
    """The five columns, each with its own page of tasks. Empty columns are shown too."""
    query = tasks_query(db, user, filters)
    lists = {
        status: paginate(db, query.where(Task.status == status), page, "total_tasks")
        for status in TaskStatus
    }
    return {
        "page": page,
        "total_pages": max(found["total_pages"] for found in lists.values()),
        "total_tasks": sum(found["total_tasks"] for found in lists.values()),
        "columns": [
            {"status": status, "count": found["total_tasks"], "tasks": found["items"]}
            for status, found in lists.items()
        ],
    }


def get_task(db, user, task_id, enough=(), **options):
    """Return the task, if it exists, is not deleted and this user may work with it.

    The owner and the SUPER_ADMIN always may. enough says which share permissions
    are fine too. Empty = only the owner and the SUPER_ADMIN.
    """
    task = db.get(Task, task_id, **options)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.assignee_id != user.id and not is_admin(user):
        share = find_share(db, task, user)
        if share is None:
            raise forbidden("to see or change this task. It is not assigned to you")
        if not enough:
            raise forbidden("to share this task. It is only shared with you")
        if share.permission not in enough:
            raise forbidden("to change this task. It is only shared with you to look at")
    if task.deleted_at is not None:
        raise HTTPException(status_code=404, detail="This task is deleted")
    return task


def create_task(db, user, data):
    """Save a new task: for the logged-in user, or for the person in assigned_to."""
    person = user
    if data.assigned_to is not None:
        person = choose_person(db, user, data.assigned_to, ONLY_ADMIN_ASSIGNS)
    task = Task(title=data.title, description=data.description, assignee=person)
    db.add(task)
    db.commit()
    return task


def update_task(db, user, task_id, data):
    # with_for_update locks the row, so two changes at once happen one after the other.
    task = get_task(db, user, task_id, CAN_CHANGE, with_for_update=True)
    # exclude_unset: change only the fields that were really sent.
    changes = data.model_dump(exclude_unset=True)
    if "assigned_to" in changes:
        if not is_admin(user):
            raise forbidden("to assign tasks. Only a SUPER_ADMIN may do it")
        key = changes.pop("assigned_to")
        task.assignee = find_user(db, key) if key is not None else None
        # Whoever has the task now does not need it as a shared task any more.
        share = find_share(db, task, task.assignee) if task.assignee else None
        if share:
            db.delete(share)
    for field, value in changes.items():
        setattr(task, field, value)
    db.commit()
    return task


def change_status(db, user, task_id, status):
    task = get_task(db, user, task_id, CAN_CHANGE, with_for_update=True)
    task.status = status
    db.commit()
    return task


def find_share(db, task, person):
    """The row that says "this task is shared with this person", or None."""
    return db.get(TaskShare, (task.id, person.id))


def share_task(db, user, task_id, key, permission):
    """Share the task. If it is shared with this person already, change the permission."""
    # The lock also makes sure that sharing twice at once cannot go wrong.
    task = get_task(db, user, task_id, with_for_update=True)
    person = find_user(db, key)
    if person.id == task.assignee_id or is_admin(person):
        raise HTTPException(409, f"{person.name} can see and change this task already")
    share = find_share(db, task, person)
    if share is None:
        db.add(TaskShare(task_id=task.id, user_id=person.id, permission=permission))
    elif share.permission != permission:
        share.permission = permission
    else:
        detail = f"This task is shared with {person.name} already ({permission.value})"
        raise HTTPException(409, detail)
    db.commit()
    return task


def stop_sharing_task(db, user, task_id, key):
    task = get_task(db, user, task_id, with_for_update=True)
    person = find_user(db, key)
    share = find_share(db, task, person)
    if share is None:
        raise HTTPException(status_code=404, detail=f"This task is not shared with {person.name}")
    db.delete(share)
    db.commit()
    return task


def delete_task(db, user, task_id):
    """Soft delete: only write down the time. The row stays in the table."""
    task = get_task(db, user, task_id, with_for_update=True)
    task.deleted_at = func.now()
    db.commit()
    return task
