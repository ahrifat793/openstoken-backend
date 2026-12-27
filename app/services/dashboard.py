from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Resume, ResumeScore, User
from app.schemas.dashboard import Dashboard, JobPreparation, TaskOut
from app.services.jobs import list_jobs
from app.services.profile import get_student_profile
from app.services.tasks import get_job_progress, get_progress, get_rating_points, list_tasks

# How many tasks and jobs are shown before "see all"
SHORT_LIST = 5


def get_dashboard(db: Session, user: User) -> Dashboard:
    return Dashboard(
        progress=get_progress(db, user.id),
        rating_points=get_rating_points(db, user.id),
        skills=get_student_profile(db, user).skills,
        upcoming_tasks=upcoming_tasks(db, user),
    )


def get_job_preparation(db: Session, user: User) -> JobPreparation:
    newest_score = (
        select(ResumeScore.score)
        .join(Resume)
        .where(Resume.user_id == user.id)
        .order_by(ResumeScore.created_at.desc(), ResumeScore.id.desc())
        .limit(1)
    )
    jobs = list_jobs(db, user, job_type=None, is_open=True, search="")
    return JobPreparation(
        progress=get_job_progress(db, user.id),
        job_score=db.scalar(newest_score),
        suggested_jobs=[job for job in jobs if job.suits_you][:SHORT_LIST],
        upcoming_tasks=upcoming_tasks(db, user),
    )


def upcoming_tasks(db: Session, user: User) -> list[TaskOut]:
    tasks = list_tasks(db, user.id, is_completed=False, limit=SHORT_LIST)
    return [TaskOut.model_validate(task) for task in tasks]
