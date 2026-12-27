"""The shape of the answers of the AI. An answer that does not fit is never saved."""

from typing import Annotated, Any, Self

from pydantic import AfterValidator, BaseModel, Field, model_validator


def ai_text(max_length: int) -> Any:
    """The length is checked here, OpenAI itself only gets it as a description."""

    def check(text: str) -> str:
        text = text.replace("\0", "").strip()  # The database can't save \0
        if not 0 < len(text) <= max_length:
            raise ValueError(f"Use 1 to {max_length} characters")
        return text

    return Annotated[str, AfterValidator(check), Field(description=f"Max {max_length} characters")]


class PlanTask(BaseModel):
    title: ai_text(150)
    description: ai_text(1000)
    day: Annotated[int, Field(ge=1, le=90, description="Finish the task by this day of the plan")]


class PlanAnswer(BaseModel):
    title: ai_text(150)
    content: ai_text(6000)
    tasks: Annotated[list[PlanTask], Field(min_length=3, max_length=7)]


PartScore = Annotated[int, Field(ge=0, le=25)]


class CareerMatch(BaseModel):
    name: ai_text(100)
    reason: ai_text(1000)
    skills_to_learn: Annotated[list[ai_text(100)], Field(min_length=1, max_length=6)]


class CareerAnswer(BaseModel):
    summary: ai_text(3000)
    careers: Annotated[
        list[CareerMatch], Field(min_length=3, max_length=5, description="The best match first")
    ]
    # How well the student fits the first career. The backend adds these up.
    interests_score: PartScore
    subjects_score: PartScore
    skills_score: PartScore
    goal_score: PartScore

    @model_validator(mode="after")
    def check_careers_differ(self) -> Self:
        if len({career.name.lower() for career in self.careers}) < len(self.careers):
            raise ValueError("The careers must be different")
        return self
