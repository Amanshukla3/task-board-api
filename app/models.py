"""Database tables written as Python classes (SQLAlchemy 2.x models).

There are four tables: users, tasks, task_shares and task_comments. One user can have many
tasks. A task can be shared with many users, and it can have many comments.
"""

import enum
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    MetaData,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    declared_attr,
    mapped_column,
    relationship,
)

from app.pagination import PAGE_SIZE
from app.tracking import who_is_asking


class Role(enum.Enum):
    SUPER_ADMIN = "SUPER_ADMIN"  # manages users and every task; there is only one
    USER = "USER"  # works on own tasks


# The fixed ("static") id of the SUPER_ADMIN. Normal users get 2, 3, 4 and so on.
SUPER_ADMIN_ID = 1


class TaskStatus(enum.IntEnum):
    """The columns of the board, from left to right.

    The table, the requests and the answers of the API all use the number.
    """

    TODO = 1
    IN_PROGRESS = 2
    DEV_COMPLETED = 3
    IN_TESTING = 4
    DONE = 5


class SharePermission(enum.Enum):
    """What someone may do with a task that is shared with them."""

    VIEW = "VIEW"  # only look at it
    EDIT = "EDIT"  # also change the title, the description and the status


class Base(DeclarativeBase):
    # Predictable constraint names make migrations and error handling easier.
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "ix": "ix_%(table_name)s_%(column_0_name)s",
        }
    )

    # Every table gets these four columns: who and when. The database fills in the
    # times, app/tracking.py fills in the ids (empty when a script made the row).
    # In the tables the columns are called created_by and updated_by.
    created_by_id: Mapped[int | None] = mapped_column(
        "created_by", ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_by_id: Mapped[int | None] = mapped_column(
        "updated_by", ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # The users behind the two ids. declared_attr: every table gets its own link.
    @declared_attr
    def creator(cls) -> Mapped["User | None"]:
        return relationship(foreign_keys=lambda: cls.created_by_id, remote_side=lambda: User.id)

    @declared_attr
    def updater(cls) -> Mapped["User | None"]:
        return relationship(foreign_keys=lambda: cls.updated_by_id, remote_side=lambda: User.id)

    # The table stores ids. The answers of the API show the user behind the id.
    @property
    def created_by(self):
        return self.creator

    @property
    def updated_by(self):
        return self.updater


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        # Id 1 is always the SUPER_ADMIN, and nobody else can have that role.
        CheckConstraint(f"(role = 'SUPER_ADMIN') = (id = {SUPER_ADMIN_ID})", name="super_admin_id"),
        # "Aman" and "aman" count as the same name.
        Index("uq_users_name", text("lower(name)"), unique=True),
        # Only rows with SUPER_ADMIN are in this index, and it is unique,
        # so PostgreSQL itself refuses a second SUPER_ADMIN.
        Index(
            "uq_users_one_super_admin",
            "role",
            unique=True,
            postgresql_where=text("role = 'SUPER_ADMIN'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[Role] = mapped_column(
        Enum(Role, name="user_role"), default=Role.USER, server_default="USER"
    )

    @property
    def user(self):
        """The answers of the API put the details of the user into an object of their own."""
        return self


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (CheckConstraint("status BETWEEN 1 AND 5", name="status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    # A number from TaskStatus, for example 2 = IN_PROGRESS
    status: Mapped[int] = mapped_column(default=TaskStatus.TODO, server_default="1", index=True)
    # SET NULL: when a user is deleted, the work is not lost. The task stays on the
    # board without a person, and the SUPER_ADMIN can assign it to someone else.
    assignee_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Soft delete: empty = a normal task, a time = deleted at that time. The row stays
    # in the table, but the API no longer shows it. updated_by says who deleted it.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # A task points to users three times, so say which column this one uses.
    assignee: Mapped["User | None"] = relationship(foreign_keys=[assignee_id])
    shares: Mapped[list["TaskShare"]] = relationship(
        order_by="TaskShare.user_id", passive_deletes=True
    )
    # Only to read: the comments that are not deleted, newest first.
    all_comments: Mapped[list["TaskComment"]] = relationship(
        primaryjoin="and_(Task.id == TaskComment.task_id, TaskComment.deleted_at.is_(None))",
        order_by="TaskComment.id.desc()",
        viewonly=True,
    )

    @property
    def assigned_to(self):
        """The person who has the task, for the answers of the API."""
        return self.assignee

    @property
    def total_shared_with(self):
        return len(self.shares)

    @property
    def shared_with(self):
        """Who may look at this task, what each of them may do, and who shared it."""
        return [
            {
                "id": share.user.id,
                "email": share.user.email,
                "name": share.user.name,
                "permission": share.permission,
                "shared_by": share.created_by,
            }
            for share in self.shares
        ]

    def shows_all_comments_to(self, user_id):
        """The person who has the task and the SUPER_ADMIN read every comment."""
        return user_id in (self.assignee_id, SUPER_ADMIN_ID)

    @property
    def visible_comments(self):
        """All comments, or only the own ones for somebody the task is shared with."""
        user_id = who_is_asking(self)
        if user_id is None:
            return []
        if self.shows_all_comments_to(user_id):
            return self.all_comments
        return [row for row in self.all_comments if row.created_by_id == user_id]

    @property
    def total_comments(self):
        return len(self.visible_comments)

    @property
    def comments(self):
        """The newest comments and who wrote them. GET /tasks/{task_id}/comments has more."""
        return [
            {
                "id": row.id,
                "comment": row.comment,
                "commented_by": row.created_by,
                "created_at": row.created_at,
            }
            for row in self.visible_comments[:PAGE_SIZE]
        ]


class TaskShare(Base):
    """One row = this task is shared with this user. created_by says who shared it."""

    __tablename__ = "task_shares"

    # CASCADE: when the task or the user is deleted from the table, this row goes too.
    # Both columns together are the key: a task is shared only once with the same person.
    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )

    permission: Mapped[SharePermission] = mapped_column(
        Enum(SharePermission, name="share_permission"),
        default=SharePermission.VIEW,
        server_default="VIEW",
    )

    user: Mapped["User"] = relationship(foreign_keys=[user_id])


class TaskComment(Base):
    """Something that a person wrote under a task. created_by says who."""

    __tablename__ = "task_comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    comment: Mapped[str] = mapped_column(Text)
    # Soft delete, the same as in Task: empty = a normal comment, a time = deleted.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
