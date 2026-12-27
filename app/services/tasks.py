"""Tasks, rating points, activities and progress. Every feature uses these functions."""

from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import (
    Activity,
    InterviewSession,
    RatingPoint,
    Resume,
    ResumeScore,
    StudentProfile,
    Task,
    User,
)
from app.schemas.dashboard import JobProgress, Progress, TaskCategory
from app.schemas.jobs import ResumeContent

TASK_POINTS = 10
RESUME_POINTS = 50
INTERVIEW_POINTS = 30

# Every student starts with these. They finish by themselves when the work is done.
RESUME_TASK = "Complete your resume"
INTERVIEW_TASK = "Take a mock interview"

# How much each part counts in the total progress, in percent
PROFILE_SHARE = 20
TASKS_SHARE = 40
JOB_SHARE = 40


# --- Tasks ---


def list_tasks(
    db: Session,
    user_id: int,
    *,
    category: TaskCategory | None = None,
    is_completed: bool | None = None,
    limit: int | None = None,
) -> list[Task]:
    """Open tasks first, the closest due date on top. Then the finished ones, newest first."""
    query = select(Task).where(Task.user_id == user_id)
    if category:
        query = query.where(Task.category == category)
    if is_completed is not None:
        done = Task.completed_at.is_not(None)
        query = query.where(done if is_completed else ~done)
    query = query.order_by(
        Task.completed_at.desc().nulls_first(), Task.due_date.asc().nulls_last(), Task.id
    )
    return list(db.scalars(query.limit(limit)))


def finish_task(db: Session, user_id: int, task_id: int) -> Task:
    """Mark the task as done and give its points. Doing it again changes nothing."""
    task = db.scalar(select(Task).where(Task.id == task_id).with_for_update())
    if task is None or task.user_id != user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This task does not exist.")
    if task.completed_at is None:
        if is_starting_task(task):
            raise HTTPException(
                status.HTTP_409_CONFLICT, "This task is marked as done when you finish the work."
            )
        task.completed_at = datetime.now(UTC)
        add_points(db, user_id, source_type="task", source_id=task.id, points=TASK_POINTS)
        add_activity(
            db,
            user_id,
            activity_type="task",
            title=f"Finished: {task.title}"[:200],
            reference_id=task.id,
        )
    db.commit()
    return task


def is_starting_task(task: Task) -> bool:
    return task.study_plan_id is None and task.title in (RESUME_TASK, INTERVIEW_TASK)


def create_starting_tasks(db: Session, user_id: int) -> None:
    """The caller saves them. Work that is already done gives a finished task."""
    now = datetime.now(UTC)
    has_resume = db.scalar(
        select(Resume.id).where(Resume.user_id == user_id, Resume.is_completed).limit(1)
    )
    done = {RESUME_TASK: has_resume is not None, INTERVIEW_TASK: has_mock_interview(db, user_id)}
    db.add_all(
        Task(user_id=user_id, title=title, category="job", completed_at=now if is_done else None)
        for title, is_done in done.items()
    )


def finish_starting_task(db: Session, user_id: int, title: str) -> None:
    """These tasks give no points of their own, the work itself already does."""
    db.execute(
        update(Task)
        .where(
            Task.user_id == user_id,
            Task.title == title,
            Task.study_plan_id.is_(None),
            Task.completed_at.is_(None),
        )
        .values(completed_at=datetime.now(UTC))
    )


def finish_resume(db: Session, user_id: int, resume_id: int) -> None:
    """Points for the first finished resume only, or copies would earn points without end."""
    # Two resumes finished at the same moment wait for each other here. The new resume already
    # holds a small lock on the user, a full lock (no key_share) would make both wait forever.
    db.execute(select(User.id).where(User.id == user_id).with_for_update(key_share=True))
    first = db.scalar(
        select(RatingPoint.id)
        .where(RatingPoint.user_id == user_id, RatingPoint.source_type == "resume")
        .limit(1)
    )
    if first is not None:
        return
    add_points(db, user_id, source_type="resume", source_id=resume_id, points=RESUME_POINTS)
    finish_starting_task(db, user_id, RESUME_TASK)
    add_activity(
        db, user_id, activity_type="resume", title="Completed your resume", reference_id=resume_id
    )


