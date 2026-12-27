from typing import Literal

from app.schemas.common import FromModel


class AiJobOut(FromModel):
    id: str
    service: str
    status: Literal["running", "completed", "failed"]
    # When it is completed: the id of the plan, analysis or interview, or of the scored resume
    result_id: int | None
    error: str | None
