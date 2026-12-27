"""Shared by all AI services: the daily limit, one job at a time, and errors of the AI."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import jobs
from app.ai.client import AiClosed, AiError
from app.core.database import SessionLocal
from app.models import User
from app.utils.email import send_email
from app.utils.helpers import today

# Admins get at most one email a day about a closed AI service
last_alert: date | None = None


def check_daily_limit(used: int, limit: int) -> None:
    if used >= limit:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"You have reached today's limit of {limit}. Please come back tomorrow.",
        )


def already_running() -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, "Please wait until the last one is finished.")


@contextmanager
def one_at_a_time(user_id: int, service: str) -> Iterator[None]:
    try:
        jobs.take_turn(user_id, service)
    except jobs.AlreadyRunning:
        raise already_running() from None
    try:
        yield
    finally:
        jobs.end_turn(user_id, service)


def start_job(user_id: int, service: str, work: Callable[[], int]) -> jobs.Job:
    def work_and_report() -> int:
        try:
            return work()
        except AiError as error:
            with SessionLocal() as db:
                report_error(db, error)
            raise

    try:
        return jobs.start_job(user_id, service, work_and_report)
    except jobs.AlreadyRunning:
        raise already_running() from None


def get_job(user: User, job_id: str) -> jobs.Job:
    job = jobs.get_job(user.id, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This job does not exist.")
    return job


def report_error(db: Session, error: AiError) -> HTTPException:
    """Tell the admins when only they can fix it. Returns the error for the student."""
    global last_alert
    if isinstance(error, AiClosed) and last_alert != today():
        last_alert = today()
        emails = list(db.scalars(select(User.email).where(User.role == "admin")))
        db.commit()  # Don't keep the database waiting for the email server
        for email in emails:
            send_email(
                email,
                "The AI service is closed",
                "Students can't use the AI on OPEN STOKEN AI right now.\n\n"
                f"Reason from OpenAI: {error.reason}\n\n"
                "Check the credit, the spend limit and the API key at platform.openai.com.",
            )
    return HTTPException(error.status_code, error.message)
