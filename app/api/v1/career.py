from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentStudent, SessionDep, get_student, needs_menu
from app.schemas.ai_jobs import AiJobOut
from app.schemas.career import CareerAnalysisOut, CareerSummary, NewCareerAnalysis
from app.schemas.common import RowId
from app.services import career as career_service

router = APIRouter(
    prefix="/ai/career-analyses",
    tags=["Career confusion"],
    dependencies=[Depends(get_student), needs_menu("career")],
)


@router.post("", response_model=AiJobOut, status_code=status.HTTP_202_ACCEPTED)
def start_analysis(body: NewCareerAnalysis, db: SessionDep, user: CurrentStudent):
    """Runs in the background. Follow it with `GET /ai/jobs/{job_id}`."""
    return career_service.start_analysis(db, user, body)


@router.get("")
def list_analyses(db: SessionDep, user: CurrentStudent) -> list[CareerSummary]:
    """The newest first."""
    return career_service.list_analyses(db, user)


@router.get("/{analysis_id}", response_model=CareerAnalysisOut)
def get_analysis(analysis_id: RowId, db: SessionDep, user: CurrentStudent):
    return career_service.get_analysis(db, user, analysis_id)
