"""Study plans and improvement plans. Only the information for the AI is different."""

from datetime import timedelta
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.ai.client import get_answer
from app.ai.jobs import Job
from app.ai.prompts import improvement_plan, study_plan
from app.ai.safety import get_safety_id, remove_contacts
from app.ai.schemas import PlanAnswer
from app.core.config import settings
from app.models import StudentCourse, StudyPlan, Task, User
from app.schemas.plans import NewStudyPlan
from app.services.academic import get_course, get_risk_reasons
from app.services.ai_jobs import (
    check_daily_limit,
    check_student_text,
    describe_student,
    get_language_rule,
    start_job,
)
from app.services.profile import list_courses
from app.services.tasks import add_activity
from app.utils.helpers import start_of_today, today

PlanType = Literal["study", "improvement"]
IMPROVEMENT_DAYS = 14


def list_plans(db: Session, user: User, plan_type: PlanType) -> list[StudyPlan]:
    query = select(StudyPlan).where(StudyPlan.user_id == user.id, StudyPlan.type == plan_type)
    query = query.options(selectinload(StudyPlan.tasks), joinedload(StudyPlan.course))
    return list(db.scalars(query.order_by(StudyPlan.created_at.desc(), StudyPlan.id.desc())))


def start_study_plan(db: Session, user: User, data: NewStudyPlan) -> Job:
    courses = [course for course in list_courses(db, user.id) if not course.is_completed]
    names = ", ".join(course.course_name for course in courses)
    text = f"{describe_student(db, user)}\n- Current courses: {names or 'not given'}\n"
    return start_plan(
        db,
        user,
        "study",
        model=settings.study_plan_model,
        instructions=f"{study_plan.INSTRUCTIONS}- {get_language_rule(db, user, data.goal)}",
        text=f"{text}\nGoal of the plan: {data.goal}",
        student_text=data.goal,
        days=data.days,
    )


def start_improvement_plan(db: Session, user: User, course_id: int) -> Job:
    course = get_course(db, user, course_id)
    reasons = get_risk_reasons(course)
    if not reasons:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This course is not at risk, so it does not need a plan."
        )
    # The reasons already have the low numbers in them, the AI also needs the good ones
    marks = "not given" if course.marks is None else f"{float(course.marks):g}%"
    attendance = "not given" if course.attendance is None else f"{float(course.attendance):g}%"
    return start_plan(
        db,
        user,
        "improvement",
        model=settings.improvement_plan_model,
        instructions=f"{improvement_plan.INSTRUCTIONS}- {get_language_rule(db, user)}",
        text=(
            f"Course: {course.course_name}\nMarks: {marks}\nAttendance: {attendance}\n"
            f"Reasons of the risk: {', '.join(reasons)}"
        ),
        student_text=course.course_name,
        days=IMPROVEMENT_DAYS,
        course_id=course.id,
    )


def start_plan(
    db: Session,
    user: User,
    plan_type: PlanType,
    *,
    model: str,
    instructions: str,
    text: str,
    student_text: str,
    days: int,
    course_id: int | None = None,
) -> Job:
    check_daily_limit(count_plans_today(db, user, plan_type), settings.ai_daily_limit)
    user_id = user.id
    check_student_text(db, student_text)

    def work(db: Session) -> int:
        answer = get_answer(
            PlanAnswer,
            model=model,
            instructions=instructions,
            text=remove_contacts(f"{text}\nNumber of days: {days}"),
            safety_id=get_safety_id(user_id),
        )
        return save_plan(db, user_id, plan_type, course_id, answer, days)

    return start_job(user_id, f"{plan_type}_plan", work)


def save_plan(
    db: Session,
    user_id: int,
    plan_type: PlanType,
    course_id: int | None,
    answer: PlanAnswer,
    days: int,
) -> int:
    """The plan, its tasks and the activity are saved together, or none of them."""
    start = today()
    if course_id and db.get(StudentCourse, course_id) is None:
        course_id = None  # Deleted while the AI was writing
    plan = StudyPlan(
        user_id=user_id,
        type=plan_type,
        course_id=course_id,
        title=answer.title,
        content=answer.content,
        tasks=[
            Task(
                user_id=user_id,
                title=task.title,
                description=task.description,
                category="study",
                # The AI sometimes goes past the last day
                due_date=start + timedelta(days=min(task.day, days)),
            )
            for task in answer.tasks
        ],
    )
    db.add(plan)
    db.flush()
    add_activity(
        db,
        user_id,
        activity_type=f"{plan_type}_plan",
        title=f"New plan: {plan.title}",
        reference_id=plan.id,
    )
    db.commit()
    return plan.id


def count_plans_today(db: Session, user: User, plan_type: PlanType) -> int:
    return db.scalar(
        select(func.count())
        .select_from(StudyPlan)
        .where(
            StudyPlan.user_id == user.id,
            StudyPlan.type == plan_type,
            StudyPlan.created_at >= start_of_today(),
        )
    )
