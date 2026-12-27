from fastapi import APIRouter, UploadFile

from app.api.deps import CurrentStudent, CurrentUser, SessionDep
from app.schemas.auth import LoginTokens
from app.schemas.profile import (
    ChangePasswordRequest,
    DepartmentOut,
    ProfileChanges,
    ProfileOut,
    SettingsChanges,
    SettingsOut,
    SkillOut,
    StudentProfileIn,
    StudentProfileOut,
)
from app.services import auth as auth_service
from app.services import profile as profile_service

router = APIRouter(tags=["Profile and settings"])


@router.get("/me")
def get_profile(db: SessionDep, user: CurrentUser) -> ProfileOut:
    return profile_service.get_profile(db, user)


@router.patch("/me")
def update_profile(body: ProfileChanges, db: SessionDep, user: CurrentUser) -> ProfileOut:
    profile_service.update_profile(db, user, body)
    return profile_service.get_profile(db, user)


@router.put("/me/photo")
def change_photo(photo: UploadFile, db: SessionDep, user: CurrentUser) -> ProfileOut:
    profile_service.change_photo(db, user, photo.file)
    return profile_service.get_profile(db, user)


@router.put("/me/password")
def change_password(body: ChangePasswordRequest, db: SessionDep, user: CurrentUser) -> LoginTokens:
    """Signs out every device. The new tokens keep this one signed in."""
    return auth_service.change_password(
        db, user, current_password=body.current_password, new_password=body.new_password
    )


@router.get("/me/settings", response_model=SettingsOut)
def get_settings(db: SessionDep, user: CurrentUser):
    return profile_service.get_settings(db, user)


@router.patch("/me/settings", response_model=SettingsOut)
def update_settings(body: SettingsChanges, db: SessionDep, user: CurrentUser):
    return profile_service.update_settings(db, user, body)


@router.get("/me/student-profile")
def get_student_profile(db: SessionDep, user: CurrentStudent) -> StudentProfileOut:
    return profile_service.get_student_profile(db, user)


@router.put("/me/student-profile")
def save_student_profile(
    body: StudentProfileIn, db: SessionDep, user: CurrentStudent
) -> StudentProfileOut:
    return profile_service.save_student_profile(db, user, body)


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(db: SessionDep, user: CurrentUser):
    return profile_service.list_departments(db)


@router.get("/skills", response_model=list[SkillOut])
def list_skills(db: SessionDep, user: CurrentUser):
    return profile_service.list_skills(db)
