import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Activity, StudentCourse, StudentSemester, StudyPlan, Task
from app.services import plans as plans_service
from app.utils.helpers import today

API = "/api/v1"
STUDY = f"{API}/ai/study-plans"
IMPROVE = f"{API}/ai/improvement-plans"
BUSY = "The AI service is busy. Please try again in a moment."
CLOSED = "The AI service is closed right now. Please try again later."

pytestmark = pytest.mark.usefixtures("jobs_run_now")


def answer(days: tuple[int, ...] = (2, 5, 7), **values) -> dict:
    tasks = [{"title": f"Task {day}", "description": "Do it", "day": day} for day in days]
    return {"title": "Learn loops", "content": "Day 1-2: start.", "tasks": tasks} | values


@pytest.fixture
def student(make_user):
    return make_user(full_name="Nusrat Jahan", phone="01712345678")


@pytest.fixture(autouse=True)
def good_answer(fake_openai) -> None:
    fake_openai.answers = [answer()]


def study(client: TestClient, headers: dict, goal: str = "Learn Python loops", days: int = 7):
    return client.post(STUDY, json={"goal": goal, "days": days}, headers=headers)


def add_course(db: Session, user_id: int, name: str = "Discrete Math", **values) -> int:
    semester = db.query(StudentSemester).filter_by(user_id=user_id).one_or_none()
    semester = semester or StudentSemester(user_id=user_id, semester_no=5, name="Semester 5")
    course = StudentCourse(course_code=name[:5], course_name=name, credit=3, **values)
    semester.courses.append(course)
    db.add(semester)
    db.commit()
    return course.id


def nothing_saved(db: Session) -> bool:
    return not any(db.query(model).count() for model in (StudyPlan, Task, Activity))


def test_study_plan_and_its_tasks(client: TestClient, db: Session, student, fake_openai):
    fake_openai.answers = [answer(days=(5, 2, 30))]  # 30 is after the last day
    response = study(client, student[1])
    assert response.status_code == 202
    job = client.get(f"{API}/ai/jobs/{response.json()['id']}", headers=student[1]).json()
    assert (job["status"], job["service"]) == ("completed", "study_plan")

    [plan] = client.get(STUDY, headers=student[1]).json()
    assert (plan["id"], plan["title"], plan["course"]) == (job["result_id"], "Learn loops", None)
    dates = [str(today() + timedelta(days=days)) for days in (2, 5, 7)]
    assert [task["due_date"] for task in plan["tasks"]] == dates
    assert client.get(IMPROVE, headers=student[1]).json() == []

    dashboard = client.get(f"{API}/dashboard", headers=student[1]).json()
    titles = [task["title"] for task in dashboard["upcoming_tasks"]]
    assert titles == ["Task 2", "Task 5", "Task 30"]
    activities = client.get(f"{API}/academic/activities", headers=student[1]).json()
    assert [activity["title"] for activity in activities] == ["New plan: Learn loops"]
    # A task of a plan can be finished by hand and gives points
    task_url = f"{API}/tasks/{plan['tasks'][0]['id']}"
    assert client.patch(task_url, json={"is_completed": True}, headers=student[1]).status_code == 200
    assert client.get(f"{API}/me", headers=student[1]).json()["rating_points"] == 10


def test_what_openai_gets_for_a_study_plan(client: TestClient, db: Session, student, fake_openai):
    add_course(db, student[0].id, "Algorithms")
    add_course(db, student[0].id, "Physics", marks=80, grade_point=4, is_completed=True)
    study(client, student[1], goal="পাইথন শিখব, call 01712345678", days=10)
    check, request = fake_openai.requests
    assert request["store"] is False
    assert request["text"]["format"]["strict"] is True
    assert "Current courses: Algorithms\n" in request["input"]
    assert "Number of days: 10" in request["input"]
    assert "Write in simple Bangla" in request["instructions"]
    sent = json.dumps([check, request], ensure_ascii=False)
    for private in ("Nusrat", "01712345678", "someone@"):
        assert private not in sent


def test_improvement_plan(client: TestClient, db: Session, student, fake_openai):
    course_id = add_course(db, student[0].id, marks=42.5, attendance=90)
    client.patch(f"{API}/me/settings", json={"language": "bn"}, headers=student[1])
    response = client.post(IMPROVE, json={"course_id": course_id}, headers=student[1])
    assert response.status_code == 202
    [plan] = client.get(IMPROVE, headers=student[1]).json()
    assert plan["course"]["course_name"] == "Discrete Math"
    assert len(plan["tasks"]) == 3
    assert client.get(STUDY, headers=student[1]).json() == []
    request = fake_openai.requests[-1]
    for fact in ("Marks: 42.5%", "Attendance: 90%", "Marks are low", "Number of days: 14"):
        assert fact in request["input"]
    assert "Write in simple Bangla" in request["instructions"]


