from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import InterviewSession, Job, Resume, ResumeScore, Task
from app.utils.helpers import today

API = "/api/v1"
FULL = dict.fromkeys(
    ["name", "email", "phone", "summary", "education", "skills", "projects", "experience"], "x"
)
FORM = {"current_year": 3, "current_semester": 6, "skills": [{"name": "Python"}]}


@pytest.fixture
def student(make_user):
    return make_user()


def get(client: TestClient, headers: dict, path: str, **params):
    response = client.get(f"{API}{path}", params=params, headers=headers)
    assert response.status_code == 200
    return response.json()


def fill_profile(client: TestClient, headers: dict) -> None:
    response = client.put(f"{API}/me/student-profile", json=FORM, headers=headers)
    assert response.status_code == 200


def finish(client: TestClient, headers: dict, task_id: int, done: bool | None = True):
    body = {"is_completed": done}
    return client.patch(f"{API}/tasks/{task_id}", json=body, headers=headers)


def add_task(db: Session, user_id: int, title: str = "Read chapter 1", **values) -> int:
    task = Task(user_id=user_id, title=title, **({"category": "study"} | values))
    db.add(task)
    db.commit()
    return task.id


def test_empty_dashboard_of_a_new_student(client: TestClient, student):
    job = {
        "percent": 0,
        "resume_percent": 0,
        "has_job_score": False,
        "has_mock_interview": False,
    }
    assert get(client, student[1], "/dashboard") == {
        "progress": {
            "percent": 0,
            "is_profile_filled": False,
            "total_tasks": 0,
            "completed_tasks": 0,
            "job_preparation": job,
        },
        "rating_points": 0,
        "skills": [],
        "upcoming_tasks": [],
    }
    assert get(client, student[1], "/job-preparation") == {
        "progress": job,
        "job_score": None,
        "suggested_jobs": [],
        "upcoming_tasks": [],
    }
    assert get(client, student[1], "/tasks") == []


def test_first_profile_gives_two_starting_tasks_once(client: TestClient, student):
    fill_profile(client, student[1])
    fill_profile(client, student[1])
    tasks = get(client, student[1], "/tasks")
    assert [task["title"] for task in tasks] == ["Complete your resume", "Take a mock interview"]
    assert {task["category"] for task in tasks} == {"job"}
    dashboard = get(client, student[1], "/dashboard")
    assert dashboard["progress"]["percent"] == 20  # only the profile
    assert dashboard["skills"] == [{"name": "Python", "level": "beginner"}]
    # These two can't be ticked without doing the work
    assert finish(client, student[1], tasks[0]["id"]).status_code == 409


def test_finished_task_changes_points_and_dashboard(client: TestClient, db: Session, student):
    user, headers = student
    task_id = add_task(db, user.id)
    add_task(db, user.id, "Read chapter 2")
    for _ in range(2):  # the second time changes nothing
        assert finish(client, headers, task_id).json()["completed_at"] is not None
    dashboard = get(client, headers, "/dashboard")
    assert dashboard["rating_points"] == 10
    assert dashboard["progress"]["completed_tasks"] == 1
    assert dashboard["progress"]["percent"] == 20  # half of the tasks share
    assert [task["title"] for task in dashboard["upcoming_tasks"]] == ["Read chapter 2"]
    me = get(client, headers, "/me")
    assert (me["rating_points"], me["progress"]) == (10, 20)
    activities = get(client, headers, "/academic/activities")
    assert [activity["title"] for activity in activities] == ["Finished: Read chapter 1"]
    assert finish(client, headers, task_id, done=False).status_code == 422
    assert finish(client, headers, task_id, done=None).status_code == 422