def finish_interview(db: Session, user_id: int, interview_id: int, role: str) -> None:
    """Every finished interview gives points, practising again is good."""
    add_points(
        db,
        user_id,
        source_type="mock_interview",
        source_id=interview_id,
        points=INTERVIEW_POINTS,
    )
    finish_starting_task(db, user_id, INTERVIEW_TASK)
    add_activity(
        db,
        user_id,
        activity_type="interview",
        title=f"Finished a mock interview: {role}",
        reference_id=interview_id,
    )


# --- Rating points ---


def add_points(
    db: Session, user_id: int, *, source_type: str, source_id: int, points: int
) -> None:
    """The same work never gives points twice."""
    db.execute(
        insert(RatingPoint)
        .values(user_id=user_id, source_type=source_type, source_id=source_id, points=points)
        .on_conflict_do_nothing(index_elements=["user_id", "source_type", "source_id"])
    )


def get_rating_points(db: Session, user_id: int) -> int:
    total = select(func.coalesce(func.sum(RatingPoint.points), 0))
    return db.scalar(total.where(RatingPoint.user_id == user_id))


# --- Recent activity ---


def add_activity(
    db: Session, user_id: int, *, activity_type: str, title: str, reference_id: int
) -> None:
    """Add a line to the student's recent activity. The caller saves it with its own changes."""
    db.add(Activity(user_id=user_id, type=activity_type, title=title, reference_id=reference_id))


def delete_activities(
    db: Session, user_id: int, activity_type: str, reference_ids: list[int]
) -> None:
    """Take out the lines about something the student deletes. The caller saves it."""
    db.execute(
        delete(Activity).where(
            Activity.user_id == user_id,
            Activity.type == activity_type,
            Activity.reference_id.in_(reference_ids),
        )
    )


def list_activities(db: Session, user_id: int, limit: int) -> list[Activity]:
    query = select(Activity).where(Activity.user_id == user_id)
    query = query.order_by(Activity.created_at.desc(), Activity.id.desc())
    return list(db.scalars(query.limit(limit)))


# --- Progress ---


def get_progress(db: Session, user_id: int) -> Progress:
    total, completed = db.execute(
        select(func.count(), func.count(Task.completed_at)).where(Task.user_id == user_id)
    ).one()
    has_profile = db.scalar(select(StudentProfile.id).where(StudentProfile.user_id == user_id))
    job = get_job_progress(db, user_id)
    percent = (
        (PROFILE_SHARE if has_profile else 0)
        + (TASKS_SHARE * completed / total if total else 0)
        + JOB_SHARE * job.percent / 100
    )
    return Progress(
        percent=round(percent),
        is_profile_filled=has_profile is not None,
        total_tasks=total,
        completed_tasks=completed,
        job_preparation=job,
    )


def get_job_progress(db: Session, user_id: int) -> JobProgress:
    """The average of three steps: the resume, its job score and a mock interview."""
    resumes = db.scalars(select(Resume).where(Resume.user_id == user_id))
    resume_percent = max((get_resume_percent(resume) for resume in resumes), default=0)
    score = select(ResumeScore.id).join(Resume).where(Resume.user_id == user_id).limit(1)
    has_score = db.scalar(score) is not None
    has_interview = has_mock_interview(db, user_id)
    return JobProgress(
        percent=round((resume_percent + 100 * has_score + 100 * has_interview) / 3),
        resume_percent=resume_percent,
        has_job_score=has_score,
        has_mock_interview=has_interview,
    )


def get_resume_percent(resume: Resume) -> int:
    if resume.source == "uploaded":
        return 100
    return ResumeContent.model_validate(resume.content).get_percent()


def has_mock_interview(db: Session, user_id: int) -> bool:
    query = select(InterviewSession.id).where(
        InterviewSession.user_id == user_id, InterviewSession.completed_at.is_not(None)
    )
    return db.scalar(query.limit(1)) is not None
