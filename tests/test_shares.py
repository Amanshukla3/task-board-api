"""Sharing a task: VIEW = the other person may look at it, EDIT = also change it."""

import pytest
from sqlalchemy import text

from tests.helpers import changed_by, made_by


@pytest.fixture
def task(aman):
    return aman.post("/tasks", {"title": "Aman's task"}).json()


def share(person, task, name, **more):
    return person.post(f"/tasks/{task['id']}/share", {"share_with": name, **more})


def shared(name, permission="VIEW", by="Aman"):
    return (name, permission, by)


def who(task):
    """The people in shared_with, as (name, permission, name of the one who shared it)."""
    return [
        (row["name"], row["permission"], row["shared_by"] and row["shared_by"]["name"])
        for row in task["shared_with"]
    ]


def ids(answer):
    return [row["id"] for row in answer.json()["items"]]


def test_shared_task_can_be_seen(aman, atulya, task):
    url = f"/tasks/{task['id']}"
    assert who(task) == []
    assert atulya.get(url).status_code == 403
    assert atulya.get("/tasks?list_type=SHARED_TASKS").json()["items"] == []

    answer = share(aman, task, "atulya")
    assert answer.status_code == 201
    assert who(answer.json()) == [shared("Atulya")]
    assert atulya.get(url).json() == aman.get(url).json()
    assert ids(atulya.get("/tasks?list_type=SHARED_TASKS")) == [task["id"]]
    # It is in the normal list too, but not on the own board.
    assert ids(atulya.get("/tasks")) == [task["id"]]
    assert atulya.get("/tasks/board").json()["total_tasks"] == 0
    assert aman.get("/tasks?list_type=SHARED_TASKS").json()["items"] == []
    assert who(aman.get("/tasks").json()["items"][0]) == [shared("Atulya")]


def test_viewer_cannot_change_the_task(aman, atulya, account, task):
    aditya = account("Aditya")
    url = f"/tasks/{task['id']}"
    share(aman, task, "Atulya")
    answers = [
        atulya.patch(url, {"title": "Mine now"}),
        atulya.patch(f"{url}/status", {"status": 5}),
        share(atulya, task, "Aditya"),
        atulya.delete(f"{url}/share/Atulya"),
    ]
    for answer in answers:
        assert answer.status_code == 403
        assert "only shared with you" in answer.json()["detail"]
    assert atulya.delete(url).status_code == 403
    assert aditya.get(url).status_code == 403  # not shared with this one
    seen = aman.get(url).json()
    assert (seen["title"], seen["status"]) == ("Aman's task", 1)
    assert who(seen) == [shared("Atulya")]


def test_editor_can_change_the_task(aman, atulya, task):
    url = f"/tasks/{task['id']}"
    answer = share(aman, task, "Atulya", permission="EDIT")
    assert who(answer.json()) == [shared("Atulya", "EDIT")]
    answer = atulya.patch(url, {"title": "Better", "description": "More"})
    assert answer.status_code == 200
    assert atulya.patch(f"{url}/status", {"status": 2}).status_code == 200
    seen = aman.get(url).json()
    assert (seen["title"], seen["description"], seen["status"]) == ("Better", "More", 2)
    # It is still the task of Aman, and one can see who changed it.
    assert (seen["assigned_to"]["name"], changed_by(seen)["name"]) == ("Aman", "Atulya")


def test_editor_cannot_share_assign_or_delete(aman, atulya, account, task):
    account("Aditya")
    url = f"/tasks/{task['id']}"
    share(aman, task, "Atulya", permission="EDIT")
    for answer in (
        share(atulya, task, "Aditya"),
        share(atulya, task, "Atulya", permission="VIEW"),
        atulya.delete(f"{url}/share/Atulya"),
        atulya.patch(url, {"assigned_to": "Atulya"}),
        atulya.patch(url, {"assigned_to": None, "title": "X"}),
        atulya.delete(url),
    ):
        assert answer.status_code == 403
    seen = aman.get(url).json()
    assert (seen["title"], seen["assigned_to"]["name"]) == ("Aman's task", "Aman")
    assert who(seen) == [shared("Atulya", "EDIT")]