def test_resume_finishes_its_task(client: TestClient, student):
    fill_profile(client, student[1])
    client.post(f"{API}/resumes", json={"content": FULL}, headers=student[1])
    open_tasks = get(client, student[1], "/tasks", is_completed=False)
    assert [task["title"] for task in open_tasks] == ["Take a mock interview"]
    dashboard = get(client, student[1], "/dashboard")
    assert dashboard["rating_points"] == 50  # no extra points for the task
    # 20 profile + half of 40 for tasks + 40 * 33%
    assert dashboard["progress"]["job_preparation"]["percent"] == 33
    assert dashboard["progress"]["percent"] == 53


def test_resume_made_before_the_profile(client: TestClient, student):
    client.post(f"{API}/resumes", json={"content": FULL}, headers=student[1])
    fill_profile(client, student[1])
    done = get(client, student[1], "/tasks", is_completed=True)
    assert [task["title"] for task in done] == ["Complete your resume"]
    assert get(client, student[1], "/me")["rating_points"] == 50


def test_everything_done_is_100_percent(client: TestClient, db: Session, student):
    user, headers = student
    resume = client.post(f"{API}/resumes", json={"content": FULL}, headers=headers).json()
    db.add(ResumeScore(resume_id=resume["id"], score=81))
    db.add(InterviewSession(user_id=user.id, target_role="Dev", completed_at=user.created_at))
    db.commit()
    fill_profile(client, headers)
    assert get(client, headers, "/dashboard")["progress"]["percent"] == 100
    preparation = get(client, headers, "/job-preparation")
    assert preparation["job_score"] == 81
    assert preparation["progress"]["percent"] == 100
    assert preparation["upcoming_tasks"] == []


def test_unfinished_work_counts_partly(client: TestClient, db: Session, student):
    user, headers = student
    db.add(InterviewSession(user_id=user.id, target_role="Dev"))  # not finished
    db.commit()
    half = dict(list(FULL.items())[:4])
    for content in ({"name": "x"}, half):
        client.post(f"{API}/resumes", json={"content": content}, headers=headers)
    progress = get(client, headers, "/job-preparation")["progress"]
    assert progress["resume_percent"] == 50  # the best resume
    assert progress["has_mock_interview"] is False
    assert progress["percent"] == 17


def test_order_and_category_of_tasks(client: TestClient, db: Session, student):
    user, headers = student
    add_task(db, user.id, "No date")
    add_task(db, user.id, "Later", due_date=today() + timedelta(days=5))
    add_task(db, user.id, "Soon", due_date=today(), category="job")
    finish(client, headers, add_task(db, user.id, "Done", due_date=today()))
    assert [t["title"] for t in get(client, headers, "/tasks")] == [
        "Soon",
        "Later",
        "No date",
        "Done",
    ]
    assert [t["title"] for t in get(client, headers, "/tasks", category="job")] == ["Soon"]
    for number in range(5):
        add_task(db, user.id, f"More {number}")
    assert len(get(client, headers, "/dashboard")["upcoming_tasks"]) == 5


def test_suggested_jobs_match_the_student(client: TestClient, db: Session, student):
    fill_profile(client, student[1])
    for title, days in (("Python Developer", 3), ("Accountant", 3), ("Old Python job", -1)):
        deadline = today() + timedelta(days=days)
        db.add(Job(title=title, company="x", type="job", apply_url="x", deadline=deadline))
    db.commit()
    jobs = get(client, student[1], "/job-preparation")["suggested_jobs"]
    assert [job["title"] for job in jobs] == ["Python Developer"]


def test_only_the_student_can_see_and_finish_their_tasks(
    client: TestClient, db: Session, student, make_user
):
    task_id = add_task(db, student[0].id)
    _, other = make_user("other@seu.edu.bd")
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    assert finish(client, other, task_id).status_code == 404
    assert finish(client, admin, task_id).status_code == 404
    assert get(client, other, "/tasks") == []
    for path in ("/dashboard", "/tasks", "/job-preparation"):
        assert client.get(f"{API}{path}").status_code == 401
        assert client.get(f"{API}{path}", headers=admin).status_code == 200
    assert get(client, admin, "/tasks") == []
    assert db.get(Task, task_id).completed_at is None
