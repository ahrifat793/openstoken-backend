from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core import security
from app.models import Resume, User
from app.schemas.common import Page
from app.schemas.users import NewUser, Role, UserChanges, UserOut, UserStatus
from app.services.profile import check_department, update_profile
from app.utils.email import send_email
from app.utils.file_upload import delete_upload

WELCOME_EMAIL = (
    "Your OPEN STOKEN AI account",
    "An account was made for you on OPEN STOKEN AI. To choose your password, open the sign-in "
    'page, select "Forgot password?" and enter this email address.',
)


def list_users(
    db: Session,
    *,
    search: str,
    role: Role | None,
    user_status: UserStatus | None,
    page: int,
    size: int,
) -> Page[UserOut]:
    query = select(User)
    if search := search.strip():
        query = query.where(
            or_(
                User.full_name.icontains(search, autoescape=True),
                User.email.icontains(search, autoescape=True),
            )
        )
    if role:
        query = query.where(User.role == role)
    if user_status:
        query = query.where(User.status == user_status)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    users = db.scalars(
        query.options(joinedload(User.department))
        .order_by(User.created_at.desc(), User.id.desc())
        .limit(size)
        .offset((page - 1) * size)
    )
    items = [UserOut.model_validate(user) for user in users]
    return Page(items=items, total=total, page=page, size=size)


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This user does not exist.")
    return user


def create_user(db: Session, tasks: BackgroundTasks, data: NewUser) -> User:
    """The admin never knows the password: the user sets it with a code sent to their email."""
    check_department(db, data.department_id)
    user = User(**data.model_dump(), password_hash=security.UNUSABLE_HASH)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "An account with this email already exists."
        ) from None
    tasks.add_task(send_email, user.email, *WELCOME_EMAIL)
    return user


def update_user(db: Session, admin: User, user_id: int, changes: UserChanges) -> User:
    user = get_user(db, user_id)
    if changes.status == "inactive" and user.id == admin.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "You can't make your own account inactive.")
    if changes.status == "inactive" or changes.role == "student":
        check_another_admin(db, user)
    update_profile(db, user, changes)
    return user


def delete_user(db: Session, admin: User, user_id: int) -> None:
    user = get_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "You can't delete your own account.")
    check_another_admin(db, user)
    resumes = select(Resume.file_url).where(Resume.user_id == user.id, Resume.file_url.is_not(None))
    files = list(db.scalars(resumes))
    if user.photo_url:
        files.append(user.photo_url)
    db.delete(user)
    db.commit()
    for url in files:
        delete_upload(url)


def check_another_admin(db: Session, user: User) -> None:
    """Raise 409 if nobody else could manage the system without this user."""
    if user.role != "admin":
        return
    # The lock makes two admins who remove each other at the same time wait for one another
    admins = db.scalars(
        select(User.id)
        .where(User.role == "admin", User.status == "active", User.is_email_verified)
        .order_by(User.id)
        .with_for_update()
    ).all()
    if not any(admin_id != user.id for admin_id in admins):
        raise HTTPException(status.HTTP_409_CONFLICT, "There must be at least one other admin.")
