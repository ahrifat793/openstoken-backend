from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Job
from app.services.jobs import fits_goal, mentions
from app.utils import helpers
from app.utils.helpers import today

API = "/api/v1"
URL = "https://example.com/apply"


@pytest.fixture
def admin(make_user):
    return make_user("admin@seu.edu.bd", role="admin")


@pytest.fixture
def student(make_user) -> dict[str, str]:
    return make_user()[1]


@pytest.fixture
def add_job(db: Session):
    def add(title: str = "Engineer", days: int = 5, **values) -> Job:
        defaults = {"company": "Sample Soft", "type": "job", "apply_url": URL}
        job = Job(title=title, deadline=today() + timedelta(days=days), **(defaults | values))
        db.add(job)
        db.commit()
        return job

    return add


def titles(client: TestClient, headers: dict, **params) -> list[str]:
    response = client.get(f"{API}/jobs", params=params, headers=headers)
    return [job["title"] for job in response.json()]


def new_job(**changes) -> dict:
    job = {
        "title": "Developer Intern",
        "company": "Meta",
        "type": "internship",
        "apply_url": URL,
        "deadline": today().isoformat(),
    }
    return job | changes


def test_admin_adds_changes_and_deletes_a_job(client: TestClient, db: Session, admin, student):
    user, headers = admin
    response = client.post(f"{API}/jobs", json=new_job(), headers=headers)
    assert response.status_code == 201
    saved = response.json()
    assert db.get(Job, saved["id"]).created_by == user.id
    assert titles(client, student) == ["Developer Intern"]

    url = f"{API}/jobs/{saved['id']}"
    changed = client.patch(url, json={"title": "Python Intern"}, headers=headers).json()
    assert changed == saved | {"title": "Python Intern"}
    assert client.patch(url, json={"deadline": None}, headers=headers).status_code == 422
    assert client.delete(url, headers=headers).status_code == 200
    assert client.delete(url, headers=headers).status_code == 404
    assert titles(client, student) == []


def test_students_can_not_manage_jobs(client: TestClient, student, add_job):
    url = f"{API}/jobs/{add_job().id}"
    assert client.get(f"{API}/jobs").status_code == 401
    assert client.post(f"{API}/jobs", json=new_job(), headers=student).status_code == 403
    assert client.patch(url, json={"title": "x"}, headers=student).status_code == 403
    assert client.delete(url, headers=student).status_code == 403


@pytest.mark.parametrize(
    "changes",
    [
        {"deadline": "2020-01-01"},
        {"deadline": "soon"},
        {"type": "gig"},
        {"title": " "},
        {"company": "x" * 151},
        {"apply_url": "javascript:alert(1)"},
    ],
)
def test_wrong_jobs_are_rejected(client: TestClient, admin, changes: dict):
    response = client.post(f"{API}/jobs", json=new_job(**changes), headers=admin[1])
    assert response.status_code == 422


def test_students_never_see_expired_jobs(client: TestClient, admin, student, add_job):
    add_job("Yesterday", days=-1)
    add_job("Today", days=0)
    add_job("Tomorrow", days=1)
    assert titles(client, student) == ["Today", "Tomorrow"]
    assert titles(client, student, is_open=False) == []
    assert titles(client, admin[1]) == ["Tomorrow", "Today", "Yesterday"]
    assert titles(client, admin[1], is_open=False) == ["Yesterday"]
    assert titles(client, admin[1], is_open=True) == ["Today", "Tomorrow"]


def test_the_date_is_the_one_in_bangladesh(monkeypatch: pytest.MonkeyPatch):
    class Clock(datetime):
        now_utc = datetime(2026, 1, 1, 17, 59, tzinfo=UTC)

        @classmethod
        def now(cls, tz=None):
            return cls.now_utc.astimezone(tz)

    monkeypatch.setattr(helpers, "datetime", Clock)
    assert today() == date(2026, 1, 1)
    Clock.now_utc = datetime(2026, 1, 1, 18, 0, tzinfo=UTC)
    assert today() == date(2026, 1, 2)


def test_type_and_search(client: TestClient, student, add_job):
    add_job("Data Analyst", company="Brain Lab", days=1)
    add_job("Developer Intern", company="Meta", type="internship", days=2)
    assert titles(client, student, type="internship") == ["Developer Intern"]
    assert titles(client, student, type="job") == ["Data Analyst"]
    assert titles(client, student, search="ANALYST") == ["Data Analyst"]
    assert titles(client, student, search="meta") == ["Developer Intern"]
    assert titles(client, student, search="meta", type="job") == []
    assert client.get(f"{API}/jobs?type=gig", headers=student).status_code == 422


def test_matching_jobs_come_first(client: TestClient, admin, student, add_job):
    add_job("Accountant", days=1)
    add_job("Backend Developer", days=2)
    add_job("Web Team Member", days=3, description="You know python and SQL.")
    jobs = client.get(f"{API}/jobs", headers=student).json()
    assert not any(job["suits_you"] for job in jobs)  # nothing in the profile yet

    form = {
        "current_year": 3,
        "current_semester": 6,
        "skills": [{"name": "Python"}, {"name": "SQL"}],
        "career_goal": "I want to become a back-end developer",
    }
    client.put(f"{API}/me/student-profile", json=form, headers=student)
    jobs = client.get(f"{API}/jobs", headers=student).json()
    assert [(job["title"], job["suits_you"]) for job in jobs] == [
        ("Web Team Member", True),
        ("Backend Developer", True),
        ("Accountant", False),
    ]
    # The matches of an admin come from their own profile, and only in the list of open jobs
    client.put(f"{API}/me/student-profile", json=form, headers=admin[1])
    assert titles(client, admin[1], is_open=True)[0] == "Web Team Member"
    assert titles(client, admin[1])[0] == "Web Team Member"  # the newest
    assert not any(j["suits_you"] for j in client.get(f"{API}/jobs", headers=admin[1]).json())


@pytest.mark.parametrize(
    ("text", "skill", "found"),
    [
        ("Junior python developer", "Python", True),
        ("JavaScript developer", "Java", False),
        ("C++ developer", "C", False),
        ("C++ developer", "C++", True),
        ("Knows C#, .NET", ".NET", True),
        ("Go developer", "Go", True),
        ("Ready to go", "Go", False),
        ("MySQL admin", "SQL", False),
    ],
)
def test_skills_are_found_as_whole_words(text: str, skill: str, found: bool):
    assert mentions(text, skill) is found


@pytest.mark.parametrize(
    ("title", "goal", "fits"),
    [
        ("Machine Learning Intern", "Machine learning engineer", True),
        ("Civil Engineer", "Software engineer", False),
        ("Front-end Developer", "Frontend developer", True),
        ("Data Entry Operator", "Data analyst", False),
        ("Python Developer", "Developer", True),
        ("Python Developer", "A good job", False),
        ("Python Developer", None, False),
    ],
)
def test_career_goal(title: str, goal: str | None, fits: bool):
    assert fits_goal(title, goal) is fits
