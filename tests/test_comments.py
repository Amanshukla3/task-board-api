"""Comments under a task: who may read, write and delete them. Deleting is a soft delete."""

import pytest
from sqlalchemy import text

from tests.helpers import changed_by, made_by


@pytest.fixture
def task(aman):
    return aman.post("/tasks", {"title": "Aman's task"}).json()


def share(person, task, name, permission="VIEW"):
    body = {"share_with": name, "permission": permission}
    return person.post(f"/tasks/{task['id']}/share", body)


def write(person, task, comment="Hello"):
    return person.post(f"/tasks/{task['id']}/comments", {"comment": comment})


def read(person, task):
    """(comment, writer) of all comments on the first page."""
    items = person.get(f"/tasks/{task['id']}/comments").json()["items"]
    return [(row["comment"], (made_by(row) or {}).get("name")) for row in items]


@pytest.mark.parametrize("permission", ["VIEW", "EDIT"])
def test_everyone_who_sees_the_task_can_comment(admin, aman, atulya, task, permission):
    share(aman, task, "Atulya", permission)
    answer = write(atulya, task, "  Please add a date ")
    assert answer.status_code == 201
    comment = answer.json()
    assert (comment["comment"], comment["task_id"]) == ("Please add a date", task["id"])
    assert made_by(comment)["name"] == changed_by(comment)["name"] == "Atulya"
    write(aman, task, "Done")
    write(admin, task, "Good")
    for person in (admin, aman):
        assert read(person, task) == [
            ("Good", "Boss"),
            ("Done", "Aman"),
            ("Please add a date", "Atulya"),
        ]
    # The task is only shared with Atulya, so he reads only what he wrote himself.
    assert read(atulya, task) == [("Please add a date", "Atulya")]
    # The task itself is not changed by a comment.
    assert aman.get(f"/tasks/{task['id']}").json()["updated_at"] == task["updated_at"]


def test_others_cannot_read_write_or_delete_comments(aman, atulya, account, task):
    aditya = account("Aditya")
    share(aman, task, "Atulya")
    url = f"/tasks/{task['id']}/comments"
    comment = write(atulya, task).json()
    for answer in (
        aditya.get(url),
        write(aditya, task),
        aditya.delete(f"{url}/{comment['id']}"),
    ):
        assert answer.status_code == 403
        assert "not authorized to see or change this task" in answer.json()["detail"]
    # The same after the task is not shared any more. The comment stays for the others.
    aman.delete(f"/tasks/{task['id']}/share/Atulya")
    assert atulya.get(url).status_code == write(atulya, task).status_code == 403
    assert atulya.delete(f"{url}/{comment['id']}").status_code == 403
    assert read(aman, task) == [("Hello", "Atulya")]


def test_who_can_delete_a_comment(admin, aman, atulya, task):
    share(aman, task, "Atulya", "EDIT")
    url = f"/tasks/{task['id']}/comments"
    by_aman, by_atulya = write(aman, task, "A").json(), write(atulya, task, "B").json()
    for person, comment in ((aman, by_atulya), (atulya, by_aman)):
        answer = person.delete(f"{url}/{comment['id']}")
        assert answer.status_code == 403
        assert "not authorized to delete this comment" in answer.json()["detail"]
    assert atulya.delete(f"{url}/{by_atulya['id']}").status_code == 200
    assert read(aman, task) == [("A", "Aman")]
    assert admin.delete(f"{url}/{by_aman['id']}").status_code == 200
    assert read(aman, task) == []


def test_deleted_comment_is_hidden_but_stays_in_the_table(db, admin, aman, task):
    comment, kept = write(aman, task, "Old").json(), write(aman, task, "Kept").json()
    url = f"/tasks/{task['id']}/comments/{comment['id']}"
    answer = admin.delete(url).json()
    assert (answer["message"], answer["id"]) == ("Comment deleted", comment["id"])
    assert answer["comment"] == "Old" and answer["deleted_at"]

    for person in (admin, aman):
        assert read(person, task) == [("Kept", "Aman")]
        again = person.delete(url)
        assert (again.status_code, again.json()) == (404, {"detail": "This comment is deleted"})
    assert aman.get(f"/tasks/{task['id']}/comments").json()["total_comments"] == 1

    columns = "comment, deleted_at, created_by, updated_by"
    query = text(f"SELECT {columns} FROM task_comments WHERE id = :id")
    row = db.execute(query, {"id": comment["id"]}).one()
    assert (row.comment, row.created_by, row.updated_by) == ("Old", aman.id, admin.id)
    assert row.deleted_at is not None
    assert db.execute(query, {"id": kept["id"]}).one().deleted_at is None


