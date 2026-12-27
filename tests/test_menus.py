import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import needs_menu
from app.models import Menu, User, UserMenu

API = "/api/v1"
STUDENT_MENUS = ["dashboard", "career", "academic", "mentor", "jobs", "resources", "settings"]


@pytest.fixture
def ids(db: Session) -> dict[str, int]:
    return {menu.slug: menu.id for menu in db.scalars(select(Menu))}


@pytest.fixture
def admin(make_user) -> dict[str, str]:
    return make_user("admin@seu.edu.bd", role="admin")[1]


@pytest.fixture
def student(make_user) -> tuple[User, dict[str, str]]:
    return make_user()


def sidebar(client: TestClient, headers: dict) -> list[str]:
    return [menu["slug"] for menu in client.get(f"{API}/me/menus", headers=headers).json()]


def set_user_menus(client, admin, user: User, ids: dict, **menus: bool):
    items = [{"menu_id": ids[slug], "is_allowed": on} for slug, on in menus.items()]
    return client.put(f"{API}/users/{user.id}/menus", json={"menus": items}, headers=admin)


def can_open(db: Session, user: User, slug: str) -> bool:
    """Run the check that protects the APIs behind a menu."""
    try:
        needs_menu(slug).dependency(db, user)
    except Exception as error:
        assert error.status_code == 403
        return False
    return True


def test_students_and_visitors_can_not_manage_menus(client: TestClient, student, ids):
    user, headers = student
    for method, path in [
        ("GET", "/menus"),
        ("PATCH", f"/menus/{ids['jobs']}"),
        ("PUT", "/menus/order"),
        ("GET", "/role-menus/student"),
        ("PUT", "/role-menus/student"),
        ("GET", f"/users/{user.id}/menus"),
        ("PUT", f"/users/{user.id}/menus"),
    ]:
        assert client.request(method, f"{API}{path}").status_code == 401
        assert client.request(method, f"{API}{path}", headers=headers).status_code == 403
    assert client.get(f"{API}/me/menus").status_code == 401


def test_sidebar_starts_with_the_role_default(client: TestClient, student, admin):
    assert sidebar(client, student[1]) == STUDENT_MENUS
    assert len(sidebar(client, admin)) == 11


def test_rename_and_turn_off_a_menu(client: TestClient, db: Session, student, admin, ids):
    url = f"{API}/menus/{ids['jobs']}"
    assert client.patch(url, json={"name": " Job  board "}, headers=admin).json()["name"] == (
        "Job board"
    )
    assert client.patch(url, json={"name": "ACADEMIC"}, headers=admin).status_code == 409
    assert client.patch(url, json={"slug": "x"}, headers=admin).status_code == 422
    assert client.patch(f"{API}/menus/999999", json={}, headers=admin).status_code == 404

    assert can_open(db, student[0], "jobs")
    assert client.patch(url, json={"is_active": False}, headers=admin).status_code == 200
    assert "jobs" not in sidebar(client, student[1])
    assert not can_open(db, student[0], "jobs")
    for slug in ("menus", "settings"):
        response = client.patch(
            f"{API}/menus/{ids[slug]}", json={"is_active": False}, headers=admin
        )
        assert response.status_code == 422


def test_change_the_order(client: TestClient, student, admin, ids):
    url = f"{API}/menus/order"
    new_order = [menu["id"] for menu in client.get(f"{API}/menus", headers=admin).json()][::-1]
    saved = client.put(url, json={"menu_ids": new_order}, headers=admin).json()
    assert [menu["id"] for menu in saved] == new_order
    assert sidebar(client, student[1]) == STUDENT_MENUS[::-1]
    for wrong in (new_order[1:], [*new_order, new_order[0]], [*new_order[1:], 999999]):
        assert client.put(url, json={"menu_ids": wrong}, headers=admin).status_code == 422


