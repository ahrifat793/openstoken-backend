import re
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.ai.client import get_answer
from app.ai.jobs import Job, finished_job
from app.ai.prompts import resume_score as score_prompt
from app.ai.safety import get_safety_id, remove_contacts
from app.ai.schemas import ResumeScoreAnswer
from app.core.config import settings
from app.models import Resume, ResumeScore, User
from app.schemas.jobs import (
    NewResume,
    ResumeChanges,
    ResumeContent,
    ResumeOut,
    ResumeSummary,
)
from app.services.ai_jobs import (
    check_daily_limit,
    check_student_text,
    get_language_rule,
    start_job,
)
from app.services.profile import get_student_profile
from app.services.tasks import finish_resume, get_resume_percent
from app.utils.file_upload import delete_upload, get_upload_path, save_upload
from app.utils.helpers import start_of_today
from app.utils.pdf import PdfError, get_pdf_type, make_resume_pdf, read_pdf

MAX_RESUMES = 20
MAX_PDF_MB = 5
# A PDF with less text than this is a scan or a photo
MIN_LETTERS = 50
# The AI reads the first part of a very long PDF
MAX_SCORED_LETTERS = 20_000

SECTIONS = ["summary", "education", "skills", "projects", "experience"]


def list_resumes(db: Session, user: User) -> list[ResumeSummary]:
    """The last changed one first."""
    query = select(Resume).where(Resume.user_id == user.id).options(selectinload(Resume.scores))
    resumes = db.scalars(query.order_by(Resume.updated_at.desc(), Resume.id.desc()))
    return [ResumeSummary(**summary(resume)) for resume in resumes]


def summary(resume: Resume) -> dict:
    return {
        "id": resume.id,
        "title": resume.title,
        "source": resume.source,
        "percent": get_resume_percent(resume),
        "is_completed": resume.is_completed,
        # The newest score is first
        "job_score": resume.scores[0].score if resume.scores else None,
        "updated_at": resume.updated_at,
    }


def resume_output(resume: Resume) -> ResumeOut:
    return ResumeOut(
        **summary(resume),
        content=resume.content,
        score_feedback=resume.scores[0].feedback if resume.scores else None,
    )


def get_resume(db: Session, user: User, resume_id: int) -> Resume:
    resume = db.get(Resume, resume_id)
    if resume is None or resume.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This resume does not exist.")
    return resume


def create_resume(db: Session, user: User, data: NewResume) -> ResumeOut:
    check_number_of_resumes(db, user)
    content = data.content or ResumeContent(
        name=user.full_name,
        email=user.email,
        phone=user.phone or "",
        skills=", ".join(skill.name for skill in get_student_profile(db, user).skills),
    )
    resume = Resume(user_id=user.id, title=data.title, source="built")
    return save_content(db, resume, content)


def update_resume(db: Session, user: User, resume_id: int, changes: ResumeChanges) -> ResumeOut:
    resume = get_resume(db, user, resume_id)
    # Changes that arrive together are added to each other instead of overwriting
    db.refresh(resume, with_for_update=True)
    if changes.title:
        resume.title = changes.title
    if not changes.content:
        db.commit()
        return resume_output(resume)
    if resume.source == "uploaded":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "An uploaded resume can't be edited. Upload a new file."
        )
    new_sections = changes.content.model_dump(exclude_unset=True)
    return save_content(db, resume, ResumeContent(**(resume.content | new_sections)))


def save_content(db: Session, resume: Resume, content: ResumeContent) -> ResumeOut:
    resume.content = content.model_dump()
    resume.is_completed = content.get_percent() == 100
    db.add(resume)
    db.flush()
    if resume.is_completed:
        finish_resume(db, resume.user_id, resume.id)
    db.commit()
    return resume_output(resume)


def upload_resume(db: Session, user: User, file: UploadFile) -> ResumeOut:
    check_number_of_resumes(db, user)
    url = save_upload(
        file.file, "resumes", get_type=get_pdf_type, allowed="PDF", max_mb=MAX_PDF_MB
    )
    try:
        text = read_pdf(get_upload_path(url))
        if len("".join(text.split())) < MIN_LETTERS:
            raise PdfError("We can't find text in this PDF. Upload one that is not a scan or photo.")
        resume = Resume(
            user_id=user.id,
            title=title_from_file_name(file.filename),
            source="uploaded",
            file_url=url,
            is_completed=True,
        )
        db.add(resume)
        db.flush()
        finish_resume(db, user.id, resume.id)
        db.commit()
    except PdfError as error:
        delete_upload(url)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    except Exception:
        delete_upload(url)
        raise
    return resume_output(resume)


