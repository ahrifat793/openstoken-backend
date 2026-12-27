from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import create_token, hash_password
from app.models import Department, RatingPoint, Skill, StudentSkill, UserSettings
from app.utils.file_upload import MAX_IMAGE_MB

API = "/api/v1"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50
JPG = b"\xff\xd8\xff\xe0" + b"0" * 50
WEBP = b"RIFF0000WEBP" + b"0" * 50

FORM = {
    "current_year": 3,
    "current_semester": 6,
    "skills": [{"name": "Python", "level": "advanced"}, {"name": "Rust"}],
    "interests": ["Design", "Security"],
    "career_goal": "Backend developer",
}


@pytest.fixture
def student(make_user) -> dict[str, str]:
    return make_user()[1]


def save_form(client: TestClient, headers: dict, **changes):
    return client.put(f"{API}/me/student-profile", json=FORM | changes, headers=headers)


def upload(client: TestClient, headers: dict, data: bytes, name: str = "me.png"):
    return client.put(f"{API}/me/photo", files={"photo": (name, data)}, headers=headers)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/me"),
        ("PATCH", "/me"),
        ("PUT", "/me/photo"),
        ("PUT", "/me/password"),
        ("GET", "/me/settings"),
        ("PATCH", "/me/settings"),
        ("GET", "/me/student-profile"),
        ("PUT", "/me/student-profile"),
        ("GET", "/departments"),
        ("GET", "/skills"),
    ],
)
def test_every_api_needs_a_login(client: TestClient, method: str, path: str):
    assert client.request(method, f"{API}{path}").status_code == 401


# --- Profile ---


def test_profile_has_total_points_and_no_password(client: TestClient, db: Session, make_user):
    user, headers = make_user(password_hash="secret-hash")
    other, _ = make_user("other@seu.edu.bd")
    for user_id, source_id, points in [(user.id, 1, 10), (user.id, 2, 5), (other.id, 1, 100)]:
        db.add(
            RatingPoint(user_id=user_id, source_type="task", source_id=source_id, points=points)
        )
    db.commit()

    response = client.get(f"{API}/me", headers=headers)
    assert response.json()["rating_points"] == 15
    assert response.json()["email"] == user.email
    assert "password" not in response.text
    assert "secret-hash" not in response.text


def test_points_are_zero_for_new_users(client, student, make_user):
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    assert client.get(f"{API}/me", headers=student).json()["rating_points"] == 0
    assert client.get(f"{API}/me", headers=admin).json()["rating_points"] == 0


def test_update_profile(client: TestClient, db: Session, student):
    cse = db.scalar(select(Department).where(Department.short_name == "CSE"))
    body = {"full_name": "  New Name ", "department_id": cse.id, "phone": "+880 1700-000000"}
    saved = client.patch(f"{API}/me", json=body, headers=student).json()
    assert saved["full_name"] == "New Name"
    assert saved["department"]["short_name"] == "CSE"
    assert saved["phone"] == "+880 1700-000000"

    # Fields that are not sent stay the same, and an empty phone is removed
    saved = client.patch(f"{API}/me", json={"phone": ""}, headers=student).json()
    assert saved["phone"] is None
    assert saved["full_name"] == "New Name"
    assert saved["department"]["short_name"] == "CSE"


@pytest.mark.parametrize(
    "body",
    [
        {"email": "new@seu.edu.bd"},
        {"created_at": "2020-01-01T00:00:00Z"},
        {"role": "admin"},
        {"full_name": " "},
        {"full_name": None},
        {"phone": "call me"},
        {"department_id": 999999},
    ],
)
def test_wrong_profile_changes_are_rejected(client: TestClient, student, body: dict):
    before = client.get(f"{API}/me", headers=student).json()
    assert client.patch(f"{API}/me", json=body, headers=student).status_code == 422
    assert client.get(f"{API}/me", headers=student).json() == before


# --- Photo ---


@pytest.mark.parametrize(("data", "ending"), [(PNG, ".png"), (JPG, ".jpg"), (WEBP, ".webp")])
def test_photo_type_comes_from_the_content(client, student, uploads: Path, data, ending):
    response = upload(client, student, data, name="../../photo.html")
    assert response.status_code == 200
    url = response.json()["photo_url"]
    assert url.startswith("/uploads/photos/") and url.endswith(ending)
    assert (uploads / "photos" / Path(url).name).read_bytes() == data


def test_new_photo_replaces_the_old_file(client: TestClient, student, uploads: Path):
    first = upload(client, student, PNG).json()["photo_url"]
    second = upload(client, student, JPG).json()["photo_url"]
    assert first != second
    assert [file.name for file in (uploads / "photos").iterdir()] == [Path(second).name]


def test_wrong_and_big_files_are_rejected(client: TestClient, student, uploads: Path):
    kept = upload(client, student, PNG).json()["photo_url"]
    assert upload(client, student, b"<script>alert(1)</script>").status_code == 415
    assert upload(client, student, b"").status_code == 415

    limit = MAX_IMAGE_MB * 1024 * 1024
    assert upload(client, student, PNG.ljust(limit + 1, b"0")).status_code == 413
    assert client.get(f"{API}/me", headers=student).json()["photo_url"] == kept
    assert len(list((uploads / "photos").iterdir())) == 1
    assert upload(client, student, PNG.ljust(limit, b"0")).status_code == 200


# --- Password ---


def change_password(client: TestClient, headers: dict, current: str, new: str = "new-password"):
    body = {"current_password": current, "new_password": new}
    return client.put(f"{API}/me/password", json=body, headers=headers)