def test_permission_can_be_changed(db, aman, atulya, task):
    url = f"/tasks/{task['id']}"
    for permission, code in (("VIEW", 403), ("EDIT", 200), ("VIEW", 403)):
        answer = share(aman, task, "Atulya", permission=permission)
        assert answer.status_code == 201
        assert who(answer.json()) == [shared("Atulya", permission)]
        assert atulya.get(url).status_code == 200
        assert atulya.patch(url, {"title": "New"}).status_code == code
        assert share(aman, task, "Atulya", permission=permission).status_code == 409
    rows = db.execute(text("SELECT permission::text FROM task_shares")).all()
    assert rows == [("VIEW",)]  # still only one row
    aman.delete(f"{url}/share/Atulya")
    assert atulya.patch(url, {"title": "New"}).status_code == 403


def test_every_person_has_their_own_permission(aman, atulya, account, task):
    aditya = account("Aditya")
    share(aman, task, "Atulya", permission="EDIT")
    answer = share(aman, task, "Aditya")
    assert who(answer.json()) == [shared("Atulya", "EDIT"), shared("Aditya")]
    url = f"/tasks/{task['id']}/status"
    assert atulya.patch(url, {"status": 3}).status_code == 200
    assert aditya.patch(url, {"status": 4}).status_code == 403


def test_stop_sharing(aman, atulya, task):
    url = f"/tasks/{task['id']}"
    share(aman, task, "Atulya")
    answer = aman.delete(f"{url}/share/Atulya")
    assert (answer.status_code, answer.json()["shared_with"]) == (200, [])
    assert atulya.get(url).status_code == 403
    assert atulya.get("/tasks?list_type=SHARED_TASKS").json()["items"] == []
    assert aman.delete(f"{url}/share/Atulya").status_code == 404
    assert share(aman, task, "Atulya").status_code == 201  # and again


def test_who_can_be_chosen(admin, aman, atulya, task):
    assert share(aman, task, "Atulya").status_code == 201
    for name in ("Atulya", atulya.email, "Aman", "Boss"):  # they can see it already
        assert share(aman, task, name).status_code == 409
    assert share(aman, task, "Nobody").status_code == 404
    url = f"/tasks/{task['id']}/share"
    for body in (
        {},
        {"share_with": ""},
        {"share_with": "Atulya", "status": 5},
        {"share_with": "Atulya", "permission": "DELETE"},
        {"share_with": "Atulya", "permission": None},
    ):
        assert aman.post(url, body).status_code == 422


def test_only_own_tasks_can_be_shared(admin, aman, atulya, account, task):
    account("Aditya")
    answer = share(atulya, task, "Aditya")
    assert answer.status_code == 403
    assert "not assigned to you" in answer.json()["detail"]
    assert share(aman, {"id": 999999}, "Aditya").status_code == 404
    # The SUPER_ADMIN may share every task.
    assert who(share(admin, task, "Aditya").json()) == [shared("Aditya", by="Boss")]


def test_table_says_who_shared_and_the_task_is_not_changed(db, aman, atulya, task):
    share(aman, task, "Atulya")
    row = db.execute(text("SELECT task_id, user_id, created_by FROM task_shares")).one()
    assert tuple(row) == (task["id"], atulya.id, aman.id)
    seen = aman.get(f"/tasks/{task['id']}").json()
    assert {**seen, "shared_with": [], "total_shared_with": 0} == task


def test_deleted_task_is_not_shared_any_more(admin, aman, atulya, task):
    share(aman, task, "Atulya")
    admin.delete(f"/tasks/{task['id']}")
    assert atulya.get("/tasks?list_type=SHARED_TASKS").json()["items"] == []
    assert atulya.get(f"/tasks/{task['id']}").status_code == 404
    assert share(aman, task, "Atulya").status_code == 404


def test_new_owner_does_not_have_it_as_shared_task(admin, aman, atulya, task):
    share(aman, task, "Atulya")
    answer = admin.patch(f"/tasks/{task['id']}", {"assigned_to": "Atulya"}).json()
    assert (answer["assigned_to"]["name"], answer["shared_with"]) == ("Atulya", [])
    assert atulya.get("/tasks?list_type=SHARED_TASKS").json()["items"] == []
    assert ids(atulya.get("/tasks")) == [task["id"]]
    assert aman.get(f"/tasks/{task['id']}").status_code == 403


def test_deleting_people_cleans_up(db, admin, aman, atulya, account, task):
    account("Aditya")
    share(aman, task, "Atulya")
    share(aman, task, "Aditya")
    assert admin.delete("/users/Atulya").status_code == 204
    assert who(admin.get(f"/tasks/{task['id']}").json()) == [shared("Aditya")]
    # The person who shared it is deleted: the task and the share stay.
    assert admin.delete("/users/Aman").status_code == 204
    assert who(admin.get(f"/tasks/{task['id']}").json()) == [shared("Aditya", by=None)]
    assert db.execute(text("SELECT created_by FROM task_shares")).one()[0] is None