def test_improvement_plan_needs_an_own_course_at_risk(
    client: TestClient, db: Session, student, make_user, fake_openai
):
    other, _ = make_user("other@seu.edu.bd")
    for course_id, status in (
        (add_course(db, other.id, marks=10), 404),
        (999999, 404),
        (add_course(db, student[0].id, marks=90, attendance=95), 409),
    ):
        response = client.post(IMPROVE, json={"course_id": course_id}, headers=student[1])
        assert response.status_code == status
    assert fake_openai.requests == []
    assert nothing_saved(db)


WRONG_ANSWERS = [
    "this is not json",
    answer(days=(1, 2)),
    answer(days=(1, 2, 3, 4, 5, 6, 7, 8)),
    answer(days=(0, 1, 2)),
    answer(title="  "),
    answer(content="x" * 6001),
    {"title": "No tasks", "content": "x"},
]


@pytest.mark.parametrize("wrong", WRONG_ANSWERS)
def test_wrong_answer_is_asked_once_more_and_never_saved(
    client: TestClient, db: Session, student, fake_openai, wrong
):
    fake_openai.answers = [wrong]
    job = study(client, student[1]).json()
    assert (job["status"], job["error"], job["result_id"]) == ("failed", BUSY, None)
    assert len(fake_openai.requests) == 3  # one check and two tries
    assert nothing_saved(db)

    fake_openai.answers = [wrong, answer()]
    assert study(client, student[1]).json()["status"] == "completed"


def test_cut_off_or_refused_answer(client: TestClient, db: Session, student, fake_openai):
    fake_openai.status = "incomplete"
    assert study(client, student[1]).json()["error"] == BUSY
    fake_openai.status = "completed"
    fake_openai.answers = ["refusal"]
    assert study(client, student[1]).json()["error"] == "We can't help with this request."
    assert nothing_saved(db)


def test_nothing_is_saved_when_one_part_fails(
    client: TestClient, db: Session, student, monkeypatch
):
    def broken(*args, **values):
        raise RuntimeError("no activity today")

    monkeypatch.setattr(plans_service, "add_activity", broken)
    assert study(client, student[1]).json()["status"] == "failed"
    db.rollback()
    assert nothing_saved(db)


def test_ai_works_by_itself_after_credit_is_added(
    client: TestClient, make_user, student, fake_openai, emails
):
    """No restart and no change in the code: only OpenAI says yes again."""
    make_user("admin@seu.edu.bd", role="admin")
    fake_openai.error = (429, {"code": "credit_balance_exhausted", "message": "x"})
    for _ in range(3):
        assert study(client, student[1]).json()["error"] == CLOSED
    assert len(emails) == 1 and "credit_balance_exhausted" in emails[0][2]
    fake_openai.error = None
    # The failed tries don't count for the daily limit either
    for _ in range(settings.ai_daily_limit):
        assert study(client, student[1]).json()["status"] == "completed"


def test_daily_limit_for_each_kind_of_plan(client: TestClient, db: Session, student, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_limit", 1)
    yesterday = datetime.now(UTC) - timedelta(days=1)
    user_id = student[0].id
    db.add(StudyPlan(user_id=user_id, type="study", title="x", content="x", created_at=yesterday))
    db.commit()
    assert study(client, student[1]).status_code == 202
    assert study(client, student[1]).status_code == 429
    course = {"course_id": add_course(db, user_id, marks=10)}
    assert client.post(IMPROVE, json=course, headers=student[1]).status_code == 202
    assert client.post(IMPROVE, json=course, headers=student[1]).status_code == 429


def test_harmful_goal(client: TestClient, db: Session, student, fake_openai):
    fake_openai.flagged = ["illicit/violent"]
    assert study(client, student[1]).status_code == 422
    fake_openai.flagged = ["self-harm/intent"]
    response = study(client, student[1])
    assert response.status_code == 422
    assert "999" in response.json()["message"]
    assert nothing_saved(db)


@pytest.mark.parametrize(("goal", "days"), [(" ", 7), ("x", 2), ("x", 91), ("x" * 501, 7)])
def test_wrong_input(client: TestClient, student, goal: str, days: int):
    assert study(client, student[1], goal, days).status_code == 422


def test_only_their_own(client: TestClient, student, make_user):
    study(client, student[1])
    _, other = make_user("other@seu.edu.bd")
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    assert client.get(STUDY, headers=other).json() == []
    for url in (STUDY, IMPROVE):
        assert client.get(url, headers=admin).json() == []
        assert client.get(url).status_code == 401
        assert client.post(url, json={}).status_code == 401


def test_course_deleted_while_the_plan_is_written(db: Session, student):
    plan = plans_service.PlanAnswer(**answer())
    plans_service.save_plan(db, student[0].id, "improvement", 999999, plan, 14)
    assert db.query(StudyPlan).one().course_id is None