def test_change_password_signs_out_other_devices(client: TestClient, make_user):
    user, headers = make_user(password_hash=hash_password("old-password"))
    old_refresh = {"refresh_token": create_token(user.id, "refresh")}

    assert change_password(client, headers, "wrong-password").status_code == 400
    assert change_password(client, headers, "old-password", "short").status_code == 422
    assert client.get(f"{API}/me", headers=headers).status_code == 200

    response = change_password(client, headers, "old-password")
    assert response.status_code == 200
    assert client.get(f"{API}/me", headers=headers).status_code == 401
    assert client.post(f"{API}/auth/refresh", json=old_refresh).status_code == 401

    new_headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert client.get(f"{API}/me", headers=new_headers).status_code == 200
    login = {"email": user.email, "password": "new-password"}
    assert client.post(f"{API}/auth/login", json=login).status_code == 200


def test_guessing_the_current_password_locks_it(client: TestClient, make_user):
    _, headers = make_user(password_hash=hash_password("old-password"))
    answers = [change_password(client, headers, "wrong-password").status_code for _ in range(5)]
    assert answers == [400, 400, 400, 400, 429]
    assert change_password(client, headers, "old-password").status_code == 429


# --- Settings ---


def test_settings_start_with_defaults_and_can_change(client: TestClient, db: Session, student):
    url = f"{API}/me/settings"
    defaults = {"dark_mode": False, "language": "en", "email_notification": True}
    assert client.get(url, headers=student).json() == defaults | {"is_saved": False}

    defaults["is_saved"] = True
    saved = client.patch(url, json={"language": "bn"}, headers=student)
    assert saved.json() == defaults | {"language": "bn"}
    saved = client.patch(url, json={"dark_mode": True}, headers=student)
    assert saved.json() == defaults | {"language": "bn", "dark_mode": True}
    assert client.get(url, headers=student).json() == saved.json()
    assert db.scalar(select(func.count()).select_from(UserSettings)) == 1


def test_settings_can_be_changed_before_they_are_read(client: TestClient, student):
    saved = client.patch(f"{API}/me/settings", json={"dark_mode": True}, headers=student)
    assert saved.json() == {
        "is_saved": True,
        "dark_mode": True,
        "language": "en",
        "email_notification": True,
    }


@pytest.mark.parametrize("body", [{"language": "fr"}, {"dark_mode": None}, {"theme": "dark"}])
def test_wrong_settings_are_rejected(client: TestClient, student, body: dict):
    response = client.patch(f"{API}/me/settings", json=body, headers=student)
    assert response.status_code == 422


# --- Student profile and skills ---


def test_fill_in_student_profile_and_update_it(client: TestClient, db: Session, make_user):
    user, headers = make_user()
    url = f"{API}/me/student-profile"
    empty = client.get(url, headers=headers).json()
    assert empty["is_filled"] is False
    assert empty["skills"] == []

    filled = save_form(client, headers).json()
    assert filled["is_filled"] is True
    assert filled["skills"] == [
        {"name": "Python", "level": "advanced"},
        {"name": "Rust", "level": "beginner"},
    ]
    assert client.get(url, headers=headers).json() == filled

    skills = [{"name": "Rust", "level": "intermediate"}, {"name": "SQL"}]
    updated = save_form(
        client, headers, current_semester=7, skills=skills, interests=[], career_goal=None
    ).json()
    assert updated["current_semester"] == 7
    assert updated["skills"] == [
        {"name": "Rust", "level": "intermediate"},
        {"name": "SQL", "level": "beginner"},
    ]
    assert updated["interests"] == []
    assert updated["career_goal"] is None
    saved = select(func.count()).select_from(StudentSkill).where(StudentSkill.user_id == user.id)
    assert db.scalar(saved) == 2


def test_same_skill_in_another_letter_case_is_not_added_twice(
    client: TestClient, db: Session, student, make_user
):
    before = db.scalar(select(func.count()).select_from(Skill))
    skills = [{"name": name} for name in ["PYTHON", "python", "Rust", " rust ", "data  Structures"]]
    saved = save_form(client, student, skills=skills).json()["skills"]
    assert [skill["name"] for skill in saved] == ["Python", "Rust", "Data structures"]

    _, other = make_user("other@seu.edu.bd")
    saved = save_form(client, other, skills=[{"name": "RUST"}]).json()["skills"]
    assert [skill["name"] for skill in saved] == ["Rust"]
    assert db.scalar(select(func.count()).select_from(Skill)) == before + 1


@pytest.mark.parametrize(
    "changes",
    [
        {"current_year": 0},
        {"current_semester": 13},
        {"current_year": None},
        {"skills": [{"name": " "}]},
        {"skills": [{"name": "Go", "level": "expert"}]},
        {"skills": [{"name": f"Skill {number}"} for number in range(31)]},
        {"interests": ["x" * 101]},
        {"career_goal": "x" * 256},
    ],
)
def test_wrong_student_profile_is_rejected(client: TestClient, student, changes: dict):
    assert save_form(client, student, **changes).status_code == 422
    saved = client.get(f"{API}/me/student-profile", headers=student).json()
    assert saved["is_filled"] is False


def test_admin_can_have_a_student_profile(client: TestClient, make_user):
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    assert client.get(f"{API}/me/student-profile", headers=admin).json()["is_filled"] is False
    assert save_form(client, admin).json()["is_filled"] is True


def test_lists(client: TestClient, student):
    departments = client.get(f"{API}/departments", headers=student).json()
    assert len(departments) == 6
    assert set(departments[0]) == {"id", "name", "short_name"}

    names = [skill["name"] for skill in client.get(f"{API}/skills", headers=student).json()]
    assert "Python" in names
    assert names == sorted(names, key=str.lower)
