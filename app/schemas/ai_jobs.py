from typing import Literal

from app.schemas.common import FromModel


class AiJobOut(FromModel):
    id: str
    service: str
    status: Literal["running", "completed", "failed"]
    # The id of the saved plan, score or analysis, when it is completed
    result_id: int | None
    error: str | None