def test_pages(aman, atulya):
    tasks = [aman.post("/tasks", {"title": "Work"}).json() for _ in range(11)]
    for task in tasks:
        share(aman, task, "Atulya")
    tasks.reverse()  # the lists start with the newest task
    assert ids(atulya.get("/tasks?list_type=SHARED_TASKS")) == [task["id"] for task in tasks[:10]]
    second = atulya.get("/tasks?list_type=SHARED_TASKS&page=2")
    assert ids(second) == [tasks[10]["id"]]
    assert (second.json()["total_pages"], second.json()["total_tasks"]) == (2, 11)


def test_admin_shares_every_task(admin, aman, atulya, task):
    # A task of Aman, and one of the SUPER_ADMIN's own
    own = admin.post("/tasks", {"title": "Plan"}).json()
    for each in (task, own):
        url = f"/tasks/{each['id']}"
        for permission, code in (("VIEW", 403), ("EDIT", 200)):
            answer = share(admin, each, "Atulya", permission=permission)
            assert answer.status_code == 201
            assert who(answer.json()) == [shared("Atulya", permission, "Boss")]
            assert atulya.patch(url, {"title": "New"}).status_code == code
        assert who(admin.delete(f"{url}/share/Atulya").json()) == []
    # Aman may not share the task of the SUPER_ADMIN.
    assert share(aman, own, "Atulya").status_code == 403


def test_admin_sees_who_shared_what_with_whom(admin, aman, atulya, account, task):
    aditya = account("Aditya")
    assert admin.get("/tasks?list_type=SHARED_TASKS").json()["items"] == []
    other = atulya.post("/tasks", {"title": "Atulya's task"}).json()
    aman.post("/tasks", {"title": "Not shared"})
    share(aman, task, "Atulya")
    share(admin, task, "Aditya", permission="EDIT")
    share(atulya, other, "Aditya")

    answer = admin.get("/tasks?list_type=SHARED_TASKS").json()
    assert answer["total_tasks"] == 2  # a task with two shares counts once
    assert [(row["title"], who(row)) for row in answer["items"]] == [
        ("Atulya's task", [shared("Aditya", by="Atulya")]),
        ("Aman's task", [shared("Atulya"), shared("Aditya", "EDIT", "Boss")]),
    ]
    # Everybody else still sees only what is shared with them.
    assert ids(aman.get("/tasks?list_type=SHARED_TASKS")) == []
    assert ids(atulya.get("/tasks?list_type=SHARED_TASKS")) == [task["id"]]
    assert ids(aditya.get("/tasks?list_type=SHARED_TASKS")) == [other["id"], task["id"]]

    admin.delete(f"/tasks/{other['id']}")
    aman.delete(f"/tasks/{task['id']}/share/Atulya")
    assert who(admin.get("/tasks?list_type=SHARED_TASKS").json()["items"][0]) == [
        shared("Aditya", "EDIT", "Boss")
    ]
    assert admin.get("/tasks?list_type=SHARED_TASKS").json()["total_tasks"] == 1


def test_one_list_for_own_and_shared_tasks(admin, aman, atulya, account, task):
    aditya = account("Aditya")
    own = atulya.post("/tasks", {"title": "Atulya's task"}).json()
    aman.post("/tasks", {"title": "Not shared"})
    share(aman, task, "Atulya")
    atulya.patch(f"/tasks/{own['id']}/status", {"status": 2})
    for person, query, expected in (
        (atulya, "", [own, task]),  # newest first, own and shared together
        (atulya, "?list_type=SHARED_TASKS", [task]),
        (atulya, "?list_type=TASKS", [own]),
        (atulya, "?assigned_to=Atulya", [own]),
        (atulya, "?status=1", [task]),
        (atulya, "?status=2", [own]),
        (atulya, "?search=aman", [task]),
        (aman, "?list_type=SHARED_TASKS", []),
        (admin, "?list_type=SHARED_TASKS", [task]),
        (aditya, "", []),
    ):
        answer = person.get(f"/tasks{query}")
        assert ids(answer) == [row["id"] for row in expected], query
        assert answer.json()["total_tasks"] == len(expected)
    assert admin.get("/tasks").json()["total_tasks"] == 3
    # For the SUPER_ADMIN the normal list is every task, as before.
    assert admin.get("/tasks?list_type=TASKS").json()["total_tasks"] == 3
    assert atulya.get("/tasks?list_type=OTHER").status_code == 422


