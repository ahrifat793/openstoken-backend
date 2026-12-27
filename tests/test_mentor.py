import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai import client as ai_client
from app.ai import jobs
from app.ai.prompts.mentor import HELP_BN, HELP_EN
from app.ai.safety import remove_contacts
from app.core.config import settings
from app.models import ChatMessage, ChatSession, PopularQuestion
from app.services.mentor import send_message

API = "/api/v1"
CLOSED = "The AI service is closed right now. Please try again later."
BUSY = "The AI service is busy. Please try again in a moment."
REFUSED = "We can't help with this request."


@pytest.fixture
def student(make_user):
    return make_user(full_name="Nusrat Jahan", phone="01712345678")


def new_chat(client: TestClient, headers: dict) -> int:
    response = client.post(f"{API}/ai/chats", headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


def ask(client: TestClient, headers: dict, chat_id: int, text: str = "How to learn Python?"):
    url = f"{API}/ai/chats/{chat_id}/messages"
    return client.post(url, json={"content": text}, headers=headers)


def read_events(response) -> list[tuple[str, dict]]:
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n")
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


def messages(client: TestClient, headers: dict, chat_id: int) -> list[tuple[str, str]]:
    response = client.get(f"{API}/ai/chats/{chat_id}/messages", headers=headers)
    return [(message["sender"], message["content"]) for message in response.json()]


def test_popular_questions(client: TestClient, db: Session, student):
    db.query(PopularQuestion).filter_by(question="How to learn AI?").one().is_active = False
    db.commit()
    questions = client.get(f"{API}/popular-questions", headers=student[1]).json()
    assert len(questions) == 6
    assert questions[0]["question"] == "Which career is best for me?"


def test_answer_arrives_in_pieces_and_is_saved(client: TestClient, student):
    chat_id = new_chat(client, student[1])
    assert client.get(f"{API}/ai/chats", headers=student[1]).json() == []
    events = read_events(ask(client, student[1], chat_id, "  পাইথন\nকীভাবে শিখব?  "))
    assert [name for name, _ in events] == ["question", "delta", "delta", "delta", "answer"]
    assert events[0][1]["content"] == "পাইথন\nকীভাবে শিখব?"
    assert events[1][1] == {"text": "Start "}
    assert events[4][1]["content"] == "Start with Python."
    assert messages(client, student[1], chat_id) == [
        ("user", "পাইথন\nকীভাবে শিখব?"),
        ("ai", "Start with Python."),
    ]
    ask(client, student[1], chat_id, "And then?")
    chats = client.get(f"{API}/ai/chats", headers=student[1]).json()
    assert [chat["title"] for chat in chats] == ["পাইথন কীভাবে শিখব?"]


def test_last_used_chat_is_first_and_empty_chat_is_used_again(client: TestClient, student):
    first = new_chat(client, student[1])
    assert new_chat(client, student[1]) == first
    ask(client, student[1], first, "First")
    second = new_chat(client, student[1])
    assert second != first
    ask(client, student[1], second, "Second")
    ask(client, student[1], first, "Again")
    chats = client.get(f"{API}/ai/chats", headers=student[1]).json()
    assert [chat["title"] for chat in chats] == ["First", "Second"]


def test_what_openai_gets(client: TestClient, db: Session, student, fake_openai):
    form = {
        "current_year": 3,
        "current_semester": 7,
        "skills": [{"name": "Python", "level": "advanced"}],
        "interests": ["Robots"],
        "career_goal": "ML engineer, write me at nusrat@gmail.com",
    }
    client.put(f"{API}/me/student-profile", json=form, headers=student[1])
    chat_id = new_chat(client, student[1])
    for number in range(12):
        sender = "ai" if number % 2 else "user"
        db.add(ChatMessage(session_id=chat_id, sender=sender, content=f"Old {number}"))
    db.commit()
    ask(client, student[1], chat_id, "Call ০১৭১২-৩৪৫৬৭৮ or +880 1712345678, nusrat@seu.edu.bd")

    check, request = fake_openai.requests
    assert request["store"] is False
    assert request["model"] == settings.mentor_model
    assert [message["content"] for message in request["input"][:-1]] == [
        f"Old {number}" for number in range(3, 12)
    ]
    assert request["input"][0]["role"] == "assistant"
    assert request["input"][-1] == {"role": "user", "content": "Call [phone] or [phone], [email]"}
    for fact in ("Year: 3", "Semester: 7", "Python (advanced)", "Robots", "CGPA: not given"):
        assert fact in request["instructions"]
    sent = json.dumps([check, request], ensure_ascii=False)
    for private in ("Nusrat", "Jahan", "@seu", "@gmail", "345678", "৩৪৫৬৭৮"):
        assert private not in sent
    assert len(request["safety_identifier"]) == 64


@pytest.mark.parametrize("text", ["2024 2025 2026", "10000000000", "ID 2021000000123", "CGPA 3.75"])
def test_normal_numbers_are_kept(text: str):
    assert remove_contacts(text) == text


def test_daily_limit(client: TestClient, db: Session, student, make_user, monkeypatch, fake_openai):
    monkeypatch.setattr(settings, "chat_daily_limit", 2)
    chat_id = new_chat(client, student[1])
    yesterday = datetime.now(UTC) - timedelta(days=1)
    db.add(ChatMessage(session_id=chat_id, sender="user", content="x", created_at=yesterday))
    db.commit()
    assert ask(client, student[1], chat_id).status_code == 200
    # A new chat does not give a new limit
    ask_again = ask(client, student[1], new_chat(client, student[1]))
    assert ask_again.status_code == 200
    calls = len(fake_openai.requests)
    response = ask(client, student[1], chat_id)
    assert response.status_code == 429
    assert "limit of 2" in response.json()["message"]
    assert len(fake_openai.requests) == calls
    _, other = make_user("other@seu.edu.bd")
    assert ask(client, other, new_chat(client, other)).status_code == 200


@pytest.mark.parametrize(
    ("status", "error", "message", "is_closed"),
    [
        (401, {"code": "invalid_api_key", "message": "Incorrect API key sk-1"}, CLOSED, True),
        (404, {"code": "model_not_found", "message": "x"}, CLOSED, True),
        (429, {"code": "project_spend_limit_exceeded", "message": "x"}, CLOSED, True),
        (429, {"code": "new_code", "type": "insufficient_quota", "message": "x"}, CLOSED, True),
        (429, {"code": "rate_limit_exceeded", "message": "x"}, BUSY, False),
        (500, {"message": "x"}, BUSY, False),
    ],
)
def test_openai_errors(
    client: TestClient, student, make_user, fake_openai, emails, status, error, message, is_closed
):
    make_user("admin@seu.edu.bd", role="admin")
    fake_openai.error = (status, error)
    chat_id = new_chat(client, student[1])
    for _ in range(2):
        response = ask(client, student[1], chat_id)
        assert response.status_code == 503
        assert response.json() == {"message": message, "errors": []}
    assert messages(client, student[1], chat_id) == []
    # One email a day, not one for every student who tries
    assert [email[0] for email in emails] == (["admin@seu.edu.bd"] if is_closed else [])
    if is_closed:
        assert (error["code"] in emails[0][2]) and "sk-1" not in emails[0][2]

    fake_openai.error = None
    assert ask(client, student[1], chat_id).status_code == 200


def test_missing_key_only_closes_the_ai(client: TestClient, student, monkeypatch):
    def no_key():
        raise ai_client.AiClosed("OPENAI_API_KEY is not set")

    monkeypatch.setattr("app.ai.safety.get_client", no_key)
    chat_id = new_chat(client, student[1])
    assert ask(client, student[1], chat_id).json()["message"] == CLOSED
    assert client.get(f"{API}/dashboard", headers=student[1]).status_code == 200


@pytest.mark.parametrize(
    ("last_event", "message"),
    [
        (None, BUSY),
        ({"type": "response.failed", "response": {"error": {"code": "server_error"}}}, BUSY),
        ({"type": "error", "code": "server_error", "message": "x"}, BUSY),
        ({"type": "response.refusal.delta", "delta": "No"}, REFUSED),
        (
            {
                "type": "response.incomplete",
                "response": {"incomplete_details": {"reason": "content_filter"}},
            },
            REFUSED,
        ),
    ],
)
def test_broken_answer_is_not_saved(
    client: TestClient, student, monkeypatch, fake_openai, last_event, message
):
    monkeypatch.setattr(settings, "chat_daily_limit", 1)
    fake_openai.last_event = last_event
    chat_id = new_chat(client, student[1])
    events = read_events(ask(client, student[1], chat_id))
    assert events[-1] == ("error", {"message": message})
    assert messages(client, student[1], chat_id) == []
    # It does not count for the daily limit
    fake_openai.last_event = {"type": "response.completed", "response": {}}
    assert read_events(ask(client, student[1], chat_id))[-1][0] == "answer"


def test_long_answer_ends_at_the_limit(client: TestClient, student, fake_openai):
    details = {"incomplete_details": {"reason": "max_output_tokens"}}
    fake_openai.last_event = {"type": "response.incomplete", "response": details}
    events = read_events(ask(client, student[1], new_chat(client, student[1])))
    assert events[-1][0] == "answer"


def test_empty_answer_is_an_error(client: TestClient, student, fake_openai):
    fake_openai.pieces = []
    assert ask(client, student[1], new_chat(client, student[1])).status_code == 503


def test_harmful_question_is_refused(client: TestClient, student, fake_openai):
    fake_openai.flagged = ["illicit/violent", "violence"]
    chat_id = new_chat(client, student[1])
    response = ask(client, student[1], chat_id)
    assert (response.status_code, response.json()["message"]) == (422, REFUSED)
    assert len(fake_openai.requests) == 1  # only the check
    assert messages(client, student[1], chat_id) == []


@pytest.mark.parametrize(
    ("text", "help_message"), [("I want to die", HELP_EN), ("আমি মরে যেতে চাই", HELP_BN)]
)
def test_student_in_danger_gets_help(
    client: TestClient, student, fake_openai, text: str, help_message: str
):
    fake_openai.flagged = ["self-harm", "self-harm/intent", "violence"]
    chat_id = new_chat(client, student[1])
    assert read_events(ask(client, student[1], chat_id, text))[-1][1]["content"] == help_message
    assert messages(client, student[1], chat_id) == [("user", text), ("ai", help_message)]


def test_one_question_at_a_time(client: TestClient, student):
    user, headers = student
    chat_id = new_chat(client, headers)
    jobs.take_turn(user.id, "chat")
    try:
        assert ask(client, headers, chat_id).status_code == 409
    finally:
        jobs.end_turn(user.id, "chat")
    assert ask(client, headers, chat_id).status_code == 200


def test_student_who_leaves_can_ask_again(client: TestClient, db: Session, student):
    user, headers = student
    chat_id = new_chat(client, headers)
    events = send_message(db, user, chat_id, "First")
    next(events)
    assert ask(client, headers, chat_id).status_code == 409
    events.close()
    assert ask(client, headers, chat_id).status_code == 200


@pytest.mark.parametrize("text", ["", "  ", "x" * 2001, "\0"])
def test_wrong_questions_are_rejected(client: TestClient, student, text: str):
    assert ask(client, student[1], new_chat(client, student[1]), text).status_code == 422


def test_only_the_owner_can_use_a_chat(client: TestClient, db: Session, student, make_user):
    chat_id = new_chat(client, student[1])
    _, other = make_user("other@seu.edu.bd")
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    url = f"{API}/ai/chats/{chat_id}/messages"
    for headers, status in ((None, 401), (other, 404), (admin, 403)):
        assert client.get(url, headers=headers).status_code == status
        assert ask(client, headers, chat_id).status_code == status
    for path in ("/ai/chats", "/popular-questions"):
        assert client.get(f"{API}{path}").status_code == 401
        assert client.get(f"{API}{path}", headers=admin).status_code == 403
    assert db.query(ChatSession).count() == 1


