from fastapi import APIRouter, Depends

from app.api.deps import CurrentStudent, SessionDep, get_student, needs_menu
from app.schemas.common import RowId
from app.schemas.dashboard import Dashboard, FinishTask, JobPreparation, TaskCategory, TaskOut
from app.services import dashboard as dashboard_service
from app.services import tasks as tasks_service

router = APIRouter(tags=["Dashboard and tasks"], dependencies=[Depends(get_student)])
# The task list is on both pages
tasks_menu = needs_menu("dashboard", "jobs")


@router.get("/dashboard", dependencies=[needs_menu("dashboard")])
def get_dashboard(db: SessionDep, user: CurrentStudent) -> Dashboard:
    return dashboard_service.get_dashboard(db, user)


@router.get("/job-preparation", dependencies=[needs_menu("jobs")])
def get_job_preparation(db: SessionDep, user: CurrentStudent) -> JobPreparation:
    return dashboard_service.get_job_preparation(db, user)


@router.get("/tasks", response_model=list[TaskOut], dependencies=[tasks_menu])
def list_tasks(
    db: SessionDep,
    user: CurrentStudent,
    category: TaskCategory | None = None,
    is_completed: bool | None = None,
):
    """Open tasks first, the closest due date on top."""
    return tasks_service.list_tasks(db, user.id, category=category, is_completed=is_completed)


@router.patch("/tasks/{task_id}", response_model=TaskOut, dependencies=[tasks_menu])
def finish_task(task_id: RowId, body: FinishTask, db: SessionDep, user: CurrentStudent):
    """Give the points of the task. The resume and interview tasks finish by themselves."""
    return tasks_service.finish_task(db, user.id, task_id)
