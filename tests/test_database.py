from datetime import date

import pytest
from conftest import alembic_config
from sqlalchemy import Engine, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.models import (
    Base,
    CareerAnalysis,
    ChatMessage,
    ChatSession,
    Department,
    Job,
    LearningResource,
    Menu,
    PopularQuestion,
    RatingPoint,
    ResourceCategory,
    RoleMenu,
    Skill,
    SocialLink,
    StudentCourse,
    StudentProfile,
    StudentSemester,
    StudyPlan,
    Task,
    User,
)


def make_user(db: Session, email: str = "student@seu.edu.bd") -> User:
    user = User(full_name="Test Student", email=email, password_hash="x")
    db.add(user)
    db.flush()
    return user


def count(db: Session, model: type[Base]) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_migrations_match_the_models(engine: Engine):
    with engine.connect() as connection:
        command.check(alembic_config(connection))


def test_migrations_can_be_undone_and_run_again(engine: Engine):
    with engine.connect() as connection:
        transaction = connection.begin()
        config = alembic_config(connection)
        command.downgrade(config, "base")
        assert inspect(connection).get_table_names() == ["alembic_version"]
        command.upgrade(config, "head")
        assert len(inspect(connection).get_table_names()) == 31  # 30 tables and alembic_version
        transaction.rollback()


def test_starting_data(db: Session):
    assert count(db, Menu) == 11
    assert count(db, Department) == 6
    assert count(db, Skill) == 8
    assert count(db, ResourceCategory) == 5
    assert count(db, PopularQuestion) == 7
    assert count(db, SocialLink) == 2


def test_default_menus_of_each_role(db: Session):
    def slugs(role: str) -> list[str]:
        query = select(Menu.slug).join(RoleMenu).where(RoleMenu.role == role)
        return list(db.scalars(query.order_by(Menu.sort_order)))

    student = ["dashboard", "career", "academic", "mentor", "jobs", "resources", "settings"]
    assert slugs("student") == student
    assert len(slugs("admin")) == 11


@pytest.mark.parametrize(
    "email",
    [
        "student@gmail.com",
        "student@seu.edu.bd.com",
        "student@cse.seu.edu.bd",
        "Student@seu.edu.bd",
        "a b@seu.edu.bd",
        "@seu.edu.bd",
    ],
)
def test_other_emails_are_rejected(db: Session, email: str):
    with pytest.raises(IntegrityError, match="ck_users_email"):
        make_user(db, email)


def test_same_email_cannot_be_used_twice(db: Session):
    make_user(db)
    with pytest.raises(IntegrityError, match="uq_users_email"):
        make_user(db)


def test_new_user_defaults(db: Session):
    user = make_user(db)
    assert (user.role, user.status, user.is_email_verified) == ("student", "active", False)
    assert user.created_at.tzinfo is not None


def test_deleting_a_user_deletes_their_data_but_keeps_their_jobs(db: Session):
    user = make_user(db)
    user.student_profile = StudentProfile(interests=["Design"])
    db.add_all(
        [
            StudentSemester(
                user_id=user.id,
                semester_no=1,
                name="Spring 2026",
                courses=[StudentCourse(course_code="CSE101", course_name="Programming", credit=3)],
            ),
            ChatSession(user_id=user.id, messages=[ChatMessage(sender="user", content="Hi")]),
            CareerAnalysis(user_id=user.id, academic_level="Semester 1"),
            Task(user_id=user.id, title="Study", category="study"),
        ]
    )
    job = Job(
        title="Developer",
        company="Sample",
        type="job",
        apply_url="https://example.com",
        deadline=date(2030, 1, 1),
        created_by=user.id,
    )
    db.add(job)
    db.flush()

    db.delete(user)
    db.flush()
    db.expire_all()

    children = [StudentProfile, StudentSemester, StudentCourse, ChatSession, ChatMessage]
    for model in [*children, CareerAnalysis, Task]:
        assert count(db, model) == 0
    assert job.created_by is None


def test_tasks_stay_when_their_plan_is_deleted(db: Session):
    user = make_user(db)
    task = Task(user_id=user.id, title="Read chapter 1", category="study")
    plan = StudyPlan(user_id=user.id, type="study", title="Plan", content="...", tasks=[task])
    db.add(plan)
    db.flush()

    db.delete(plan)
    db.flush()
    db.expire_all()

    assert task.study_plan_id is None


def test_category_with_resources_cannot_be_deleted(db: Session):
    category = db.scalars(select(ResourceCategory)).first()
    db.add(LearningResource(category_id=category.id, title="Course", url="https://example.com"))
    db.flush()
    db.delete(category)
    with pytest.raises(IntegrityError, match="fk_learning_resources_category"):
        db.flush()


def test_same_work_cannot_earn_points_twice(db: Session):
    user = make_user(db)
    work = {"user_id": user.id, "source_type": "task", "source_id": 1, "points": 10}
    db.add(RatingPoint(**work))
    db.flush()
    db.add(RatingPoint(**work))
    with pytest.raises(IntegrityError, match="uq_rating_points_user_source"):
        db.flush()


def test_updated_at_changes_on_update(engine: Engine):
    # now() is fixed inside one transaction, so this test needs two real ones.
    with Session(engine) as db:
        menu = db.scalars(select(Menu)).first()
        before = menu.updated_at
        menu.icon = "Changed"
        db.commit()
        assert menu.updated_at > before
