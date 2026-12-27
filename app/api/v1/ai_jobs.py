from fastapi import APIRouter, Depends

from app.api.deps import CurrentStudent, get_student, needs_menu
from app.schemas.ai_jobs import AiJobOut
from app.services import ai_jobs as ai_jobs_service

router = APIRouter(
    tags=["AI jobs"],
    dependencies=[Depends(get_student), needs_menu("mentor", "academic", "career", "jobs")],
)


@router.get("/ai/jobs/{job_id}", response_model=AiJobOut)
def get_job(job_id: str, user: CurrentStudent):
    """Ask again every few seconds until the status is `completed` or `failed`."""
    return ai_jobs_service.get_job(user, job_id)
