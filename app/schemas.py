"""Shapes of the JSON that the API accepts and returns."""

from datetime import datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_serializer,
    model_validator,
)

from app.models import Role, SharePermission, TaskStatus


def no_null_character(value):
    # PostgreSQL text cannot store this character.
    if "\x00" in value:
        raise ValueError("Null characters are not allowed")
    return value


def check_name(value):
    """A user can be chosen by name, email or id, so a name must not look like the others."""
    if "@" in value or "/" in value:
        raise ValueError("A name cannot contain @ or /")
    if not any(character.isalpha() for character in value):
        raise ValueError("A name must contain at least one letter")
    return value


# Accounts can only use these email providers.
ALLOWED_EMAIL_DOMAINS = (
    "gmail.com",
    "hotmail.com",
    "outlook.com",
    "yahoo.com",
    "yahoo.in",
    "yahoo.co.in",
    "yahoo.com.in",
)


def allowed_domain(email):
    if email.rsplit("@", 1)[1] not in ALLOWED_EMAIL_DOMAINS:
        raise ValueError(f"Email must end with one of: {', '.join(ALLOWED_EMAIL_DOMAINS)}")
    return email


def strong_password(password):
    """Say everything that is missing at once, not one thing after the other."""
    missing = []
    if not any(character.isupper() for character in password):
        missing.append("a capital letter")
    if not any(character.islower() for character in password):
        missing.append("a small letter")
    if not any(character.isdigit() for character in password):
        missing.append("a number")
    if all(character.isalnum() or character.isspace() for character in password):
        missing.append("a special character such as @ or #")
    if missing:
        raise ValueError(f"Password needs {', '.join(missing)}")
    return password


Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=120),
    AfterValidator(no_null_character),
    AfterValidator(check_name),
]
# Lowercase, so Aman@Example.com and aman@example.com are the same account.
Email = Annotated[EmailStr, Field(max_length=254), AfterValidator(str.lower)]
# For new and changed accounts. Login only compares, so it does not use these rules.
AccountEmail = Annotated[Email, AfterValidator(allowed_domain)]
Password = Annotated[str, Field(min_length=8, max_length=128), AfterValidator(strong_password)]
Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(no_null_character),
]
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=2000),
    AfterValidator(no_null_character),
]
CommentText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=1000),
    AfterValidator(no_null_character),
]
# Chooses a user that already exists, for example: Aman, aman@gmail.com or 2
UserKey = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=254),
    AfterValidator(no_null_character),
    Field(description="Name, email or id of the user", examples=["Aman"]),
]
# Words to look for in the tasks
SearchText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(no_null_character),
]


class RequestModel(BaseModel):
    """Base for request bodies: unknown fields (such as "role") are refused."""

    model_config = ConfigDict(extra="forbid")


def swagger_example(**fields):
    """The text that Swagger UI puts into the request box."""
    return ConfigDict(json_schema_extra={"examples": [fields]})


class Person(BaseModel):
    """A user, wherever one is shown in an answer. Never the password or the token."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(examples=[2])
    email: str = Field(examples=["aman@gmail.com"])
    name: str = Field(examples=["Aman"])


class RowResponse(BaseModel):
    """Base for answers that are read directly from a database row.

    Every answer ends with created_by, created_at, updated_by and updated_at. When one
    person did both, that person is shown only once, as created_and_updated_by.
    """

    model_config = ConfigDict(from_attributes=True)

    @model_serializer(mode="wrap")
    def show_same_person_once(self, make_json):
        answer = make_json(self)
        person = answer["created_by"]
        if person is None or person != answer["updated_by"]:
            return answer
        del answer["created_by"], answer["updated_by"]
        times = {name: answer.pop(name) for name in ("created_at", "updated_at")}
        return {**answer, "created_and_updated_by": person, **times}


# ---------- Login ----------


class LoginRequest(RequestModel):
    email: Email = Field(examples=["admin@gmail.com"])
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    message: str = "Login successful"
    user_id: int  # 1 is always the SUPER_ADMIN
    name: str
    email: str
    role: Role
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


# ---------- Users ----------


class UserCreate(RequestModel):
    # The empty password is refused, so the admin has to choose a real one.
    model_config = swagger_example(name="Aman", email="aman@gmail.com", password="")

    # There is no role here: every account made through the API is a normal USER.
    name: Name
    email: AccountEmail
    password: Password


class UserUpdate(RequestModel):
    """Send only what should change: name, email or password."""

    # Only the name, so that nobody changes a password by accident.
    model_config = swagger_example(name="Aman")

    name: Name | None = None
    email: AccountEmail | None = None
    password: Password | None = None

    @model_validator(mode="after")
    def check_something_was_sent(self):
        sent = self.model_dump(exclude_unset=True)
        if not sent or None in sent.values():
            raise ValueError("Send a name, an email or a password. They cannot be null.")
        return self


class UserDetails(BaseModel):
    """Safe user details: no password hash."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: Role


