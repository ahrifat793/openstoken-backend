from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import CurrentAdmin, CurrentUser, SessionDep, get_admin, needs_menu
from app.schemas.common import Message, RowId
from app.schemas.jobs import JobChanges, JobOut, JobType, NewJob
from app.services import jobs as jobs_service

router = APIRouter(tags=["Jobs"])
can_manage = [Depends(get_admin), needs_menu("manage-jobs")]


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
