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
from app.schemas.ai_jobs import AiJobOut
from app.schemas.common import Message, RowId
from app.schemas.interviews import InterviewOut, InterviewSummary, NewAnswer, NewInterview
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
from app.services import interviews as interviews_service
from app.services import jobs as jobs_service
from app.services import resumes as resumes_service

router = APIRouter(tags=["Jobs and resumes"])
can_manage = [Depends(get_admin), needs_menu("manage-jobs")]
can_prepare = [Depends(get_student), needs_menu("jobs")]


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


@router.get("/resumes", dependencies=can_prepare)
def list_resumes(db: SessionDep, user: CurrentStudent) -> list[ResumeSummary]:
    return resumes_service.list_resumes(db, user)


@router.post("/resumes", status_code=status.HTTP_201_CREATED, dependencies=can_prepare)
def create_resume(body: NewResume, db: SessionDep, user: CurrentStudent) -> ResumeOut:
    return resumes_service.create_resume(db, user, body)


@router.post("/resumes/upload", status_code=status.HTTP_201_CREATED, dependencies=can_prepare)
def upload_resume(resume: UploadFile, db: SessionDep, user: CurrentStudent) -> ResumeOut:
    """A PDF with real text, up to 5 MB and 10 pages."""
    return resumes_service.upload_resume(db, user, resume)


@router.get("/resumes/{resume_id}", dependencies=can_prepare)
def get_resume(resume_id: RowId, db: SessionDep, user: CurrentStudent) -> ResumeOut:
    return resumes_service.resume_output(resumes_service.get_resume(db, user, resume_id))


@router.patch("/resumes/{resume_id}", dependencies=can_prepare)
def update_resume(
    resume_id: RowId, body: ResumeChanges, db: SessionDep, user: CurrentStudent
) -> ResumeOut:
    """Only the sections that are sent change."""
    return resumes_service.update_resume(db, user, resume_id, body)


@router.get("/resumes/{resume_id}/download", dependencies=can_prepare)
def download_resume(resume_id: RowId, db: SessionDep, user: CurrentStudent) -> Response:
    file_name, pdf = resumes_service.download_resume(db, user, resume_id)
    disposition = f"attachment; filename*=UTF-8''{quote(file_name, safe='')}"
    return Response(
        pdf, media_type="application/pdf", headers={"Content-Disposition": disposition}
    )


@router.post(
    "/ai/resumes/{resume_id}/score",
    response_model=AiJobOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=can_prepare,
)
def start_resume_score(resume_id: RowId, db: SessionDep, user: CurrentStudent):
    """Follow it with `GET /ai/jobs/{job_id}`, then the score is in `GET /resumes/{resume_id}`.

    A resume that did not change keeps its score, then the job is `completed` right away.
    """
    return resumes_service.start_score(db, user, resume_id)


# --- Mock interviews ---


@router.post(
    "/ai/interviews",
    response_model=AiJobOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=can_prepare,
)
def start_interview(body: NewInterview, db: SessionDep, user: CurrentStudent):
    """When the job is completed, `GET /ai/interviews/{interview_id}` has the first question."""
    return interviews_service.start_interview(db, user, body.target_role)


@router.get("/ai/interviews", dependencies=can_prepare)
def list_interviews(db: SessionDep, user: CurrentStudent) -> list[InterviewSummary]:
    """The newest first. One without `completed_at` can be continued."""
    return interviews_service.list_interviews(db, user)


@router.get("/ai/interviews/{interview_id}", dependencies=can_prepare)
def get_interview(interview_id: RowId, db: SessionDep, user: CurrentStudent) -> InterviewOut:
    """The question without an answer is the next one."""
    return interviews_service.get_interview_output(db, user, interview_id)


@router.post(
    "/ai/interviews/{interview_id}/answers",
    response_model=AiJobOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=can_prepare,
)
def send_answer(interview_id: RowId, body: NewAnswer, db: SessionDep, user: CurrentStudent):
    """When the job is completed, the interview has the score and the next question."""
    return interviews_service.send_answer(db, user, interview_id, body)
