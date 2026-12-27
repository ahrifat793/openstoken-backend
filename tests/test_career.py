import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import CareerAnalysis

API = "/api/v1/ai/career-analyses"
FORM = {
    "academic_level": "Semester 6",
    "interests": ["Artificial  intelligence", "Artificial intelligence"],
    "favorite_subjects": ["Programming"],
    "skills": ["Python", "SQL"],
    "career_goal": "Software engineer",
}

pytestmark = pytest.mark.usefixtures("jobs_run_now")


def answer(scores=(20, 18, 12, 25), names=("ML engineer", "Data analyst", "Developer")) -> dict:
    parts = ("interests_score", "subjects_score", "skills_score", "goal_score")
    careers = [
        {"name": name, "reason": f"{name} fits", "skills_to_learn": ["Git", "Statistics"]}
        for name in names
    ]
    return {"summary": "You like AI.", "careers": careers} | dict(zip(parts, scores, strict=True))


@pytest.fixture
def student(make_user) -> dict[str, str]:
    return make_user(full_name="Nusrat Jahan")[1]


@pytest.fixture(autouse=True)
def good_answer(fake_openai) -> None:
    fake_openai.answers = [answer()]


def start(client: TestClient, headers: dict, **changes):
    return client.post(API, json=FORM | changes, headers=headers)


def test_analysis(client: TestClient, student, fake_openai):
    response = start(client, student)
    assert response.status_code == 202
    job = response.json()
    assert (job["status"], job["service"]) == ("completed", "career")
    saved = client.get(f"{API}/{job['result_id']}", headers=student).json()
    assert saved["total_score"] == 75
    assert [career["career_name"] for career in saved["careers"]] == [
        "ML engineer",
        "Data analyst",
        "Developer",
    ]
    assert [career["rank"] for career in saved["careers"]] == [1, 2, 3]
    assert saved["analysis"].startswith("You like AI.\n\n1. ML engineer\nML engineer fits\n")
    assert "Skills to learn: Git, Statistics" in saved["analysis"]
    assert saved["interests"] == ["Artificial intelligence"]
    [summary] = client.get(API, headers=student).json()
    assert (summary["top_career"], summary["total_score"]) == ("ML engineer", 75)
    request = fake_openai.requests[-1]
    assert "Career goal: Software engineer" in request["input"]
    assert "Nusrat" not in str(request)
    assert "Write in English" in request["instructions"]


@pytest.mark.parametrize(("scores", "total"), [((0, 0, 0, 0), 0), ((25, 25, 25, 25), 100)])
def test_lowest_and_highest_score(client: TestClient, student, fake_openai, scores, total):
    fake_openai.answers = [answer(scores)]
    start(client, student, career_goal="")
    assert client.get(API, headers=student).json()[0]["total_score"] == total


@pytest.mark.parametrize(
    "wrong",
    [
        answer(scores=(26, 0, 0, 0)),
        answer(scores=(-1, 0, 0, 0)),
        answer(names=("A", "B")),
        answer(names=("A", "B", "C", "D", "E", "F")),
        answer(names=("Developer", "developer", "Tester")),
        answer(names=("x" * 101, "B", "C")),
    ],
)
def test_wrong_answer_is_not_saved(client, db: Session, student, fake_openai, wrong: dict):
    fake_openai.answers = [wrong]
    assert start(client, student).json()["status"] == "failed"
    assert db.query(CareerAnalysis).count() == 0


def test_daily_limit(client: TestClient, student, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_limit", 2)
    assert [start(client, student).status_code for _ in range(3)] == [202, 202, 429]


@pytest.mark.parametrize(
    "changes",
    [
        {"academic_level": " "},
        {"interests": []},
        {"favorite_subjects": []},
        {"skills": ["x"] * 31},
        {"skills": ["x" * 101]},
        {"career_goal": "x" * 256},
    ],
)
def test_wrong_input(client: TestClient, student, changes: dict):
    assert start(client, student, **changes).status_code == 422


def test_only_the_owner_can_see_it(client: TestClient, student, make_user):
    analysis_id = start(client, student).json()["result_id"]
    _, other = make_user("other@seu.edu.bd")
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    assert client.get(API, headers=other).json() == []
    for headers, status in ((None, 401), (other, 404), (admin, 404)):
        assert client.get(f"{API}/{analysis_id}", headers=headers).status_code == status
