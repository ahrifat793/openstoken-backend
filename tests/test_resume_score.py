import json
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Resume, ResumeScore

API = "/api/v1"
BANGLA_PDF = Path("tests/files/resume_bangla.pdf").read_bytes()
CONTENT = {
    "name": "Nusrat Jahan",
    "email": "nusrat@example.com",
    "phone": "01712345678",
    "summary": "Student who builds web apps, mail me: nusrat@example.com",
    "skills": "Python, SQL",
    "projects": "Library system with Django for 120 users",
}
ANSWER = {
    "skills_score": 20,
    "experience_score": 15,
    "structure_score": 12,
    "writing_score": 14,
    "strengths": ["Clear project"],
    "improvements": ["Add your education", "Add numbers"],
}

pytestmark = pytest.mark.usefixtures("jobs_run_now")


@pytest.fixture
def student(make_user) -> dict[str, str]:
    return make_user(full_name="Nusrat Jahan")[1]


@pytest.fixture(autouse=True)
def ai(fake_openai):
    fake_openai.answers = [ANSWER]
    return fake_openai


def create(client: TestClient, headers: dict, **content) -> int:
    body = {"content": CONTENT | content}
    return client.post(f"{API}/resumes", json=body, headers=headers).json()["id"]


def score(client: TestClient, headers: dict | None, resume_id: int):
    return client.post(f"{API}/ai/resumes/{resume_id}/score", headers=headers)


def make_older(db: Session) -> None:
    """In a test the database clock stands still, so a later change is made by hand."""
    for row in db.query(ResumeScore):
        row.created_at -= timedelta(minutes=5)
    db.commit()
    db.expire_all()


def test_score_of_a_resume_made_in_the_app(client: TestClient, student, ai):
    resume_id = create(client, student)
    response = score(client, student, resume_id)
    job = response.json()
    assert (response.status_code, job["status"], job["service"]) == (202, "completed", "resume_score")
    assert job["result_id"] == resume_id
    saved = client.get(f"{API}/resumes/{resume_id}", headers=student).json()
    assert saved["job_score"] == 61
    assert "Skills: 20/30" in saved["score_feedback"]
    assert "What to improve:\n- Add your education\n- Add numbers" in saved["score_feedback"]
    preparation = client.get(f"{API}/job-preparation", headers=student).json()
    assert preparation["job_score"] == 61
    assert preparation["progress"]["has_job_score"] is True

    sent = json.dumps(ai.requests)
    assert "Library system" in ai.requests[-1]["input"]
    for private in ("Nusrat", "Jahan", "example.com", "01712345678"):
        assert private not in sent


def test_score_of_an_uploaded_resume(client: TestClient, student, ai, uploads: Path):
    file = {"resume": ("cv.pdf", BANGLA_PDF)}
    resume = client.post(f"{API}/resumes/upload", files=file, headers=student).json()
    assert score(client, student, resume["id"]).json()["status"] == "completed"
    assert "আমি কম্পিউটার বিজ্ঞানের শিক্ষার্থী" in ai.requests[-1]["input"]
    assert "Write in simple Bangla" in ai.requests[-1]["instructions"]

    other = client.post(f"{API}/resumes/upload", files=file, headers=student).json()
    for path in (uploads / "resumes").iterdir():
        path.unlink()
    assert score(client, student, other["id"]).status_code == 404


def test_name_in_an_uploaded_resume_is_removed(client: TestClient, student, make_user, ai):
    resume_id = create(client, student)
    pdf = client.get(f"{API}/resumes/{resume_id}/download", headers=student).content
    file = {"resume": ("cv.pdf", pdf)}
    resume = client.post(f"{API}/resumes/upload", files=file, headers=student).json()
    score(client, student, resume["id"])
    text = ai.requests[-1]["input"]
    assert "Library system" in text and "[name]" in text and "[email]" in text
    for private in ("Nusrat", "example.com", "01712345678"):
        assert private not in text


def test_same_resume_is_not_sent_again(client: TestClient, db: Session, student, ai, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_limit", 1)
    resume_id = create(client, student)
    score(client, student, resume_id)
    calls = len(ai.requests)
    # Also when the limit of today is reached
    again = score(client, student, resume_id).json()
    assert (again["status"], again["result_id"]) == ("completed", resume_id)
    assert client.get(f"{API}/ai/jobs/{again['id']}", headers=student).json() == again
    assert len(ai.requests) == calls
    assert db.query(ResumeScore).count() == 1


def test_changed_resume_gets_a_new_score(client: TestClient, db: Session, student, ai):
    resume_id = create(client, student)
    score(client, student, resume_id)
    make_older(db)
    changes = {"content": {"education": "BSc in CSE"}}
    client.patch(f"{API}/resumes/{resume_id}", json=changes, headers=student)
    ai.answers = [ANSWER | {"structure_score": 20}]
    score(client, student, resume_id)
    db.expire_all()
    saved = client.get(f"{API}/resumes/{resume_id}", headers=student).json()
    assert saved["job_score"] == 69
    assert db.query(ResumeScore).count() == 2


def test_daily_limit(client: TestClient, student, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_limit", 1)
    first, second = create(client, student), create(client, student)
    assert score(client, student, first).status_code == 202
    assert score(client, student, second).status_code == 429


def test_resume_with_almost_nothing(client: TestClient, student, ai):
    resume_id = create(client, student, summary="", projects="")
    assert score(client, student, resume_id).status_code == 409
    assert ai.requests == []


@pytest.mark.parametrize(
    "wrong",
    [{"skills_score": 31}, {"writing_score": 21}, {"improvements": ["One"]}, {"strengths": []}],
)
def test_wrong_ai_answer_is_not_saved(client: TestClient, db: Session, student, ai, wrong: dict):
    ai.answers = [ANSWER | wrong]
    assert score(client, student, create(client, student)).json()["status"] == "failed"
    assert db.query(ResumeScore).count() == 0


def test_only_the_owner(client: TestClient, db: Session, student, make_user):
    resume_id = create(client, student)
    _, other = make_user("other@seu.edu.bd")
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    for headers, status in ((None, 401), (other, 404), (admin, 403)):
        assert score(client, headers, resume_id).status_code == status
    assert db.query(Resume).one().scores == []
