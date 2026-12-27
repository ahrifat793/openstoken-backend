from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response, UploadFile, status

from app.api.deps import (
    CurrentAdmin,
    CurrentStudent,
    CurrentUser,
    SessionDep,
    get_admin,
    get_student,
    needs_menu,
)
from app.schemas.common import Message, RowId
from app.schemas.jobs import (
    JobChanges,
    JobOut,
    JobType,
    NewJob,
    NewResume,
    ResumeChanges,
    ResumeOut,
    ResumeSummary,
)
from app.services import jobs as jobs_service
from app.services import resumes as resumes_service

router = APIRouter(tags=["Jobs and resumes"])
can_manage = [Depends(get_admin), needs_menu("manage-jobs")]
can_use_resumes = [Depends(get_student), needs_menu("jobs")]


@router.get("/jobs", dependencies=[needs_menu("jobs", "manage-jobs")])
def list_jobs(
    db: SessionDep,
    user: CurrentUser,
    type: JobType | None = None,
    is_open: bool | None = None,
    search: Annotated[str, Query(max_length=100)] = "",
) -> list[JobOut]:
    """Students only get open jobs, the best matches first. `search`: title and company."""
    return jobs_service.list_jobs(db, user, job_type=type, is_open=is_open, search=search)


@router.post("/jobs", status_code=status.HTTP_201_CREATED, dependencies=can_manage)
def create_job(body: NewJob, db: SessionDep, admin: CurrentAdmin) -> JobOut:
    return jobs_service.create_job(db, admin, body)


@router.patch("/jobs/{job_id}", dependencies=can_manage)
def update_job(job_id: RowId, body: JobChanges, db: SessionDep) -> JobOut:
    return jobs_service.update_job(db, job_id, body)


@router.delete("/jobs/{job_id}", dependencies=can_manage)
def delete_job(job_id: RowId, db: SessionDep) -> Message:
    jobs_service.delete_job(db, job_id)
    return Message(message="Job deleted.")


# --- Resumes ---


@router.get("/resumes", dependencies=can_use_resumes)
def list_resumes(db: SessionDep, user: CurrentStudent) -> list[ResumeSummary]:
    return resumes_service.list_resumes(db, user)


@router.post("/resumes", status_code=status.HTTP_201_CREATED, dependencies=can_use_resumes)
def create_resume(body: NewResume, db: SessionDep, user: CurrentStudent) -> ResumeOut:
    return resumes_service.create_resume(db, user, body)


@router.post("/resumes/upload", status_code=status.HTTP_201_CREATED, dependencies=can_use_resumes)
def upload_resume(resume: UploadFile, db: SessionDep, user: CurrentStudent) -> ResumeOut:
    """A PDF with real text, up to 5 MB and 10 pages."""
    return resumes_service.upload_resume(db, user, resume)


@router.get("/resumes/{resume_id}", dependencies=can_use_resumes)
def get_resume(resume_id: RowId, db: SessionDep, user: CurrentStudent) -> ResumeOut:
    return resumes_service.resume_output(resumes_service.get_resume(db, user, resume_id))


@router.patch("/resumes/{resume_id}", dependencies=can_use_resumes)
def update_resume(
    resume_id: RowId, body: ResumeChanges, db: SessionDep, user: CurrentStudent
) -> ResumeOut:
    """Only the sections that are sent change."""
    return resumes_service.update_resume(db, user, resume_id, body)


@router.get("/resumes/{resume_id}/download", dependencies=can_use_resumes)
def download_resume(resume_id: RowId, db: SessionDep, user: CurrentStudent) -> Response:
    file_name, pdf = resumes_service.download_resume(db, user, resume_id)
    disposition = f"attachment; filename*=UTF-8''{quote(file_name, safe='')}"
    return Response(
        pdf, media_type="application/pdf", headers={"Content-Disposition": disposition}
    )