def test_comment_belongs_to_its_task(aman, task):
    other = aman.post("/tasks", {"title": "Other"}).json()
    comment = write(aman, task).json()
    assert read(aman, other) == []
    wrong = aman.delete(f"/tasks/{other['id']}/comments/{comment['id']}")
    assert (wrong.status_code, wrong.json()) == (404, {"detail": "Comment not found"})
    assert aman.delete(f"/tasks/{task['id']}/comments/999999").status_code == 404
    assert read(aman, task) == [("Hello", "Aman")]


def test_comments_of_missing_and_deleted_tasks(db, admin, aman, task):
    write(aman, task)
    assert write(aman, {"id": 999999}).status_code == 404
    admin.delete(f"/tasks/{task['id']}")
    assert write(aman, task).status_code == 404
    assert aman.get(f"/tasks/{task['id']}/comments").status_code == 404
    assert db.scalar(text("SELECT count(*) FROM task_comments")) == 1


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"comment": "  "},
        {"comment": None},
        {"comment": "x" * 1001},
        {"comment": "a\x00b"},
        {"comment": "A", "task_id": 5},
    ],
)
def test_wrong_comment(aman, task, body):
    assert aman.post(f"/tasks/{task['id']}/comments", body).status_code == 422


def test_comment_pages(aman, task):
    for number in range(11):
        write(aman, task, f"Comment {number}")
    url = f"/tasks/{task['id']}/comments"
    first, second = (aman.get(f"{url}?page={page}").json() for page in (1, 2))
    seen = [row["comment"] for row in first["items"] + second["items"]]
    assert seen == [f"Comment {number}" for number in range(10, -1, -1)]
    assert [len(first["items"]), len(second["items"])] == [10, 1]
    assert (second["total_pages"], second["total_comments"]) == (2, 11)
    assert aman.get(f"{url}?page=0").status_code == 422


def test_comments_stay_when_the_writer_is_deleted(admin, aman, atulya, task):
    share(aman, task, "Atulya")
    write(atulya, task, "From Atulya")
    assert admin.delete("/users/Atulya").status_code == 204
    assert read(aman, task) == [("From Atulya", None)]


def test_task_shows_the_comments_of_all_people(admin, aman, atulya, account, task):
    """Abhijeet's case: one task, shared with two people, and both write a comment."""
    aditya = account("Aditya")
    url = f"/tasks/{task['id']}"
    assert (task["comments"], task["total_comments"]) == ([], 0)
    share(aman, task, "Atulya")
    share(aman, task, "Aditya")
    for person, words in ((atulya, "Add a date"), (aditya, "Looks good")):
        write(person, task, words)
    board = {"/tasks/board": lambda answer: answer["columns"][0]["tasks"][0]}
    by_atulya, by_aditya = (atulya, "Add a date"), (aditya, "Looks good")
    shared_list = "/tasks?list_type=SHARED_TASKS"
    for person, path, expected in (
        # The owner and the SUPER_ADMIN see who wrote what ...
        (aman, url, [by_aditya, by_atulya]),
        (aman, "/tasks", [by_aditya, by_atulya]),
        (aman, "/tasks/board", [by_aditya, by_atulya]),
        (admin, url, [by_aditya, by_atulya]),
        (admin, shared_list, [by_aditya, by_atulya]),
        # ... the others only see their own comment.
        (atulya, url, [by_atulya]),
        (atulya, shared_list, [by_atulya]),
        (aditya, url, [by_aditya]),
    ):
        answer = person.get(path).json()
        seen = board[path](answer) if path in board else answer.get("items", [answer])[0]
        assert seen["total_comments"] == len(expected)
        assert [(row["comment"], row["commented_by"]) for row in seen["comments"]] == [
            (words, {"id": writer.id, "email": writer.email, "name": writer.name})
            for writer, words in expected
        ]
    # Also in the answer of a change. A deleted comment is gone here too.
    first = aman.get(url).json()["comments"][0]
    assert aditya.delete(f"{url}/comments/{first['id']}").status_code == 200
    changed = aman.patch(f"{url}/status", {"status": 2}).json()
    assert [row["comment"] for row in changed["comments"]] == ["Add a date"]
    assert changed["total_comments"] == 1
    assert admin.delete("/users/Atulya").status_code == 204
    assert aman.get(url).json()["comments"][0]["commented_by"] is None


def test_task_shows_only_its_own_newest_ten_comments(aman, task):
    other = aman.post("/tasks", {"title": "Other"}).json()
    for number in range(12):
        write(aman, task, f"Comment {number}")
    write(aman, other, "Elsewhere")
    seen = aman.get(f"/tasks/{task['id']}").json()
    newest = [f"Comment {number}" for number in range(11, 1, -1)]
    assert [row["comment"] for row in seen["comments"]] == newest
    assert seen["total_comments"] == 12
    listed = {row["id"]: row["total_comments"] for row in aman.get("/tasks").json()["items"]}
    assert listed == {task["id"]: 12, other["id"]: 1}


