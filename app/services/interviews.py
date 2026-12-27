"""Mock interviews. The AI asks and reviews, the backend counts and saves."""

from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.ai.client import get_answer
from app.ai.jobs import Job
from app.ai.prompts import interview as prompt
from app.ai.safety import get_safety_id, remove_contacts
from app.ai.schemas import FirstQuestion, LastReview, NextQuestion
from app.core.config import settings
from app.models import InterviewAnswer, InterviewSession, User
from app.schemas.interviews import (
    InterviewOut,
    InterviewQuestionOut,
    InterviewSummary,
    NewAnswer,
)
from app.services.ai_jobs import (
    check_daily_limit,
    check_student_text,
    describe_student,
    get_language_rule,
    start_job,
)
from app.services.tasks import finish_interview
from app.utils.helpers import start_of_today

TOTAL_QUESTIONS = 5


def list_interviews(db: Session, user: User) -> list[InterviewSummary]:
    query = select(InterviewSession).where(InterviewSession.user_id == user.id)
    query = query.options(selectinload(InterviewSession.answers))
    interviews = db.scalars(
        query.order_by(InterviewSession.started_at.desc(), InterviewSession.id.desc())
    )
    return [InterviewSummary(**summary(interview)) for interview in interviews]


def summary(interview: InterviewSession) -> dict:
    return {
        "id": interview.id,
        "target_role": interview.target_role,
        "answered": sum(row.answer is not None for row in interview.answers),
        "total_questions": TOTAL_QUESTIONS,
        "total_score": interview.total_score,
        "started_at": interview.started_at,
        "completed_at": interview.completed_at,
    }


def get_interview_output(db: Session, user: User, interview_id: int) -> InterviewOut:
    interview = get_interview(db, user, interview_id)
    return InterviewOut(
        **summary(interview),
        feedback=interview.feedback,
        questions=[InterviewQuestionOut.model_validate(row) for row in interview.answers],
    )


def get_interview(db: Session, user: User, interview_id: int) -> InterviewSession:
    interview = db.get(InterviewSession, interview_id)
    if interview is None or interview.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This interview does not exist.")
    return interview


def start_interview(db: Session, user: User, target_role: str) -> Job:
    check_daily_limit(count_interviews_today(db, user), settings.ai_daily_limit)
    text = f"Role: {target_role}\n\n{describe_student(db, user)}"
    language = get_language_rule(db, user, target_role)
    user_id = user.id
    check_student_text(db, target_role)

    def work(db: Session) -> int:
        first = get_answer(
            FirstQuestion,
            model=settings.interview_model,
            instructions=f"{prompt.FIRST_QUESTION}{language}",
            text=remove_contacts(text),
            safety_id=get_safety_id(user_id),
        )
        interview = InterviewSession(
            user_id=user_id,
            target_role=target_role,
            answers=[InterviewAnswer(question_no=1, question=first.question)],
        )
        db.add(interview)
        db.commit()
        return interview.id

    return start_job(user_id, "interview", work)


def send_answer(db: Session, user: User, interview_id: int, data: NewAnswer) -> Job:
    interview = get_interview(db, user, interview_id)
    check_open_question(interview, data.question_no)
    is_last = data.question_no == TOTAL_QUESTIONS
    text = describe_interview(db, user, interview, data.answer)
    language = get_language_rule(db, user, data.answer)
    user_id = user.id
    check_student_text(db, data.answer)

    def work(db: Session) -> int:
        review = get_answer(
            LastReview if is_last else NextQuestion,
            model=settings.interview_model,
            instructions=f"{prompt.LAST_REVIEW if is_last else prompt.NEXT_QUESTION}{language}",
            text=remove_contacts(text),
            safety_id=get_safety_id(user_id),
        )
        return save_review(db, interview_id, data, review)

    return start_job(user_id, "interview", work)


def check_open_question(interview: InterviewSession, question_no: int) -> InterviewAnswer:
    if interview.completed_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This interview is finished.")
    question = interview.answers[-1]  # Only the newest question has no answer
    if question.question_no != question_no:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Question {question.question_no} is the next one. Please open the interview again.",
        )
    return question


def describe_interview(db: Session, user: User, interview: InterviewSession, answer: str) -> str:
    parts = [f"Role: {interview.target_role}", describe_student(db, user)]
    for row in interview.answers:
        is_open = row.answer is None
        parts.append(
            f"Question {row.question_no} of {TOTAL_QUESTIONS}: {row.question}\n"
            f"Answer: {answer if is_open else row.answer}"
            + ("" if is_open else f"\nScore: {float(row.score):g}")
        )
    return "\n\n".join(parts)


def save_review(
    db: Session, interview_id: int, data: NewAnswer, review: NextQuestion | LastReview
) -> int:
    """The answer, its score and what comes next are saved together, or none of them."""
    interview = db.scalar(
        select(InterviewSession).where(InterviewSession.id == interview_id).with_for_update()
    )
    question = check_open_question(interview, data.question_no)
    question.answer = data.answer
    question.score = review.score
    question.feedback = review.feedback
    if isinstance(review, NextQuestion):
        interview.answers.append(
            InterviewAnswer(question_no=data.question_no + 1, question=review.next_question)
        )
    else:
        scores = [Decimal(row.score) for row in interview.answers]
        interview.total_score = round(sum(scores) / len(scores), 2)
        interview.feedback = review.overall_feedback
        interview.completed_at = datetime.now(UTC)
        finish_interview(db, interview.user_id, interview.id, interview.target_role)
    db.commit()
    return interview.id


def count_interviews_today(db: Session, user: User) -> int:
    return db.scalar(
        select(func.count())
        .select_from(InterviewSession)
        .where(
            InterviewSession.user_id == user.id, InterviewSession.started_at >= start_of_today()
        )
    )
