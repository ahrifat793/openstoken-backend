import re

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Job, User
from app.schemas.jobs import JobChanges, JobOut, JobType, NewJob
from app.services.profile import get_student_profile
from app.utils.helpers import today

# Words of a career goal that say nothing about the field of work
FILLER_WORDS = set(
    "a an the i my me to in of at as for and or be become becoming want wants would like get "
    "work working job career intern internship junior senior good great".split()
)
ROLE_WORDS = {"engineer", "engineering", "developer", "development"}


def list_jobs(
    db: Session, user: User, *, job_type: JobType | None, is_open: bool | None, search: str
) -> list[JobOut]:
    """Open jobs have the best matches for this user first.

    Only admins can also see the ended ones, and they get the full list with the newest first.
    """
    if user.role == "student" and is_open is None:
        is_open = True
    query = select(Job).order_by(Job.id.desc())
    if job_type:
        query = query.where(Job.type == job_type)
    if user.role == "student":
        query = query.where(Job.deadline >= today())
    if is_open is not None:
        query = query.where(Job.deadline >= today() if is_open else Job.deadline < today())
    if search := search.strip():
        query = query.where(
            or_(
                Job.title.icontains(search, autoescape=True),
                Job.company.icontains(search, autoescape=True),
            )
        )
    jobs = db.scalars(query).all()
    if not is_open:
        return [to_output(job) for job in jobs]

    profile = get_student_profile(db, user)
    skills = [skill.name for skill in profile.skills]
    matches = {job.id: count_matches(job, skills, profile.career_goal) for job in jobs}
    jobs = sorted(jobs, key=lambda job: (-matches[job.id], job.deadline, job.id))
    return [to_output(job, suits_you=matches[job.id] > 0) for job in jobs]


def to_output(job: Job, *, suits_you: bool = False) -> JobOut:
    return JobOut(
        id=job.id,
        title=job.title,
        company=job.company,
        type=job.type,
        description=job.description,
        apply_url=job.apply_url,
        deadline=job.deadline,
        is_open=job.deadline >= today(),
        suits_you=suits_you,
    )


# --- Matching with the student ---


def count_matches(job: Job, skills: list[str], career_goal: str | None) -> int:
    """How many of the skills the job mentions, plus one if the job is what the student wants."""
    text = f"{job.title}\n{job.description or ''}"
    return sum(mentions(text, skill) for skill in skills) + fits_goal(job.title, career_goal)


def mentions(text: str, skill: str) -> bool:
    """Find the skill as a whole word: "Java" is not in "JavaScript", and "C" is not in "C++"."""
    # Short names like Go, C or R must also have the same letter case
    flags = re.IGNORECASE if len(skill) > 2 else 0
    return re.search(rf"(?<![\w+#]){re.escape(skill)}(?![\w+#])", text, flags) is not None


def fits_goal(title: str, career_goal: str | None) -> bool:
    goal = split_words(career_goal or "") - FILLER_WORDS
    # "Machine learning engineer" also fits a "Machine Learning Intern"
    wanted = goal - ROLE_WORDS or goal
    return bool(wanted) and wanted <= split_words(title)


def split_words(text: str) -> set[str]:
    # "Front-end" and "Frontend" are the same word
    return set(re.split(r"[\s,./&()|:;!?]+", text.lower().replace("-", ""))) - {""}


# --- Management ---


def create_job(db: Session, admin: User, data: NewJob) -> JobOut:
    if data.deadline < today():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "The last date to apply has already passed."
        )
    job = Job(**data.model_dump(), created_by=admin.id)
    db.add(job)
    db.commit()
    return to_output(job)


def update_job(db: Session, job_id: int, changes: JobChanges) -> JobOut:
    job = get_job(db, job_id)
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(job, field, value)
    db.commit()
    return to_output(job)


def delete_job(db: Session, job_id: int) -> None:
    db.delete(get_job(db, job_id))
    db.commit()


def get_job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This job does not exist.")
    return job