def test_more_tasks_and_comments_do_not_need_more_queries(aman, atulya):
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    def count():
        seen = []
        listener = lambda *args: seen.append(args[2])  # noqa: E731
        event.listen(Engine, "before_cursor_execute", listener)
        try:
            assert aman.get("/tasks").status_code == 200
        finally:
            event.remove(Engine, "before_cursor_execute", listener)
        return len(seen)

    def add():
        row = aman.post("/tasks", {"title": "T"}).json()
        share(aman, row, "Atulya")
        write(atulya, row), write(aman, row)

    add()
    one = count()
    for _ in range(4):
        add()
    assert count() == one


def test_every_answer_hides_the_comments_of_others(aman, atulya, account, task):
    """Also the answers of a change by someone with EDIT, and the list and its number."""
    aditya = account("Aditya")
    share(aman, task, "Atulya", permission="EDIT")
    share(aman, task, "Aditya")
    write(aman, task, "Secret of Aman"), write(aditya, task, "Secret of Aditya")
    url = f"/tasks/{task['id']}"
    for answer in (
        atulya.get(url),
        atulya.get("/tasks"),
        atulya.patch(url, {"title": "New"}),
        atulya.patch(f"{url}/status", {"status": 2}),
        atulya.get(f"{url}/comments"),
    ):
        assert answer.status_code == 200
        assert "Secret" not in answer.text
    assert atulya.get(f"{url}/comments").json()["total_comments"] == 0


def test_new_owner_reads_all_comments(admin, aman, atulya, task):
    share(aman, task, "Atulya")
    write(aman, task, "From Aman"), write(atulya, task, "From Atulya")
    assert len(read(atulya, task)) == 1
    admin.patch(f"/tasks/{task['id']}", {"assigned_to": "Atulya"})
    assert read(atulya, task) == [("From Atulya", "Atulya"), ("From Aman", "Aman")]


def test_writer_changes_own_comment(db, aman, atulya, task):
    share(aman, task, "Atulya")  # VIEW is enough to change the own comment
    comment, other = write(atulya, task, "Old").json(), write(atulya, task, "Other").json()
    url = f"/tasks/{task['id']}/comments/{comment['id']}"
    answer = atulya.patch(url, {"comment": "  New "})
    assert answer.status_code == 200
    assert (answer.json()["id"], answer.json()["comment"]) == (comment["id"], "New")
    assert made_by(answer.json())["name"] == changed_by(answer.json())["name"] == "Atulya"
    assert read(aman, task) == [("Other", "Atulya"), ("New", "Atulya")]
    seen = aman.get(f"/tasks/{task['id']}").json()
    assert [row["comment"] for row in seen["comments"]] == ["Other", "New"]
    query = text("SELECT comment FROM task_comments WHERE id = :id")
    assert db.scalar(query, {"id": comment["id"]}) == "New"
    assert db.scalar(query, {"id": other["id"]}) == "Other"


def test_nobody_changes_the_comment_of_someone_else(admin, aman, atulya, account, task):
    aditya = account("Aditya")
    share(aman, task, "Atulya", permission="EDIT")
    comment = write(atulya, task, "Mine").json()
    url = f"/tasks/{task['id']}/comments/{comment['id']}"
    for person, reason in (
        (admin, "change this comment"),
        (aman, "change this comment"),
        (aditya, "see or change this task"),
    ):
        answer = person.patch(url, {"comment": "Changed"})
        assert answer.status_code == 403
        assert f"not authorized to {reason}" in answer.json()["detail"]
    # Also not the writer, when the task is not shared with them any more.
    aman.delete(f"/tasks/{task['id']}/share/Atulya")
    assert atulya.patch(url, {"comment": "Changed"}).status_code == 403
    assert read(aman, task) == [("Mine", "Atulya")]


def test_change_of_missing_deleted_or_wrong_comment(aman, task):
    comment = write(aman, task).json()
    other = aman.post("/tasks", {"title": "Other"}).json()
    url = f"/tasks/{task['id']}/comments"
    new = {"comment": "New"}
    assert aman.patch(f"{url}/999999", new).status_code == 404
    assert aman.patch(f"/tasks/{other['id']}/comments/{comment['id']}", new).status_code == 404
    for body in ({}, {"comment": " "}, {"comment": None}, {"comment": "x" * 1001}):
        assert aman.patch(f"{url}/{comment['id']}", body).status_code == 422
    aman.delete(f"{url}/{comment['id']}")
    answer = aman.patch(f"{url}/{comment['id']}", new)
    assert (answer.status_code, answer.json()) == (404, {"detail": "This comment is deleted"})
