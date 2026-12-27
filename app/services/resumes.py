import re
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Resume, User
from app.schemas.jobs import (
    NewResume,
    ResumeChanges,
    ResumeContent,
    ResumeOut,
    ResumeSummary,
)
from app.services.profile import get_student_profile
from app.services.tasks import finish_resume, get_resume_percent
from app.utils.file_upload import delete_upload, get_upload_path, save_upload
from app.utils.pdf import PdfError, get_pdf_type, make_resume_pdf, read_pdf

MAX_RESUMES = 20
MAX_PDF_MB = 5
# A PDF with less text than this is a scan or a photo
MIN_LETTERS = 50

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
        try:
            return file_name, get_upload_path(resume.file_url).read_bytes()
        except FileNotFoundError:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "The file of this resume is missing."
            ) from None
    content = ResumeContent.model_validate(resume.content)
    contact = "  |  ".join(part for part in (content.email, content.phone) if part)
    sections = [(key.capitalize(), getattr(content, key)) for key in SECTIONS]
    return file_name, make_resume_pdf(
        content.name, contact, [(title, text) for title, text in sections if text]
    )
