"""Fill in created_by and updated_by in every table, automatically.

The routes and services do not have to do anything for this:
1. get_current_user() calls remember_user() for every logged-in request.
2. Just before SQLAlchemy saves changes, fill_in_who() writes that user's id
   into each new or changed row.
"""

from sqlalchemy import event
from sqlalchemy.orm import Session, object_session


def remember_user(db, user):
    """Note in this request's session who is logged in."""
    db.info["who"] = user.id


def who_is_asking(row):
    """The id of the logged-in user in whose request this row was read, or None."""
    return object_session(row).info.get("who")


@event.listens_for(Session, "before_flush")
def fill_in_who(db, flush_context, instances):
    user_id = db.info.get("who")  # None when a script saves something
    for row in db.new:
        row.created_by_id = user_id
        row.updated_by_id = user_id
    for row in db.dirty:
        if db.is_modified(row):  # loaded and really changed
            row.updated_by_id = user_id
