import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import InterviewAnswer, InterviewSession, RatingPoint

API = "/api/v1"
URL = f"{API}/ai/interviews"

pytestmark = pytest.mark.usefixtures("jobs_run_now")


@pytest.fixture
def student(make_user) -> dict[str, str]:
    return make_user(full_name="Nusrat Jahan", phone="01712345678")[1]


@pytest.fixture(autouse=True)
def ai(fake_openai):
    fake_openai.answers = [{"question": "Q1?"}]
    return fake_openai


def start(client: TestClient, headers: dict, role: str = "Web developer") -> int:
    response = client.post(URL, json={"target_role": role}, headers=headers)
    assert (response.status_code, response.json()["status"]) == (202, "completed")
    return response.json()["result_id"]


def send(client: TestClient, headers: dict, interview_id: int, number: int, text: str = "My answer"):
    body = {"question_no": number, "answer": text}
    return client.post(f"{URL}/{interview_id}/answers", json=body, headers=headers)


def review(number: int, score: int = 70) -> dict:
    """What the AI says after the answer to this question."""
    after = {"overall_feedback": "Well done"} if number == 5 else {"next_question": f"Q{number + 1}?"}
    return {"score": score, "feedback": f"Feedback {number}"} | after


def answer(client: TestClient, headers: dict, ai, interview_id: int, number: int, score: int = 70):
    ai.answers = [review(number, score)]
    job = send(client, headers, interview_id, number).json()
    assert (job["status"], job["result_id"]) == ("completed", interview_id)


def read(client: TestClient, headers: dict, interview_id: int) -> dict:
    return client.get(f"{URL}/{interview_id}", headers=headers).json()


def test_whole_interview(client: TestClient, db: Session, student, ai):
    profile = {"current_year": 3, "current_semester": 6}
    client.put(f"{API}/me/student-profile", json=profile, headers=student)
    interview_id = start(client, student)
    first = read(client, student, interview_id)
    assert [question["question"] for question in first["questions"]] == ["Q1?"]
    assert (first["answered"], first["total_questions"], first["total_score"]) == (0, 5, None)

    for number, score in enumerate([80, 71, 0, 100, 65], start=1):
        assert client.get(f"{API}/me", headers=student).json()["rating_points"] == 0
        answer(client, student, ai, interview_id, number, score)

    done = read(client, student, interview_id)
    assert done["total_score"] == 63.2
    assert done["feedback"] == "Well done"
    assert done["completed_at"] is not None
    assert [question["question_no"] for question in done["questions"]] == [1, 2, 3, 4, 5]
    assert done["questions"][1] == {
        "question_no": 2,
        "question": "Q2?",
        "answer": "My answer",
        "score": 71,
        "feedback": "Feedback 2",
    }
    assert client.get(f"{API}/me", headers=student).json()["rating_points"] == 30
    finished = client.get(f"{API}/tasks?is_completed=true", headers=student).json()
    assert [task["title"] for task in finished] == ["Take a mock interview"]
    progress = client.get(f"{API}/job-preparation", headers=student).json()["progress"]
    assert progress["has_mock_interview"] is True
    activities = client.get(f"{API}/academic/activities", headers=student).json()
    assert activities[0]["title"] == "Finished a mock interview: Web developer"

    # A finished interview takes no more answers
    calls = len(ai.requests)
    for number in (5, 6):
        assert send(client, student, interview_id, number).status_code == 409
    assert len(ai.requests) == calls
    assert db.query(RatingPoint).count() == 1


def test_stop_and_continue_later(client: TestClient, student, ai):
    interview_id = start(client, student)
    answer(client, student, ai, interview_id, 1)
    answer(client, student, ai, interview_id, 2)
    ai.answers = [{"question": "Other?"}]
    other = start(client, student, "Data analyst")

    interviews = client.get(URL, headers=student).json()
    assert [(row["id"], row["answered"]) for row in interviews] == [(other, 0), (interview_id, 2)]
    saved = read(client, student, interview_id)["questions"]
    assert [question["answer"] for question in saved] == ["My answer", "My answer", None]
    answer(client, student, ai, interview_id, 3)
    assert read(client, student, interview_id)["answered"] == 3


def test_same_question_is_never_answered_twice(client: TestClient, student, ai):
    interview_id = start(client, student)
    answer(client, student, ai, interview_id, 1)
    before = read(client, student, interview_id)
    for number in (1, 3):
        response = send(client, student, interview_id, number, "Again")
        assert response.status_code == 409
        assert "Question 2 is the next one" in response.json()["message"]
    assert read(client, student, interview_id) == before


@pytest.mark.parametrize(
    "wrong",
    [
        review(1, score=101),
        review(1, score=-1),
        {"score": 50, "feedback": "No next question"},
        review(1) | {"feedback": " "},
    ],
)
def test_wrong_ai_answer_changes_nothing(client: TestClient, student, ai, wrong: dict):
    interview_id = start(client, student)
    before = read(client, student, interview_id)
    ai.answers = [wrong]
    assert send(client, student, interview_id, 1).json()["status"] == "failed"
    assert read(client, student, interview_id) == before
    answer(client, student, ai, interview_id, 1)  # The student can try again


def test_first_question_fails(client: TestClient, db: Session, student, ai):
    ai.answers = ["not json"]
    job = client.post(URL, json={"target_role": "Tester"}, headers=student).json()
    assert job["status"] == "failed"
    assert db.query(InterviewSession).count() == 0


def test_what_openai_gets(client: TestClient, db: Session, student, ai):
    interview_id = start(client, student)
    answer(client, student, ai, interview_id, 1, score=55)
    ai.answers = [review(2)]
    send(client, student, interview_id, 2, "আমি পারি, call 01712345678")
    request = ai.requests[-1]
    assert "Role: Web developer" in request["input"]
    assert "Question 1 of 5: Q1?\nAnswer: My answer\nScore: 55" in request["input"]
    assert "Question 2 of 5: Q2?\nAnswer: আমি পারি, call [phone]" in request["input"]
    assert "Write in simple Bangla" in request["instructions"]
    sent = json.dumps(ai.requests, ensure_ascii=False)
    assert "Nusrat" not in sent and "01712345678" not in sent


def test_daily_limit_is_for_new_interviews_only(client: TestClient, student, ai, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_limit", 1)
    interview_id = start(client, student)
    assert client.post(URL, json={"target_role": "x"}, headers=student).status_code == 429
    for number in range(1, 6):
        answer(client, student, ai, interview_id, number)


def test_harmful_answer(client: TestClient, student, ai):
    interview_id = start(client, student)
    ai.flagged = ["hate"]
    assert send(client, student, interview_id, 1).status_code == 422
    assert read(client, student, interview_id)["answered"] == 0


def test_wrong_input(client: TestClient, student):
    for role in (" ", "x" * 101):
        assert client.post(URL, json={"target_role": role}, headers=student).status_code == 422
    interview_id = start(client, student)
    for text in ("  ", "x" * 3001):
        assert send(client, student, interview_id, 1, text).status_code == 422
    assert send(client, student, interview_id, 0).status_code == 422


def test_only_the_owner(client: TestClient, db: Session, student, make_user):
    interview_id = start(client, student)
    _, other = make_user("other@seu.edu.bd")
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    assert client.get(URL, headers=other).json() == []
    for headers, status in ((None, 401), (other, 404), (admin, 403)):
        assert client.get(f"{URL}/{interview_id}", headers=headers).status_code == status
        assert send(client, headers, interview_id, 1).status_code == status
    assert db.query(InterviewAnswer).one().answer is None