def test_role_default_reaches_current_users(client: TestClient, student, admin, ids):
    url = f"{API}/role-menus/student"
    body = {"menu_ids": [ids["dashboard"], ids["settings"]]}
    saved = client.put(url, json=body, headers=admin).json()
    assert [menu["slug"] for menu in saved] == ["dashboard", "settings"]
    assert client.get(url, headers=admin).json() == saved
    assert sidebar(client, student[1]) == ["dashboard", "settings"]
    assert len(sidebar(client, admin)) == 11
    assert client.get(f"{API}/role-menus/owner", headers=admin).status_code == 422


@pytest.mark.parametrize(
    ("role", "slugs"),
    [
        ("student", ["dashboard"]),  # without settings
        ("admin", ["settings"]),  # without menu permission
        ("student", ["settings", "users"]),  # only for admins
        ("student", ["settings", "settings"]),
        ("student", ["settings", "unknown"]),
    ],
)
def test_wrong_role_menus_are_rejected(client, student, admin, ids, role, slugs):
    body = {"menu_ids": [ids.get(slug, 999999) for slug in slugs]}
    response = client.put(f"{API}/role-menus/{role}", json=body, headers=admin)
    assert response.status_code == 422
    assert sidebar(client, student[1]) == STUDENT_MENUS


def test_add_remove_and_reset_menus_of_one_user(client, db: Session, make_user, admin, ids):
    user, headers = make_user()
    _, other = make_user("other@seu.edu.bd")
    defaults = [ids[slug] for slug in STUDENT_MENUS if slug != "career"]
    client.put(f"{API}/role-menus/student", json={"menu_ids": defaults}, headers=admin)

    saved = set_user_menus(client, admin, user, ids, career=True, mentor=False, jobs=True).json()
    changed = {menu["slug"] for menu in saved if menu["is_default"] != menu["is_allowed"]}
    assert changed == {"career", "mentor"}
    assert db.query(UserMenu).count() == 2  # jobs is already the default, so it is not kept
    assert "career" in sidebar(client, headers) and "mentor" not in sidebar(client, headers)
    assert "career" not in sidebar(client, other) and "mentor" in sidebar(client, other)
    assert can_open(db, user, "career") and not can_open(db, user, "mentor")

    set_user_menus(client, admin, user, ids)
    assert sidebar(client, headers) == sidebar(client, other)
    assert client.get(f"{API}/users/999999/menus", headers=admin).status_code == 404


def test_wrong_user_menus_are_rejected(client, make_user, student, admin, ids):
    second, _ = make_user("second@seu.edu.bd", role="admin")
    assert set_user_menus(client, admin, student[0], ids, settings=False).status_code == 422
    assert set_user_menus(client, admin, student[0], ids, users=True).status_code == 422
    assert set_user_menus(client, admin, second, ids, menus=False).status_code == 422
    unknown = {"menus": [{"menu_id": 999999, "is_allowed": True}]}
    url = f"{API}/users/{second.id}/menus"
    assert client.put(url, json=unknown, headers=admin).status_code == 422


def test_admin_without_the_users_menu_can_not_use_its_apis(client, make_user, admin, ids):
    second, headers = make_user("second@seu.edu.bd", role="admin")
    set_user_menus(client, admin, second, ids, users=False)
    assert client.get(f"{API}/users/{second.id}", headers=headers).status_code == 200
    assert client.delete(f"{API}/users/{second.id}", headers=headers).status_code == 403
    # The menu permission page still needs the list to choose a user
    assert client.get(f"{API}/users", headers=headers).status_code == 200


def test_old_settings_do_not_survive_a_new_role(client, db: Session, make_user, ids):
    user, headers = make_user("second@seu.edu.bd", role="admin")
    db.add(UserMenu(user_id=user.id, menu_id=ids["users"], is_allowed=True))
    user.role = "student"
    db.commit()
    assert sidebar(client, headers) == STUDENT_MENUS
