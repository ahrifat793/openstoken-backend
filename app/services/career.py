from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.ai.client import get_answer
from app.ai.jobs import Job
from app.ai.prompts import career as prompt
from app.ai.safety import get_safety_id, remove_contacts
from app.ai.schemas import CareerAnswer
from app.core.config import settings
from app.models import CareerAnalysis, CareerRecommendation, User
from app.schemas.career import CareerSummary, NewCareerAnalysis
from app.services.ai_jobs import (
    check_daily_limit,
    check_student_text,
    get_language_rule,
    start_job,
)
from app.utils.helpers import start_of_today


def list_analyses(db: Session, user: User) -> list[CareerSummary]:
    """The newest first."""
    query = select(CareerAnalysis).where(CareerAnalysis.user_id == user.id)
    query = query.options(selectinload(CareerAnalysis.recommendations))
    analyses = db.scalars(query.order_by(CareerAnalysis.created_at.desc(), CareerAnalysis.id.desc()))
    return [
        CareerSummary(
            id=analysis.id,
            top_career=analysis.recommendations[0].career_name,
            total_score=analysis.total_score,
            created_at=analysis.created_at,
        )
        for analysis in analyses
    ]


def get_analysis(db: Session, user: User, analysis_id: int) -> CareerAnalysis:
    analysis = db.get(CareerAnalysis, analysis_id)
    if analysis is None or analysis.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This analysis does not exist.")
    return analysis


def start_analysis(db: Session, user: User, data: NewCareerAnalysis) -> Job:
    check_daily_limit(count_analyses_today(db, user), settings.ai_daily_limit)
    text = "\n".join(
        [
            f"Academic level: {data.academic_level}",
            f"Interests: {', '.join(data.interests)}",
            f"Favourite subjects: {', '.join(data.favorite_subjects)}",
            f"Current skills: {', '.join(data.skills)}",
            f"Career goal: {data.career_goal or 'not sure yet'}",
        ]
    )
    instructions = f"{prompt.INSTRUCTIONS}- {get_language_rule(db, user, text)}"
    user_id = user.id
    check_student_text(db, text)

    def work(db: Session) -> int:
        answer = get_answer(
            CareerAnswer,
            model=settings.career_model,
            instructions=instructions,
            text=remove_contacts(text),
            safety_id=get_safety_id(user_id),
        )
        return save_analysis(db, user_id, data, answer)

    return start_job(user_id, "career", work)


def save_analysis(db: Session, user_id: int, data: NewCareerAnalysis, answer: CareerAnswer) -> int:
    analysis = CareerAnalysis(
        user_id=user_id,
        **data.model_dump(),
        total_score=(
            answer.interests_score
            + answer.subjects_score
            + answer.skills_score
            + answer.goal_score
        ),
        analysis=write_analysis(answer),
        recommendations=[
            CareerRecommendation(career_name=career.name, rank=rank)
            for rank, career in enumerate(answer.careers, start=1)
        ],
    )
    db.add(analysis)
    db.commit()
    return analysis.id


def write_analysis(answer: CareerAnswer) -> str:
    """One text, because the table of the careers only keeps their names."""
    careers = [
        f"{rank}. {career.name}\n{career.reason}\n"
        f"Skills to learn: {', '.join(career.skills_to_learn)}"
        for rank, career in enumerate(answer.careers, start=1)
    ]
    return "\n\n".join([answer.summary, *careers])


def count_analyses_today(db: Session, user: User) -> int:
    return db.scalar(
        select(func.count())
        .select_from(CareerAnalysis)
        .where(
            CareerAnalysis.user_id == user.id, CareerAnalysis.created_at >= start_of_today()
        )
    )
