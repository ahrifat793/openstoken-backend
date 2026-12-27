from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status

from app.api.deps import CurrentAdmin, SessionDep, get_admin, needs_menu
from app.schemas.common import Message, Page, RowId
from app.schemas.users import NewUser, Role, UserChanges, UserOut, UserStatus
from app.services import users as users_service

router = APIRouter(prefix="/users", tags=["Users"], dependencies=[Depends(get_admin)])
users_menu = needs_menu("users")
# The menu permission page also has to find a user
users_or_menus = needs_menu("users", "menus")


@router.get("", dependencies=[users_or_menus])
def list_users(
    db: SessionDep,
    search: Annotated[str, Query(max_length=100)] = "",
    role: Role | None = None,
    status: UserStatus | None = None,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[UserOut]:
    """Newest first. `search` looks in the name and the email."""
    return users_service.list_users(
        db, search=search, role=role, user_status=status, page=page, size=size
    )


@router.post(
    "", status_code=status.HTTP_201_CREATED, response_model=UserOut, dependencies=[users_menu]
)
def create_user(body: NewUser, db: SessionDep, tasks: BackgroundTasks):
    """The new user gets an email that explains how to set a password."""
    return users_service.create_user(db, tasks, body)


@router.get("/{user_id}", response_model=UserOut, dependencies=[users_or_menus])
def get_user(user_id: RowId, db: SessionDep):
    return users_service.get_user(db, user_id)


@router.patch("/{user_id}", response_model=UserOut, dependencies=[users_menu])
def update_user(user_id: RowId, body: UserChanges, db: SessionDep, admin: CurrentAdmin):
    return users_service.update_user(db, admin, user_id, body)


@router.delete("/{user_id}", dependencies=[users_menu])
def delete_user(user_id: RowId, db: SessionDep, admin: CurrentAdmin) -> Message:
    users_service.delete_user(db, admin, user_id)
    return Message(message="User deleted.")
