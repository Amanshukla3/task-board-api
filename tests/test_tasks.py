"""Tasks, statuses, the board, and who may do what."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.helpers import changed_by, made_by

STATUSES = ["TODO", "IN_PROGRESS", "DEV_COMPLETED", "IN_TESTING", "DONE"]
# The table, the requests and the answers use the numbers 1 to 5.
NUMBER = {name: number for number, name in enumerate(STATUSES, start=1)}


def counts(board):
    return {column["status"]: column["count"] for column in board["columns"]}


def test_admin_assigns_a_task(admin, aman):
    body = {"title": " Create API ", "description": "CRUD", "assigned_to": "aman"}
    answer = admin.post("/tasks", body)
    assert answer.status_code == 201
    task = answer.json()
    assert (task["title"], task["status"]) == ("Create API", 1)
    assert (task["assigned_to"]["name"], made_by(task)["name"]) == ("Aman", "Boss")
    assert [row["id"] for row in aman.get("/tasks").json()["items"]] == [task["id"]]


def test_admin_gives_a_task_to_someone_else(admin, aman, atulya):
    task = admin.post("/tasks", {"title": "Move", "assigned_to": "Atulya"}).json()
    url = f"/tasks/{task['id']}"
    assert aman.get(url).status_code == 403

    assert admin.patch(url, {"assigned_to": aman.email}).json()["assigned_to"]["name"] == "Aman"
    assert aman.get(url).status_code == 200
    assert atulya.get(url).status_code == 403
    assert admin.patch(url, {"assigned_to": None}).json()["assigned_to"] is None


def test_assign_needs_a_person_who_exists(admin):
    body = {"title": "X", "assigned_to": "Ghost"}
    assert admin.post("/tasks", body).status_code == 404
    assert admin.post("/tasks", {"title": "X", "assigned_to": ""}).status_code == 422
    assert admin.get("/tasks").json()["items"] == []


def test_user_cannot_assign(aman, atulya, admin):
    # "Ghost" does not exist, but a USER gets the same answer and does not learn that.
    for key in ("Atulya", atulya.email, str(atulya.id), "Boss", "Ghost"):
        answer = aman.post("/tasks", {"title": "X", "assigned_to": key})
        assert answer.status_code == 403
        assert "not authorized to assign tasks to other users" in answer.json()["detail"]
    assert admin.get("/tasks").json()["items"] == []


def test_everyone_creates_own_tasks(admin, aman):
    for person in (admin, aman):
        assert person.post("/tasks", {"title": "Mine"}).json()["assigned_to"]["name"] == person.name
        # The own name, email or id is fine too.
        for key in (None, person.name, person.email, str(person.id)):
            answer = person.post("/tasks", {"title": "Mine", "assigned_to": key})
            assert answer.status_code == 201
            assert answer.json()["assigned_to"]["name"] == person.name


def test_there_is_only_one_route_to_create_tasks(client, admin):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/tasks/assign" not in paths
    assert admin.post("/tasks/assign", {"title": "X"}).status_code == 405


def test_user_updates_own_task(aman):
    task = aman.post("/tasks", {"title": "Old", "description": "Keep"}).json()
    answer = aman.patch(f"/tasks/{task['id']}", {"title": "New"}).json()
    assert (answer["title"], answer["description"]) == ("New", "Keep")


@pytest.mark.parametrize("status", STATUSES)
def test_user_changes_status_and_admin_sees_it(admin, aman, status):
    task = admin.post("/tasks", {"title": "Work", "assigned_to": "Aman"}).json()
    answer = aman.patch(f"/tasks/{task['id']}/status", {"status": NUMBER[status]})
    assert answer.status_code == 200
    seen = admin.get(f"/tasks/{task['id']}").json()
    assert answer.json()["status"] == seen["status"] == NUMBER[status]
    if status != "TODO":  # saving the same status changes nothing
        assert changed_by(seen)["name"] == "Aman"


def test_status_filter_uses_numbers(aman):
    for status in STATUSES:
        task = aman.post("/tasks", {"title": status}).json()
        aman.patch(f"/tasks/{task['id']}/status", {"status": NUMBER[status]})
    for number in range(1, len(STATUSES) + 1):
        found = aman.get(f"/tasks?status={number}").json()["items"]
        assert [task["status"] for task in found] == [number]
    for wrong in ("0", "6", "TODO"):
        assert aman.get(f"/tasks?status={wrong}").status_code == 422


def test_table_stores_the_number_of_the_status(db, aman):
    task = aman.post("/tasks", {"title": "Work"}).json()
    query = text("SELECT status FROM tasks")
    assert (task["status"], db.scalar(query)) == (1, 1)
    for number in NUMBER.values():
        answer = aman.patch(f"/tasks/{task['id']}/status", {"status": number}).json()
        assert (answer["status"], db.scalar(query)) == (number, number)


def test_database_refuses_an_unknown_status_number(db):
    with pytest.raises(IntegrityError, match="ck_tasks_status"):
        db.execute(text("INSERT INTO tasks (title, status) VALUES ('X', 6)"))


def test_unknown_status(aman):
    task = aman.post("/tasks", {"title": "Work"}).json()
    for wrong in (0, 6, "OK", "DONE", None):
        answer = aman.patch(f"/tasks/{task['id']}/status", {"status": wrong})
        assert answer.status_code == 422


def test_user_cannot_touch_the_tasks_of_others(aman, atulya, admin):
    url = f"/tasks/{atulya.post('/tasks', {'title': 'Private'}).json()['id']}"
    answers = [
        aman.get(url),
        aman.patch(url, {"title": "Mine now"}),
        aman.patch(f"{url}/status", {"status": NUMBER["DONE"]}),
        aman.delete(url),
        aman.get("/tasks?assigned_to=Atulya"),
        aman.get("/tasks/board?assigned_to=Atulya"),
    ]
    assert [answer.status_code for answer in answers] == [403] * 6
    task = admin.get(url).json()
    assert (task["title"], task["status"]) == ("Private", 1)


def test_user_cannot_give_a_task_away_or_delete_it(aman, atulya):
    url = f"/tasks/{aman.post('/tasks', {'title': 'Mine'}).json()['id']}"
    assert aman.patch(url, {"assigned_to": "Atulya"}).status_code == 403
    assert aman.patch(url, {"assigned_to": None, "title": "X"}).status_code == 403
    assert aman.delete(url).status_code == 403
    task = aman.get(url).json()
    assert (task["title"], task["assigned_to"]["name"]) == ("Mine", "Aman")


def test_admin_updates_and_deletes_every_task(admin, aman):
    url = f"/tasks/{aman.post('/tasks', {'title': 'Mine'}).json()['id']}"
    assert changed_by(admin.patch(url, {"title": "Better"}).json())["name"] == "Boss"
    assert admin.patch(f"{url}/status", {"status": NUMBER["DONE"]}).status_code == 200
    assert admin.delete(url).status_code == 200
    assert admin.get(url).status_code == 404
    assert aman.get("/tasks").json()["items"] == []


def test_deleted_task_is_hidden_but_stays_in_the_table(db, admin, aman, atulya):
    task = aman.post("/tasks", {"title": "Mine"}).json()
    kept = aman.post("/tasks", {"title": "Kept"}).json()
    url = f"/tasks/{task['id']}"
    answer = admin.delete(url).json()
    assert (answer["message"], answer["id"]) == ("Task deleted", task["id"])
    assert answer["title"] == "Mine" and answer["deleted_at"]

    for person in (admin, aman):
        assert [row["id"] for row in person.get("/tasks").json()["items"]] == [kept["id"]]
        assert person.get("/tasks?search=mine").json()["items"] == []
        assert person.get("/tasks/board").json()["total_tasks"] == 1
        assert person.get(url).json() == {"detail": "This task is deleted"}
        assert person.patch(url, {"title": "Back"}).status_code == 404
        assert person.patch(f"{url}/status", {"status": NUMBER["DONE"]}).status_code == 404
    assert admin.delete(url).status_code == 404
    assert atulya.get(url).status_code == 403

    query = text("SELECT title, status, deleted_at, updated_by FROM tasks WHERE id = :id")
    row = db.execute(query, {"id": task["id"]}).one()
    assert (row.title, row.status, row.updated_by) == ("Mine", 1, admin.id)
    assert row.deleted_at is not None
    assert db.execute(query, {"id": kept["id"]}).one().deleted_at is None


def test_board(admin, aman, atulya):
    for person, status in (
        ("Aman", "TODO"),
        ("Aman", "IN_TESTING"),
        ("Atulya", "TODO"),
        ("Atulya", "DONE"),
    ):
        body = {"title": status, "assigned_to": person}
        task = admin.post("/tasks", body).json()
        admin.patch(f"/tasks/{task['id']}/status", {"status": NUMBER[status]})

    board = admin.get("/tasks/board").json()
    assert board["total_tasks"] == 4
    assert [column["status"] for column in board["columns"]] == [1, 2, 3, 4, 5]
    assert list(counts(board).values()) == [2, 0, 0, 1, 1]

    only_aman = admin.get("/tasks/board?assigned_to=Aman").json()
    assert list(counts(only_aman).values()) == [1, 0, 0, 1, 0]
    assert aman.get("/tasks/board").json() == only_aman


def test_filters(admin, aman, atulya):
    for title in ("One", "Two", "Three"):
        aman.post("/tasks", {"title": title})
    atulya.post("/tasks", {"title": "Four"})
    aman_first = admin.get("/tasks?assigned_to=Aman").json()["items"][-1]
    aman.patch(f"/tasks/{aman_first['id']}/status", {"status": NUMBER["DONE"]})

    def titles(query):
        return [task["title"] for task in admin.get(f"/tasks{query}").json()["items"]]

    assert titles("") == ["Four", "Three", "Two", "One"]  # newest first
    assert titles("?status=5") == ["One"]
    assert titles("?assigned_to=Aman&status=1") == ["Three", "Two"]


@pytest.mark.parametrize("number, pages", [(0, 1), (1, 1), (10, 1), (11, 2), (20, 2), (21, 3)])
def test_pages_of_ten(aman, number, pages):
    made = [aman.post("/tasks", {"title": f"Task {n}"}).json()["id"] for n in range(number)]
    assert aman.get("/tasks").json() == aman.get("/tasks?page=1").json()
    seen = []
    for page in range(1, pages + 1):
        answer = aman.get(f"/tasks?page={page}").json()
        assert (answer["page"], answer["total_pages"]) == (page, pages)
        assert answer["total_tasks"] == number
        assert len(answer["items"]) == min(10, number - len(seen))
        seen += [task["id"] for task in answer["items"]]
    assert seen == made[::-1]  # every task once, the newest first
    after_the_end = aman.get(f"/tasks?page={pages + 1}")
    assert (after_the_end.status_code, after_the_end.json()["items"]) == (200, [])


def test_pages_count_only_what_the_user_may_see(admin, aman, atulya):
    for n in range(11):
        aman.post("/tasks", {"title": "Red" if n < 3 else "Blue"})
    atulya.post("/tasks", {"title": "Red"})
    shared = aman.get("/tasks").json()["items"][0]
    aman.post(f"/tasks/{shared['id']}/share", {"share_with": "Atulya"})
    for person, query, total in (
        (admin, "", 12),
        (aman, "", 11),
        (atulya, "", 2),  # own and shared
        (atulya, "?list_type=TASKS", 1),
        (atulya, "?list_type=SHARED_TASKS", 1),
        (aman, "?search=red", 3),
        (admin, "?search=red", 4),
        (admin, "?assigned_to=Aman&status=1", 11),
    ):
        assert person.get(f"/tasks{query}").json()["total_tasks"] == total


def test_search_and_dates_work_over_all_pages(db, aman):
    """Two tasks a day for 14 days, but only every second one is a report."""
    for day in range(1, 15):
        for title in ("Report", "Other"):
            task = aman.post("/tasks", {"title": f"{title} {day}"}).json()
            db.execute(
                text("UPDATE tasks SET created_at = :moment WHERE id = :id"),
                {"moment": f"2026-03-{day:02} 12:00:00+05:30", "id": task["id"]},
            )
    db.commit()
    query = "/tasks?search=report&from_date=2026-03-02&to_date=2026-03-13"
    pages = [aman.get(f"{query}&page={page}").json() for page in (1, 2)]
    assert [(page["total_tasks"], page["total_pages"]) for page in pages] == [(12, 2)] * 2
    titles = [[task["title"] for task in page["items"]] for page in pages]
    assert titles[0] == [f"Report {day}" for day in range(13, 3, -1)]
    assert titles[1] == ["Report 3", "Report 2"]


def test_board_pages(aman):
    made = [aman.post("/tasks", {"title": "Work"}).json()["id"] for _ in range(13)]
    aman.patch(f"/tasks/{made[0]}/status", {"status": NUMBER["DONE"]})
    todo_tasks = made[:0:-1]  # all but the first, newest first
    for page, todo, done in ((1, todo_tasks[:10], made[:1]), (2, todo_tasks[10:], []), (3, [], [])):
        board = aman.get(f"/tasks/board?page={page}").json()
        assert (board["page"], board["total_pages"], board["total_tasks"]) == (page, 2, 13)
        assert list(counts(board).values()) == [12, 0, 0, 0, 1]
        shown = [[task["id"] for task in column["tasks"]] for column in board["columns"]]
        assert shown == [todo, [], [], [], done]


@pytest.mark.parametrize("page", ["0", "-1", "abc", "1000001"])
def test_wrong_page(admin, page):
    for path in ("/tasks", "/tasks/board", "/users"):
        assert admin.get(f"{path}?page={page}").status_code == 422
        assert admin.get(f"{path}?page=1000000").status_code == 200


@pytest.fixture
def dated_tasks(db, aman):
    """One task per moment. The times are Indian times (+05:30)."""
    for title, moment in (
        ("Before", "2026-03-09 23:59:59.999999+05:30"),
        ("Start", "2026-03-10 00:00:00+05:30"),
        ("End", "2026-03-10 23:59:59.999999+05:30"),
        ("After", "2026-03-11 00:00:00+05:30"),
    ):
        task = aman.post("/tasks", {"title": title}).json()
        db.execute(
            text("UPDATE tasks SET created_at = :moment WHERE id = :id"),
            {"moment": moment, "id": task["id"]},
        )
    db.commit()


@pytest.mark.parametrize(
    "query, expected",
    [
        ("date=2026-03-10", ["End", "Start"]),
        ("date=2026-03-12", []),
        ("from_date=2026-03-10&to_date=2026-03-11", ["After", "End", "Start"]),
        ("from_date=2026-03-10&to_date=2026-03-10", ["End", "Start"]),
        ("from_date=2026-03-11", ["After"]),
        ("to_date=2026-03-09", ["Before"]),
        ("from_date=0001-01-01&to_date=9999-12-31", ["After", "End", "Start", "Before"]),
        ("date=2026-03-10&search=start", ["Start"]),
    ],
)
def test_date_filters(admin, aman, dated_tasks, query, expected):
    for person in (admin, aman):
        found = person.get(f"/tasks?{query}").json()["items"]
        assert [task["title"] for task in found] == expected
        assert person.get(f"/tasks/board?{query}").json()["total_tasks"] == len(expected)


@pytest.mark.parametrize(
    "query",
    [
        "date=10-03-2026",
        "date=2026-02-30",
        "from_date=2026-03-11&to_date=2026-03-10",
        "date=2026-03-10&from_date=2026-03-01",
        "search=%20",
        "search=%00",
        f"search={'x' * 201}",
    ],
)
def test_wrong_filters(admin, query):
    assert admin.get(f"/tasks?{query}").status_code == 422
    assert admin.get(f"/tasks/board?{query}").status_code == 422


@pytest.mark.parametrize(
    "words, expected",
    [
        ("LOGIN", ["Login page"]),  # title
        ("forgot", ["Login page"]),  # description
        ("atul", ["Report 50%"]),  # assigned_to
        ("boss", ["Report 50%"]),  # created_by
        ("in progress", ["Report 50%"]),  # status
        ("50%25", ["Report 50%"]),  # %25 is how a URL writes %
        ("%25", ["Report 50%"]),  # only a real %, not "everything"
        ("e_c", ["snake_case"]),
        ("n_ke", []),  # _ is a normal character too
        ("o", ["snake_case", "Report 50%", "Login page"]),
        ("nothing like this", []),
    ],
)
def test_search(admin, aman, atulya, words, expected):
    aman.post("/tasks", {"title": "Login page", "description": "With forgot password"})
    report = {"title": "Report 50%", "assigned_to": "Atulya"}
    task = admin.post("/tasks", report).json()
    atulya.patch(f"/tasks/{task['id']}/status", {"status": NUMBER["IN_PROGRESS"]})
    aman.post("/tasks", {"title": "snake_case"})
    found = admin.get(f"/tasks?search={words}").json()["items"]
    assert [task["title"] for task in found] == expected


def test_search_never_shows_the_tasks_of_others(aman, atulya):
    atulya.post("/tasks", {"title": "Secret"})
    assert aman.get("/tasks?search=secret").json()["items"] == []


def test_user_who_searches_for_someone_else_gets_a_clear_answer(admin, account, atulya):
    aditya = account("Aditya")
    account("Aman Shukla")
    message = "You are not authorized to see the tasks of other users. You can only see your own"
    for path in ("/tasks", "/tasks/board"):
        for query in (
            "search=Atulya",
            "search=aman",
            "search=aman%20shukla",
            "search=boss",
            "search=atulya&date=2026-03-10",
            "assigned_to=Atulya",
            "assigned_to=Nobody",
        ):
            answer = aditya.get(f"{path}?{query}")
            assert (answer.status_code, answer.json()) == (403, {"detail": message}), query
        # Parts of a name, other words and the own name are normal searches.
        for query in ("search=atul", "search=nothing", "search=aditya", "search=%25"):
            assert aditya.get(f"{path}?{query}").status_code == 200, query
        assert admin.get(f"{path}?search=aditya").status_code == 200


def test_own_tasks_are_found_by_the_name_of_someone_else(admin, aman, atulya):
    admin.post("/tasks", {"title": "Call Atulya", "assigned_to": "Aman"})
    for words in ("atulya", "boss"):  # in the title, in created_by
        assert len(aman.get(f"/tasks?search={words}").json()["items"]) == 1
        # An empty day or page is not an error.
        for more in ("date=2026-03-10", "status=5", "page=5"):
            assert aman.get(f"/tasks?search={words}&{more}").json()["items"] == []


def test_message_for_the_task_of_someone_else(aman, atulya):
    task = atulya.post("/tasks", {"title": "Private"}).json()
    answer = aman.get(f"/tasks/{task['id']}")
    assert answer.status_code == 403
    assert "not authorized to see or change this task" in answer.json()["detail"]


@pytest.mark.parametrize(
    "body", [{}, {"title": ""}, {"title": "x" * 201}, {"title": "A", "status": "DONE"}]
)
def test_wrong_new_task(aman, body):
    assert aman.post("/tasks", body).status_code == 422


@pytest.mark.parametrize("body", [{}, {"title": None}, {"description": None}])
def test_wrong_task_update(aman, body):
    task = aman.post("/tasks", {"title": "Work"}).json()
    assert aman.patch(f"/tasks/{task['id']}", body).status_code == 422


@pytest.mark.parametrize("task_id, code", [("999999", 404), ("0", 422), ("abc", 422)])
def test_unknown_task(admin, task_id, code):
    assert admin.get(f"/tasks/{task_id}").status_code == code
