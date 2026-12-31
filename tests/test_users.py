"""Login, user management and the "only one SUPER_ADMIN" rule."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models import Role, User
from app.schemas import ALLOWED_EMAIL_DOMAINS
from app.swagger import TASK_ORDER
from scripts.create_super_admin import NotCreated, create_super_admin
from tests.conftest import PASSWORD, PASSWORD_HASH
from tests.helpers import changed_by, made_by

NEW_USER = {"name": "Abhijeet", "email": "Abhijeet@Gmail.com", "password": PASSWORD}


def login(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_health(client):
    assert client.get("/api/v1/health").json() == {"status": "ok", "database": "connected"}


def test_swagger_page_has_calendars(client):
    page = client.get("/docs")
    assert page.status_code == 200
    assert "SwaggerUIBundle" in page.text
    assert page.text.count("addCalendars()") == 1


def test_swagger_page_has_our_order(client):
    assert client.get("/docs").text.count("operationsSorter") == 1
    paths = client.get("/openapi.json").json()["paths"]
    names = [route["summary"] for methods in paths.values() for route in methods.values()]
    for name in TASK_ORDER:  # a renamed route would lose its place
        assert names.count(name) == 1


def test_swagger_page_hides_the_sample_answers(client):
    page = client.get("/docs").text
    assert ".responses-table:not(.live-responses-table) .model-example" in page


def test_swagger_page_finds_what_it_changes_for_a_role(client):
    """The script in app/swagger.py needs these names in the description of the routes."""
    assert client.get("/docs").text.count("subscribe(showForRole)") == 1
    spec = client.get("/openapi.json").json()
    assert "HTTPBearer" in spec["components"]["securitySchemes"]
    assert "assigned_to" in spec["components"]["schemas"]["TaskCreate"]["properties"]
    body = spec["paths"]["/api/v1/tasks"]["post"]["requestBody"]["content"]["application/json"]
    has_person = {role: "assigned_to" in it["value"] for role, it in body["examples"].items()}
    assert has_person == {"USER": False, "SUPER_ADMIN": True}


def test_login_and_me(client, aman):
    answer = login(client, "AMAN@gmail.com")
    assert answer.status_code == 200
    headers = {"Authorization": f"Bearer {answer.json()['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers).json()["user"]
    assert (me["name"], me["role"]) == ("Aman", "USER")
    assert "password_hash" not in me


def test_login_says_who_you_are(client, admin, aman):
    for person, role in ((admin, "SUPER_ADMIN"), (aman, "USER")):
        answer = login(client, person.email).json()
        assert (answer["user_id"], answer["name"]) == (person.id, person.name)
        assert answer["email"] == person.email
        assert answer["role"] == role


def test_wrong_login(client, aman):
    wrong_password = login(client, aman.email, "wrong-password")
    unknown_email = login(client, "nobody@gmail.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


@pytest.mark.parametrize("header", [None, "Bearer nonsense", "Basic abc"])
def test_every_protected_route_needs_a_token(client, header):
    headers = {"Authorization": header} if header else {}
    paths = client.get("/openapi.json").json()["paths"]
    checked = 0
    for path, methods in paths.items():
        if path in ("/api/v1/health", "/api/v1/auth/login"):
            continue
        for method in methods:
            url = path.replace("{task_id}", "1").replace("{user}", "1").replace("{comment_id}", "1")
            assert client.request(method, url, headers=headers).status_code == 401, url
            checked += 1
    assert checked == 19


def test_no_public_sign_up(client):
    assert client.post("/api/v1/auth/register", json=NEW_USER).status_code == 404


def test_admin_creates_user_who_can_log_in(client, admin):
    answer = admin.post("/users", NEW_USER)
    assert answer.status_code == 201
    account = answer.json()
    assert account["user"]["email"] == "abhijeet@gmail.com"
    assert account["user"]["role"] == "USER"
    assert made_by(account)["name"] == "Boss"
    assert PASSWORD not in answer.text and "password" not in answer.text
    assert login(client, "abhijeet@gmail.com").status_code == 200


@pytest.mark.parametrize("domain", ALLOWED_EMAIL_DOMAINS)
def test_every_allowed_email_domain_works(admin, domain):
    answer = admin.post("/users", {**NEW_USER, "email": f"abhijeet@{domain}"})
    assert answer.status_code == 201


def test_normal_user_cannot_manage_users(aman, atulya):
    answers = [
        aman.post("/users", NEW_USER),
        aman.get("/users"),
        aman.get("/users/Atulya"),
        aman.patch("/users/Atulya", {"name": "Changed"}),
        aman.patch("/users/Aman", {"name": "Changed"}),
        aman.delete("/users/Atulya"),
    ]
    assert [answer.status_code for answer in answers] == [403] * 6


def test_double_name_or_email(admin, aman):
    same_name = admin.post("/users", {**NEW_USER, "name": "AMAN"})
    same_email = admin.post("/users", {**NEW_USER, "email": aman.email})
    assert same_name.status_code == same_email.status_code == 409
    assert "Name" in same_name.json()["detail"]
    assert "Email" in same_email.json()["detail"]


@pytest.mark.parametrize(
    "change",
    [
        {"name": " "},
        {"name": "123"},
        {"name": "a@b"},
        {"email": "not-an-email"},
        {"email": "abhijeet@example.com"},
        {"email": "abhijeet@gmail.com.example.com"},
        {"password": "Sh0rt-1"},
        {"password": "no-capital-1"},
        {"password": "NO-SMALL-1"},
        {"password": "No-Number"},
        {"password": "NoSpecial1"},
        {"role": "SUPER_ADMIN"},
    ],
)
def test_wrong_input_is_refused(admin, change):
    answer = admin.post("/users", {**NEW_USER, **change})
    assert answer.status_code == 422
    assert PASSWORD not in answer.text


def test_user_is_found_by_name_email_or_id(admin, aman):
    for key in ("Aman", "aman", aman.email, aman.email.upper(), str(aman.id)):
        assert admin.get(f"/users/{key}").json()["user"]["id"] == aman.id
    for key in ("Nobody", "nobody@gmail.com", "999999", "9" * 30):
        assert admin.get(f"/users/{key}").status_code == 404


def test_list_of_users_has_pages(admin, account):
    names = ["Boss"] + [f"User{letter}" for letter in "ABCDEFGHIJ"]
    for name in names[1:]:
        account(name)
    first, second = (admin.get(f"/users?page={page}").json() for page in (1, 2))
    seen = [row["user"]["name"] for row in first["items"] + second["items"]]
    assert seen == names
    assert [len(first["items"]), len(second["items"])] == [10, 1]
    assert (second["page"], second["total_pages"], second["total_users"]) == (2, 2, 11)


def test_admin_updates_user(client, admin, aman):
    answer = admin.patch("/users/Aman", {"name": "Aman S", "password": "New-Password-1"})
    assert answer.status_code == 200
    assert answer.json()["user"]["name"] == "Aman S"
    assert changed_by(answer.json())["name"] == "Boss"
    assert login(client, aman.email).status_code == 401
    assert login(client, aman.email, "New-Password-1").status_code == 200


@pytest.mark.parametrize("body", [{}, {"name": None}, {"role": "SUPER_ADMIN"}])
def test_wrong_user_update(admin, aman, body):
    assert admin.patch("/users/Aman", body).status_code == 422


def test_swagger_example_does_not_change_the_password(client, admin, aman):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    example = schemas["UserUpdate"]["examples"][0]
    assert admin.patch("/users/Aman", example).status_code == 200
    assert login(client, aman.email).status_code == 200


def test_message_says_what_the_password_needs(admin):
    answer = admin.post("/users", {**NEW_USER, "password": "aaaaaaaa"})
    message = answer.json()["detail"][0]["msg"]
    for part in ("a capital letter", "a number", "a special character"):
        assert part in message
    assert "a small letter" not in message


@pytest.mark.parametrize("change", [{"password": "aaaaaaaa"}, {"email": "a@example.com"}])
def test_update_follows_the_same_rules(client, admin, aman, change):
    assert admin.patch("/users/Aman", change).status_code == 422
    assert login(client, aman.email).status_code == 200


def test_update_to_a_used_name(admin, aman, atulya):
    assert admin.patch("/users/Aman", {"name": "atulya"}).status_code == 409


def test_delete_user_keeps_the_tasks(client, admin, aman):
    task = admin.post("/tasks", {"title": "Report", "assigned_to": "Aman"}).json()
    assert admin.delete("/users/Aman").status_code == 204
    assert admin.get("/users/Aman").status_code == 404
    assert admin.get(f"/tasks/{task['id']}").json()["assigned_to"] is None
    # The old token and the old login stop working at once.
    assert aman.get("/tasks").status_code == 401
    assert login(client, aman.email).status_code == 401


def test_table_stores_ids_and_api_shows_names(db, admin, aman):
    task = aman.post("/tasks", {"title": "Mine"}).json()
    admin.patch(f"/tasks/{task['id']}", {"title": "Better"})
    row = db.execute(text("SELECT created_by, updated_by FROM tasks")).one()
    assert tuple(row) == (aman.id, admin.id)

    # A new name is shown at once, because the table only knows the id.
    admin.patch("/users/Aman", {"name": "Aman Shukla"})
    seen = admin.get(f"/tasks/{task['id']}").json()
    assert (made_by(seen)["name"], changed_by(seen)["name"]) == ("Aman Shukla", "Boss")

    # When the person is deleted, the task stays and "created_by" becomes empty.
    assert admin.delete("/users/Aman Shukla").status_code == 204
    assert made_by(admin.get(f"/tasks/{task['id']}").json()) is None


def test_admin_cannot_delete_own_account(admin):
    assert admin.delete("/users/Boss").status_code == 403
    assert admin.get("/auth/me").status_code == 200


# ---------- Only one SUPER_ADMIN ----------


def test_script_creates_the_super_admin_only_once(client, db):
    user = create_super_admin(db, "Boss", "boss@gmail.com", PASSWORD)
    assert (user.id, user.role) == (1, Role.SUPER_ADMIN)
    assert login(client, "boss@gmail.com").status_code == 200
    with pytest.raises(NotCreated, match="already"):
        create_super_admin(db, "Second", "second@gmail.com", PASSWORD)


def test_script_checks_the_input(db):
    with pytest.raises(NotCreated, match="password"):
        create_super_admin(db, "Boss", "boss@gmail.com", "short")


def test_database_refuses_a_second_super_admin(db, admin):
    db.add(
        User(
            name="Second",
            email="second@gmail.com",
            password_hash=PASSWORD_HASH,
            role=Role.SUPER_ADMIN,
        )
    )
    with pytest.raises(IntegrityError, match="ck_users_super_admin_id"):
        db.commit()


def test_database_refuses_to_promote_a_user(db, admin, aman):
    db.get(User, aman.id).role = Role.SUPER_ADMIN
    with pytest.raises(IntegrityError, match="ck_users_super_admin_id"):
        db.commit()


def test_id_1_is_never_a_normal_user(db):
    db.add(User(id=1, name="X", email="x@gmail.com", password_hash=PASSWORD_HASH))
    with pytest.raises(IntegrityError, match="ck_users_super_admin_id"):
        db.commit()


def test_first_normal_user_does_not_get_id_1(aman):
    assert aman.id > 1
