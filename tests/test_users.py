import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Resume, User
from app.schemas.users import UserChanges
from app.services import users as users_service

API = "/api/v1"
NEW = {"full_name": "New Person", "email": "New@seu.edu.bd", "role": "student"}


@pytest.fixture
def admin(make_user) -> tuple[User, dict[str, str]]:
    return make_user("admin@seu.edu.bd", role="admin", full_name="Main Admin")


def test_students_and_visitors_can_not_manage_users(client: TestClient, make_user):
    user, headers = make_user()
    for method, path in [
        ("GET", "/users"),
        ("POST", "/users"),
        ("GET", f"/users/{user.id}"),
        ("PATCH", f"/users/{user.id}"),
        ("DELETE", f"/users/{user.id}"),
    ]:
        assert client.request(method, f"{API}{path}").status_code == 401
        assert client.request(method, f"{API}{path}", headers=headers).status_code == 403


def test_list_search_filter_and_pages(client: TestClient, make_user, admin):
    make_user("rahim@seu.edu.bd", full_name="Abdur Rahim")
    make_user("karim_1@seu.edu.bd", full_name="Karim", status="inactive")

    def find(**params) -> list[str]:
        response = client.get(f"{API}/users", params=params, headers=admin[1])
        return [user["email"].split("@")[0] for user in response.json()["items"]]

    assert sorted(find()) == ["admin", "karim_1", "rahim"]
    assert find(search=" RAHIM ") == ["rahim"]
    assert find(search="karim_1@seu") == ["karim_1"]
    assert find(search="_") == ["karim_1"]  # not a wildcard
    assert find(search="%") == []
    assert find(status="inactive") == ["karim_1"]
    assert find(role="admin") == ["admin"]
    assert find(role="student", status="active") == ["rahim"]

    pages = [
        client.get(f"{API}/users", params={"page": n, "size": 2}, headers=admin[1]).json()
        for n in (1, 2, 3)
    ]
    assert [len(page["items"]) for page in pages] == [2, 1, 0]
    assert {page["total"] for page in pages} == {3}
    assert len({user["id"] for page in pages for user in page["items"]}) == 3


def test_new_user_sets_a_password_by_email(client: TestClient, admin, emails: list):
    response = client.post(f"{API}/users", json=NEW, headers=admin[1])
    assert response.status_code == 201
    assert response.json()["email"] == "new@seu.edu.bd"
    assert response.json()["is_email_verified"] is False
    assert "password" not in response.text
    assert emails[0][0] == "new@seu.edu.bd"
    assert client.post(f"{API}/users", json=NEW, headers=admin[1]).status_code == 409

    client.post(f"{API}/auth/forgot-password", json={"email": NEW["email"]})
    code = re.search(r"\b\d{4}\b", emails[-1][2]).group()
    body = {"email": NEW["email"], "code": code, "new_password": "my-password"}
    assert client.post(f"{API}/auth/reset-password", json=body).status_code == 200
    login = {"email": NEW["email"], "password": "my-password"}
    assert client.post(f"{API}/auth/login", json=login).status_code == 200


@pytest.mark.parametrize(
    "changes", [{"email": "a@gmail.com"}, {"role": "owner"}, {"department_id": 999999}]
)
def test_wrong_new_user_is_rejected(client: TestClient, admin, changes: dict):
    assert client.post(f"{API}/users", json=NEW | changes, headers=admin[1]).status_code == 422


def test_update_user(client: TestClient, make_user, admin):
    user, headers = make_user()
    url = f"{API}/users/{user.id}"
    body = {"full_name": "Changed", "role": "admin"}
    assert client.patch(url, json=body, headers=admin[1]).json()["role"] == "admin"
    assert client.get(url, headers=admin[1]).json()["full_name"] == "Changed"
    assert client.get(f"{API}/users", headers=headers).status_code == 200

    for wrong in ({"email": "x@seu.edu.bd"}, {"status": None}, {"role": None}):
        assert client.patch(url, json=wrong, headers=admin[1]).status_code == 422
    for number in (999999, 10**30, 0):
        status = client.get(f"{API}/users/{number}", headers=admin[1]).status_code
        assert status == (404 if number == 999999 else 422)


def test_inactive_user_is_signed_out_at_once(client: TestClient, make_user, admin):
    user, headers = make_user()
    assert client.get(f"{API}/me", headers=headers).status_code == 200
    client.patch(f"{API}/users/{user.id}", json={"status": "inactive"}, headers=admin[1])
    assert client.get(f"{API}/me", headers=headers).status_code == 401


def test_delete_user_and_their_files(
    client: TestClient, db: Session, make_user, admin, uploads: Path
):
    (uploads / "photos").mkdir(exist_ok=True)
    (uploads / "resumes").mkdir()
    (uploads / "photos" / "a.png").touch()
    (uploads / "photos" / "other.png").touch()
    (uploads / "resumes" / "b.pdf").touch()
    user, headers = make_user(photo_url="/uploads/photos/a.png")
    db.add(
        Resume(user_id=user.id, title="CV", source="uploaded", file_url="/uploads/resumes/b.pdf")
    )
    db.commit()

    url = f"{API}/users/{user.id}"
    assert client.delete(url, headers=admin[1]).status_code == 200
    assert client.get(url, headers=admin[1]).status_code == 404
    assert client.get(f"{API}/me", headers=headers).status_code == 401
    assert [file.name for file in uploads.rglob("*.*")] == ["other.png"]


def test_admin_can_not_lock_themselves_out(client: TestClient, make_user, admin):
    user, headers = admin
    url = f"{API}/users/{user.id}"
    # Another admin who never confirmed the email, or is inactive, does not count
    make_user("second@seu.edu.bd", role="admin", is_email_verified=False)
    make_user("third@seu.edu.bd", role="admin", status="inactive")
    assert client.delete(url, headers=headers).status_code == 409
    assert client.patch(url, json={"status": "inactive"}, headers=headers).status_code == 409
    assert client.patch(url, json={"role": "student"}, headers=headers).status_code == 409

    make_user("fourth@seu.edu.bd", role="admin")
    assert client.delete(url, headers=headers).status_code == 409
    assert client.patch(url, json={"status": "inactive"}, headers=headers).status_code == 409
    assert client.patch(url, json={"role": "student"}, headers=headers).status_code == 200


def test_last_admin_can_not_be_removed_by_anyone(db: Session, make_user, admin):
    # The other admin became inactive while their request was on its way
    other, _ = make_user("other@seu.edu.bd", role="admin", status="inactive")
    for remove in (
        lambda: users_service.delete_user(db, other, admin[0].id),
        lambda: users_service.update_user(db, other, admin[0].id, UserChanges(status="inactive")),
    ):
        with pytest.raises(users_service.HTTPException) as error:
            remove()
        assert error.value.status_code == 409
    assert db.get(User, admin[0].id).status == "active"
