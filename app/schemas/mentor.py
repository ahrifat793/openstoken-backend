from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, StringConstraints

from app.schemas.common import FromModel


class PopularQuestionOut(FromModel):
    id: int
    question: str


class ChatOut(FromModel):
    id: int
    # The first question. Empty until it is asked.
    title: str | None
    created_at: datetime
    updated_at: datetime


class ChatMessageOut(FromModel):
    id: int
    sender: Literal["user", "ai"]
    content: str
    created_at: datetime


class NewChatMessage(BaseModel):
    content: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        # Runs first. The database can't save this character.
        BeforeValidator(lambda text: text.replace("\0", "") if isinstance(text, str) else text),
    ]