class UserResponse(RowResponse):
    """The user in one object, and below it who made and changed this account."""

    user: UserDetails
    created_by: Person | None  # null: this user was deleted
    created_at: datetime
    updated_by: Person | None
    updated_at: datetime


class UserPage(BaseModel):
    """One page of the list of users."""

    page: int
    total_pages: int
    total_users: int  # on all pages together
    items: list[UserResponse]


# ---------- Tasks ----------


class TaskCreate(RequestModel):
    """Without assigned_to the task is for the logged-in user."""

    title: Title
    description: Description = ""
    assigned_to: UserKey | None = None  # only a SUPER_ADMIN may choose someone else


# What stands in the box of Swagger. app/swagger.py shows the one for the role that is
# logged in.
NEW_TASK_EXAMPLES = {
    Role.USER.value: {"value": {"title": "Read the FastAPI docs", "description": ""}},
    Role.SUPER_ADMIN.value: {
        "value": {
            "title": "Create the update API",
            "description": "",
            "assigned_to": "Aman",
        }
    },
}


class TaskUpdate(RequestModel):
    """Send only what should change: title, description or assigned_to."""

    model_config = swagger_example(title="Create the update API")

    title: Title | None = None
    description: Description | None = None
    assigned_to: UserKey | None = None  # null takes the task away from the person

    @model_validator(mode="after")
    def check_something_was_sent(self):
        sent = self.model_dump(exclude_unset=True)
        if not sent:
            raise ValueError("Send a title, a description or assigned_to.")
        if sent.get("title", "") is None or sent.get("description", "") is None:
            raise ValueError("The title and the description cannot be null.")
        return self


# "1 = TODO, 2 = IN_PROGRESS, ...", shown in Swagger
STATUS_HELP = ", ".join(f"{status.value} = {status.name}" for status in TaskStatus)


class StatusUpdate(RequestModel):
    status: TaskStatus = Field(examples=[2], description=STATUS_HELP)


class TaskShareWith(RequestModel):
    """Who gets the task, and what they may do with it."""

    share_with: UserKey
    permission: SharePermission = SharePermission.VIEW


# The two choices in the "Examples" box of Swagger
SHARE_EXAMPLES = {
    "VIEW: only look at it": {"value": {"share_with": "Atulya", "permission": "VIEW"}},
    "EDIT: also change it": {"value": {"share_with": "Atulya", "permission": "EDIT"}},
}


class SharedWith(Person):
    """Who may look at the task, what they may do, and who shared it with them."""

    permission: SharePermission
    shared_by: Person | None


class TaskCommentShown(BaseModel):
    """A comment inside the answer of its task."""

    id: int
    comment: str = Field(examples=["Please add the date to the title"])
    commented_by: Person | None  # null: this user was deleted
    created_at: datetime


class TaskResponse(RowResponse):
    id: int
    title: str
    description: str
    status: TaskStatus = Field(examples=[1], description=STATUS_HELP)
    assigned_to: Person | None
    total_shared_with: int  # how many people
    shared_with: list[SharedWith]
    total_comments: int
    comments: list[TaskCommentShown]  # the newest 10
    created_by: Person | None  # null: this user was deleted
    created_at: datetime
    updated_by: Person | None
    updated_at: datetime


class TaskPage(BaseModel):
    """One page of a list of tasks."""

    page: int
    total_pages: int
    total_tasks: int  # on all pages together
    items: list[TaskResponse]


class TaskDeleted(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    message: str = "Task deleted"
    id: int
    title: str
    deleted_at: datetime


class BoardColumn(BaseModel):
    status: TaskStatus = Field(examples=[1], description=STATUS_HELP)
    count: int  # on all pages together
    tasks: list[TaskResponse]


class BoardResponse(BaseModel):
    page: int
    total_pages: int
    total_tasks: int
    columns: list[BoardColumn]


# ---------- Comments ----------


class CommentWrite(RequestModel):
    """For a new comment and for the new text of an old one."""

    comment: CommentText = Field(examples=["Please add the date to the title"])


class CommentResponse(RowResponse):
    id: int
    task_id: int
    comment: str
    created_by: Person | None  # null: this user was deleted
    created_at: datetime
    updated_by: Person | None
    updated_at: datetime


class CommentPage(BaseModel):
    """One page of the comments of a task."""

    page: int
    total_pages: int
    total_comments: int  # on all pages together
    items: list[CommentResponse]


class CommentDeleted(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    message: str = "Comment deleted"
    id: int
    comment: str
    deleted_at: datetime