def title_from_file_name(file_name: str | None) -> str:
    name = re.sub(r"[\x00-\x1f\x7f]", " ", Path(file_name or "").stem)
    return " ".join(name.split())[:150] or "Uploaded resume"


def check_number_of_resumes(db: Session, user: User) -> None:
    count = db.scalar(select(func.count()).select_from(Resume).where(Resume.user_id == user.id))
    if count >= MAX_RESUMES:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"You can keep up to {MAX_RESUMES} resumes."
        )


def download_resume(db: Session, user: User, resume_id: int) -> tuple[str, bytes]:
    """Return the file name and the PDF itself."""
    resume = get_resume(db, user, resume_id)
    file_name = f"{resume.title}.pdf"
    if resume.source == "uploaded":
        return file_name, get_file(resume).read_bytes()
    content = ResumeContent.model_validate(resume.content)
    contact = "  |  ".join(part for part in (content.email, content.phone) if part)
    sections = [(key.capitalize(), getattr(content, key)) for key in SECTIONS]
    return file_name, make_resume_pdf(
        content.name, contact, [(title, text) for title, text in sections if text]
    )


def get_file(resume: Resume) -> Path:
    path = get_upload_path(resume.file_url)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The file of this resume is missing.")
    return path


# --- Job score ---


def start_score(db: Session, user: User, resume_id: int) -> Job:
    resume = get_resume(db, user, resume_id)
    if resume.scores and resume.scores[0].created_at >= resume.updated_at:
        # Nothing changed since the last score, so the AI would only say the same again
        return finished_job(user.id, "resume_score", resume.id)
    check_daily_limit(count_scores_today(db, user), settings.ai_daily_limit)

    resume_text = get_resume_text(user, resume)
    if len("".join(resume_text.split())) < MIN_LETTERS:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Write more in your resume first, then ask for a score."
        )
    goal = get_student_profile(db, user).career_goal
    text = f"Career goal: {goal or 'not given'}\n\nThe resume:\n{resume_text}"
    language = get_language_rule(db, user, resume_text)
    user_id = user.id
    # A change while the AI is reading must count as newer than this score
    read_at = db.scalar(select(func.clock_timestamp()))
    check_student_text(db, text)

    def work(db: Session) -> int:
        answer = get_answer(
            ResumeScoreAnswer,
            model=settings.resume_score_model,
            instructions=f"{score_prompt.INSTRUCTIONS}- {language}",
            text=remove_contacts(text),
            safety_id=get_safety_id(user_id),
        )
        return save_score(db, resume_id, answer, read_at)

    return start_job(user_id, "resume_score", work)


def get_resume_text(user: User, resume: Resume) -> str:
    """The resume without the name, email and phone of the student."""
    if resume.source == "built":
        content = resume.content
        return "\n\n".join(
            f"{key.capitalize()}:\n{content[key]}" for key in SECTIONS if content.get(key)
        )
    try:
        text = read_pdf(get_file(resume))[:MAX_SCORED_LETTERS]
    except PdfError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    return re.sub(re.escape(user.full_name), "[name]", text, flags=re.IGNORECASE)


def save_score(db: Session, resume_id: int, answer: ResumeScoreAnswer, read_at: datetime) -> int:
    score = (
        answer.skills_score
        + answer.experience_score
        + answer.structure_score
        + answer.writing_score
    )
    db.add(
        ResumeScore(
            resume_id=resume_id, score=score, feedback=write_feedback(answer), created_at=read_at
        )
    )
    db.commit()
    return resume_id


def write_feedback(answer: ResumeScoreAnswer) -> str:
    parts = (
        f"Skills: {answer.skills_score}/30\n"
        f"Projects and experience: {answer.experience_score}/30\n"
        f"Structure: {answer.structure_score}/20\n"
        f"Writing: {answer.writing_score}/20"
    )
    strengths = "\n".join(f"- {text}" for text in answer.strengths)
    improvements = "\n".join(f"- {text}" for text in answer.improvements)
    return f"{parts}\n\nWhat is good:\n{strengths}\n\nWhat to improve:\n{improvements}"


def count_scores_today(db: Session, user: User) -> int:
    return db.scalar(
        select(func.count())
        .select_from(ResumeScore)
        .join(Resume)
        .where(Resume.user_id == user.id, ResumeScore.created_at >= start_of_today())
    )