def test_people_are_shown_with_id_email_and_name(admin, aman, atulya, task):
    def card(person):
        return {"id": person.id, "email": person.email, "name": person.name}

    share(aman, task, "Atulya", permission="EDIT")
    atulya.patch(f"/tasks/{task['id']}", {"title": "Better"})
    row = {
        "assigned_to": card(aman),
        "shared_with": [{**card(atulya), "permission": "EDIT", "shared_by": card(aman)}],
    }
    board = aman.get("/tasks/board").json()
    for seen in (
        atulya.get(f"/tasks/{task['id']}").json(),
        atulya.get("/tasks").json()["items"][0],
        board["columns"][0]["tasks"][0],
    ):
        assert {key: seen[key] for key in row} == row
        assert (made_by(seen), changed_by(seen)) == (card(aman), card(atulya))

    comment = atulya.post(f"/tasks/{task['id']}/comments", {"comment": "Hello"}).json()
    assert made_by(comment) == card(atulya)
    new = {"name": "Govind", "email": "govind@gmail.com", "password": "Correct-Horse-42"}
    assert made_by(admin.post("/users", new).json()) == card(admin)
    assert made_by(admin.get("/users").json()["items"][-1]) == card(admin)


def test_answers_show_the_row_first_and_who_made_it_last(admin, aman, task):
    who = ["created_and_updated_by", "created_at", "updated_at"]
    user = ["id", "name", "email", "role"]
    comment = aman.post(f"/tasks/{task['id']}/comments", {"comment": "Hello"}).json()
    for answer in (
        aman.get("/auth/me").json(),
        admin.get("/users/Aman").json(),
        admin.get("/users").json()["items"][1],
    ):
        # Nobody made this account through the API, so there is no person to show.
        assert list(answer) == ["user", "created_by", "created_at", "updated_by", "updated_at"]
        assert list(answer["user"]) == user
        assert answer["user"]["id"] == aman.id
    new = {"name": "Govind", "email": "govind@gmail.com", "password": "Correct-Horse-42"}
    assert list(admin.post("/users", new).json()) == ["user"] + who
    assert list(comment) == ["id", "task_id", "comment"] + who
    first = ["id", "title", "description", "status", "assigned_to"]
    lists = ["total_shared_with", "shared_with", "total_comments", "comments"]
    assert list(task) == first + lists + who


def test_same_person_is_shown_only_once(admin, aman, task):
    def card(person):
        return {"id": person.id, "email": person.email, "name": person.name}

    def ending(answer):
        """Everything that stands below the comments in the answer for a task."""
        names = list(answer)
        return {name: answer[name] for name in names[names.index("comments") + 1 :]}

    url = f"/tasks/{task['id']}"
    two_people = ["created_by", "created_at", "updated_by", "updated_at"]
    aman.patch(url, {"title": "Again"})
    for answer in (task, aman.get(url).json()):
        assert list(ending(answer)) == ["created_and_updated_by", "created_at", "updated_at"]
        assert answer["created_and_updated_by"] == card(aman)

    changed = ending(admin.patch(url, {"title": "Better"}).json())
    assert list(changed) == two_people
    assert (changed["created_by"], changed["updated_by"]) == (card(aman), card(admin))
    assert ending(aman.get("/tasks").json()["items"][0]) == changed

    # Nobody is left who made it: both fields are empty, not one shared empty field.
    aman.patch(url, {"title": "Mine"})
    assert admin.delete("/users/Aman").status_code == 204
    left = ending(admin.get(url).json())
    assert list(left) == two_people
    assert (left["created_by"], left["updated_by"]) == (None, None)


def test_task_says_with_how_many_people_it_is_shared(admin, aman, atulya, account, task):
    account("Aditya")
    url = f"/tasks/{task['id']}"
    assert (task["total_shared_with"], task["shared_with"]) == (0, [])
    for count, name in enumerate(("Atulya", "Aditya"), start=1):
        answer = share(aman, task, name).json()
        assert answer["total_shared_with"] == count
        assert who(answer)[-1] == shared(name)
    share(aman, task, "Aditya", permission="EDIT")  # only a new permission, no new person
    for person in (admin, aman, atulya):
        seen = person.get(url).json()
        assert (seen["total_shared_with"], len(seen["shared_with"])) == (2, 2)
    assert aman.delete(f"{url}/share/Atulya").json()["total_shared_with"] == 1
