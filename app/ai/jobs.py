"""AI work that runs in the background. Kept in memory, so the app must run as one process."""

import logging
import secrets
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Literal

from app.ai.client import AiError

logger = logging.getLogger("uvicorn.error")

KEEP_FINISHED = timedelta(hours=1)


@dataclass
class Job:
    user_id: int
    service: str
    id: str = field(default_factory=secrets.token_urlsafe)
    status: Literal["running", "completed", "failed"] = "running"
    result_id: int | None = None
    error: str | None = None
    finished_at: datetime | None = None


class AlreadyRunning(Exception):
    """The student already has the same AI work running."""


workers = ThreadPoolExecutor(max_workers=10, thread_name_prefix="ai-job")
jobs: dict[str, Job] = {}
running: set[tuple[int, str]] = set()
lock = Lock()


def take_turn(user_id: int, service: str) -> None:
    with lock:
        if (user_id, service) in running:
            raise AlreadyRunning
        running.add((user_id, service))


def end_turn(user_id: int, service: str) -> None:
    with lock:
        running.discard((user_id, service))


def start_job(user_id: int, service: str, work: Callable[[], int]) -> Job:
    """Run the work in the background. It returns the id of the row it saved."""
    take_turn(user_id, service)
    job = Job(user_id=user_id, service=service)
    keep(job)
    workers.submit(run, job, work)
    return job


def finished_job(user_id: int, service: str, result_id: int) -> Job:
    """For a result that is already there, so the website can treat it like any other job."""
    job = Job(
        user_id=user_id,
        service=service,
        status="completed",
        result_id=result_id,
        finished_at=datetime.now(UTC),
    )
    keep(job)
    return job


def keep(job: Job) -> None:
    with lock:
        too_old = datetime.now(UTC) - KEEP_FINISHED
        for old in [old for old in jobs.values() if old.finished_at and old.finished_at < too_old]:
            del jobs[old.id]
        jobs[job.id] = job


def run(job: Job, work: Callable[[], int]) -> None:
    try:
        job.result_id = work()
        job.status = "completed"
    except Exception as error:
        if not isinstance(error, AiError):
            logger.exception("AI job '%s' failed", job.service)
        job.error = error.message if isinstance(error, AiError) else AiError.message
        job.status = "failed"
    finally:
        job.finished_at = datetime.now(UTC)
        end_turn(job.user_id, job.service)


def get_job(user_id: int, job_id: str) -> Job | None:
    """Only the student who started the job can find it."""
    job = jobs.get(job_id)
    return job if job and job.user_id == user_id else None
