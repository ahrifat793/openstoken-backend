from datetime import timedelta
from threading import Event

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.ai import jobs
from app.ai.client import AiError
from app.services import ai_jobs

API = "/api/v1/ai/jobs"


def wait(client: TestClient, headers: dict, job_id: str) -> dict:
    """Ask for the job until it is finished, like the website does."""
    for _ in range(200):
        job = client.get(f"{API}/{job_id}", headers=headers).json()
        if job["status"] != "running":
            return job
        Event().wait(0.01)
    raise AssertionError("The job did not finish")


def test_job_runs_in_the_background(client: TestClient, make_user):
    user, headers = make_user()
    _, other = make_user("other@seu.edu.bd")
    _, admin = make_user("admin@seu.edu.bd", role="admin")
    go = Event()

    def work(db) -> int:
        go.wait(5)
        return 7

    job = ai_jobs.start_job(user.id, "study_plan", work)
    url = f"{API}/{job.id}"
    assert client.get(url, headers=headers).json() == {
        "id": job.id,
        "service": "study_plan",
        "status": "running",
        "result_id": None,
        "error": None,
    }
    assert client.get(url).status_code == 401
    assert client.get(url, headers=other).status_code == 404
    assert client.get(url, headers=admin).status_code == 404
    assert client.get(f"{API}/unknown", headers=headers).status_code == 404

    # The same work can't run twice, other work can
    with pytest.raises(HTTPException) as error:
        ai_jobs.start_job(user.id, "study_plan", work)
    assert error.value.status_code == 409
    career = ai_jobs.start_job(user.id, "career", lambda db: 1)
    assert wait(client, headers, career.id)["status"] == "completed"

    go.set()
    assert wait(client, headers, job.id)["result_id"] == 7
    again = ai_jobs.start_job(user.id, "study_plan", lambda db: 8)
    assert wait(client, headers, again.id)["result_id"] == 8


@pytest.mark.parametrize("problem", [AiError(), RuntimeError("secret detail")])
def test_failed_job(client: TestClient, make_user, problem: Exception):
    user, headers = make_user()

    def work(db) -> int:
        raise problem

    job = wait(client, headers, ai_jobs.start_job(user.id, "career", work).id)
    assert (job["status"], job["result_id"]) == ("failed", None)
    assert job["error"] == "The AI service is busy. Please try again in a moment."
    assert ai_jobs.start_job(user.id, "career", lambda db: 1)


def test_old_jobs_are_forgotten(client: TestClient, make_user):
    user, headers = make_user()
    old = ai_jobs.start_job(user.id, "career", lambda db: 1)
    wait(client, headers, old.id)
    old.finished_at -= jobs.KEEP_FINISHED + timedelta(seconds=1)
    new = ai_jobs.start_job(user.id, "study_plan", lambda db: 1)
    wait(client, headers, new.id)
    assert client.get(f"{API}/{old.id}", headers=headers).status_code == 404
