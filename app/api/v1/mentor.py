from collections.abc import Generator

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentStudent, SessionDep, get_student, needs_menu
from app.schemas.common import RowId
from app.schemas.mentor import ChatMessageOut, ChatOut, NewChatMessage, PopularQuestionOut
from app.schemas.ai_jobs import AiJobOut
from app.schemas.plans import NewStudyPlan, PlanOut
from app.services import mentor as mentor_service
from app.services import plans as plans_service

router = APIRouter(tags=["AI mentor"], dependencies=[Depends(get_student), needs_menu("mentor")])


class EventStream(StreamingResponse):
    """Stops the work when the student leaves the page, or they could not ask the next question."""

    media_type = "text/event-stream"

    def __init__(self, events: Generator[str]) -> None:
        # X-Accel-Buffering: nginx must not hold the pieces back
        super().__init__(events, headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
        self.events = events

    async def __call__(self, *args) -> None:
        try:
            await super().__call__(*args)
        finally:
            self.events.close()


@router.get("/popular-questions", response_model=list[PopularQuestionOut])
def list_popular_questions(db: SessionDep):
    return mentor_service.list_popular_questions(db)


@router.get("/ai/chats", response_model=list[ChatOut])
def list_chats(db: SessionDep, user: CurrentStudent):
    """The last used chat first."""
    return mentor_service.list_chats(db, user)


@router.post("/ai/chats", response_model=ChatOut, status_code=status.HTTP_201_CREATED)
def create_chat(db: SessionDep, user: CurrentStudent):
    return mentor_service.create_chat(db, user)


@router.get("/ai/chats/{chat_id}/messages", response_model=list[ChatMessageOut])
def list_messages(chat_id: RowId, db: SessionDep, user: CurrentStudent):
    """The oldest message first."""
    return mentor_service.get_chat(db, user, chat_id).messages


@router.post(
    "/ai/chats/{chat_id}/messages",
    response_class=EventStream,
    status_code=status.HTTP_200_OK,
)
def send_message(
    chat_id: RowId, body: NewChatMessage, db: SessionDep, user: CurrentStudent
) -> EventStream:
    """The answer arrives as server-sent events.

    `question`: the saved question. `delta`: the next piece of text. Then one last event:
    `answer`, the saved answer, or `error`, a message for the student.
    """
    return EventStream(mentor_service.send_message(db, user, chat_id, body.content))


@router.post("/ai/study-plans", response_model=AiJobOut, status_code=status.HTTP_202_ACCEPTED)
def start_study_plan(body: NewStudyPlan, db: SessionDep, user: CurrentStudent):
    """Runs in the background. Follow it with `GET /ai/jobs/{job_id}`."""
    return plans_service.start_study_plan(db, user, body)


@router.get("/ai/study-plans", response_model=list[PlanOut])
def list_study_plans(db: SessionDep, user: CurrentStudent):
    """The newest plan first."""
    return plans_service.list_plans(db, user, "study")
