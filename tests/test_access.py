"""Walks through every API, so a new one without a check on who may use it fails here."""

import re

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import Menu, UserMenu

PUBLIC = {
    f"POST /auth/{name}"
    for name in (
        "register",
        "verify-email",
        "resend-otp",
        "login",
        "refresh",
        "forgot-password",
        "reset-password",
    )
}
ADMIN_ONLY = re.compile(
    r"\w+ /(users|menus|role-menus)\b(?!/me)"
    r"|(POST|PATCH|DELETE) /(jobs|resources)\b"
)
EVERYONE = re.compile(
    r"\w+ /(me|me/photo|me/password|me/settings|me/student-profile|me/menus|departments|skills)$"
    r"|POST /auth/logout"
)


def all_apis() -> list[tuple[str, str]]:
    paths = app.openapi()["paths"]
    return [
        (method.upper(), path.removeprefix("/api/v1"))
        for path, methods in paths.items()
        for method in methods
    ]


def call(client: TestClient, method: str, path: str, headers: dict | None = None) -> int:
    address = path.replace("{role}", "student")
    address = re.sub(r"\{\w+\}", "999999", address)
    return client.request(method, f"/api/v1{address}", headers=headers).status_code


def test_number_of_apis():
    assert len(all_apis()) == 76


def test_only_signing_in_works_without_an_account(client: TestClient):
    open_apis = {f"{method} {path}" for method, path in all_apis() if call(client, method, path) != 401}
    assert open_apis == PUBLIC


def test_students_reach_no_admin_api(client: TestClient, make_user):
    _, student = make_user("student@seu.edu.bd")
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    wrong = []
    for method, path in all_apis():
        name = f"{method} {path}"
        if name in PUBLIC:
            continue
        student_in = call(client, method, path, student) != 403
        admin_in = call(client, method, path, admin) != 403
        # Admins get every menu, so they can also use the pages of the students
        if (student_in, admin_in) != (ADMIN_ONLY.match(name) is None, True):
            wrong.append((name, "student", student_in, "admin", admin_in))
    assert wrong == []


# The menu permission page can't be closed for an admin, and it has to find users
MENU_PAGE = re.compile(
    r"\w+ /(menus|role-menus|users/{user_id}/menus)|GET /users(/{user_id})?$"
)


def test_without_menus_only_the_common_apis_work(client: TestClient, db, make_user):
    """An admin has no free pass either: the menu decides."""
    user, headers = make_user("admin@seu.edu.bd", role="admin")
    menus = db.scalars(select(Menu).where(Menu.slug.not_in(["settings", "menus"])))
    db.add_all(UserMenu(user_id=user.id, menu_id=menu.id, is_allowed=False) for menu in menus)
    db.commit()
    wrong = []
    for method, path in all_apis():
        name = f"{method} {path}"
        if name in PUBLIC or MENU_PAGE.match(name):
            continue
        is_open = call(client, method, path, headers) != 403
        if is_open != (EVERYONE.match(name) is not None):
            wrong.append((name, is_open))
    assert wrong == []
