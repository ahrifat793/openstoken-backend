from typing import BinaryIO

from fastapi import HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import (
    Department,
    RatingPoint,
    Skill,
    StudentCourse,
    StudentProfile,
    StudentSemester,
    StudentSkill,
    User,
    UserSettings,
)
from app.schemas.profile import (
    ProfileCourse,
    ProfileChanges,
    ProfileOut,
    SettingsChanges,
    StudentProfileIn,
    StudentProfileOut,
    StudentSkillItem,
)
from app.utils.file_upload import delete_upload, save_image

# --- Profile ---


def get_profile(db: Session, user: User) -> ProfileOut:
    profile = ProfileOut.model_validate(user)
    if user.role == "student":
        profile.rating_points = get_rating_points(db, user.id)
        profile.courses = list_courses(db, user.id)
    return profile


def get_rating_points(db: Session, user_id: int) -> int:
    total = select(func.coalesce(func.sum(RatingPoint.points), 0))
    return db.scalar(total.where(RatingPoint.user_id == user_id))


def list_courses(db: Session, user_id: int) -> list[ProfileCourse]:
    """All courses of the student, the newest semester first."""
    rows = db.execute(
        select(
            StudentCourse.course_code,
            StudentCourse.course_name,
            StudentSemester.semester_no,
            StudentCourse.is_completed,
        )
        .join(StudentCourse.semester)
        .where(StudentSemester.user_id == user_id)
        .order_by(StudentSemester.semester_no.desc(), StudentCourse.id)
    )
    return [ProfileCourse.model_validate(row) for row in rows]


def update_profile(db: Session, user: User, changes: ProfileChanges) -> None:
    check_department(db, changes.department_id)
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    db.commit()


def check_department(db: Session, department_id: int | None) -> None:
    if department_id is not None and db.get(Department, department_id) is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "This department does not exist."
        )


def change_photo(db: Session, user: User, file: BinaryIO) -> None:
    new_photo = save_image(file, "photos")
    try:
        # Two uploads at once wait for each other, so no old photo is left behind
        db.refresh(user, with_for_update=True)
        old_photo = user.photo_url
        user.photo_url = new_photo
        db.commit()
    except Exception:
        delete_upload(new_photo)
        raise
    if old_photo:
        delete_upload(old_photo)


# --- Settings ---


def get_settings(db: Session, user: User) -> UserSettings:
    """The first call creates the settings with the database defaults."""
    query = select(UserSettings).where(UserSettings.user_id == user.id)
    user_settings = db.scalar(query)
    if user_settings is None:
        db.execute(
            insert(UserSettings)
            .values(user_id=user.id)
            .on_conflict_do_nothing(index_elements=["user_id"])
        )
        db.commit()
        user_settings = db.scalar(query)
    return user_settings


def update_settings(db: Session, user: User, changes: SettingsChanges) -> UserSettings:
    user_settings = get_settings(db, user)
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(user_settings, field, value)
    db.commit()
    return user_settings


# --- Student profile and skills ---


def get_student_profile(db: Session, user: User) -> StudentProfileOut:
    profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
    if profile is None:
        return StudentProfileOut(is_filled=False)
    skills = db.execute(
        select(Skill.name, StudentSkill.level)
        .join(StudentSkill, StudentSkill.skill_id == Skill.id)
        .where(StudentSkill.user_id == user.id)
        .order_by(StudentSkill.id)
    )
    return StudentProfileOut(
        is_filled=True,
        current_year=profile.current_year,
        current_semester=profile.current_semester,
        skills=[StudentSkillItem.model_validate(skill) for skill in skills],
        interests=profile.interests,
        career_goal=profile.career_goal,
    )


def save_student_profile(db: Session, user: User, data: StudentProfileIn) -> StudentProfileOut:
    """Create or replace the whole profile, including the list of skills."""
    # Saving twice at once would otherwise create two profiles
    db.refresh(user, with_for_update=True)
    if user.student_profile is None:
        user.student_profile = StudentProfile()
    user.student_profile.current_year = data.current_year
    user.student_profile.current_semester = data.current_semester
    user.student_profile.interests = data.interests
    user.student_profile.career_goal = data.career_goal

    skills = get_or_create_skills(db, [item.name for item in data.skills])
    levels = {skills[item.name.lower()].id: item.level for item in data.skills}
    for saved in list(user.student_skills):
        if saved.skill_id in levels:
            saved.level = levels.pop(saved.skill_id)
        else:
            user.student_skills.remove(saved)
    for skill_id, level in levels.items():
        user.student_skills.append(StudentSkill(skill_id=skill_id, level=level))
    db.commit()
    return get_student_profile(db, user)


def get_or_create_skills(db: Session, names: list[str]) -> dict[str, Skill]:
    """Return the skills by lower-case name. "python" finds the saved "Python"."""
    wanted: dict[str, str] = {}
    for name in names:
        wanted.setdefault(name.lower(), name)

    def find() -> dict[str, Skill]:
        found = db.scalars(select(Skill).where(func.lower(Skill.name).in_(wanted)))
        return {skill.name.lower(): skill for skill in found}

    skills = find()
    if len(skills) < len(wanted):
        # One request at a time adds skills, or "Rust" and "rust" could both be added
        db.execute(text("LOCK TABLE skills IN SHARE ROW EXCLUSIVE MODE"))
        skills = find()
        new_skills = {key: Skill(name=name) for key, name in wanted.items() if key not in skills}
        db.add_all(new_skills.values())
        db.flush()
        skills |= new_skills
    return skills


def list_departments(db: Session) -> list[Department]:
    return list(db.scalars(select(Department).order_by(Department.name)))


def list_skills(db: Session) -> list[Skill]:
    return list(db.scalars(select(Skill).order_by(func.lower(Skill.name))))
