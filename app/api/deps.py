from asyncio import Semaphore
from collections.abc import AsyncIterator, Iterator
from typing import Annotated, Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import Token
from app.models import User
from app.services import auth as auth_service
from app.services import menus as menus_service


# How many requests may work at the same time. It must stay below THREADS in main.py: a request
# that waits for a database connection keeps a thread, and if all threads wait nobody can finish.
turns = Semaphore(150)


async def wait_for_turn() -> AsyncIterator[None]:
    async with turns:
        yield


def get_db(turn: Annotated[None, Depends(wait_for_turn)]) -> Iterator[Session]:
    """Give each request its own session and close it afterwards."""
    with SessionLocal() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]

bearer = HTTPBearer(auto_error=False)


def get_signed_in(
    db: SessionDep, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> tuple[User, Token]:
    return auth_service.authenticate(db, credentials.credentials if credentials else "", "access")


def get_current_user(signed_in: Annotated[tuple[User, Token], Depends(get_signed_in)]) -> User:
    return signed_in[0]


def get_current_token(signed_in: Annotated[tuple[User, Token], Depends(get_signed_in)]) -> Token:
    return signed_in[1]


CurrentUser = Annotated[User, Depends(get_current_user)]
CurrentToken = Annotated[Token, Depends(get_current_token)]


def get_student(user: CurrentUser) -> User:
    if user.role != "student":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only students can use this.")
    return user


def get_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admins can use this.")
    return user


CurrentStudent = Annotated[User, Depends(get_student)]
CurrentAdmin = Annotated[User, Depends(get_admin)]


def needs_menu(*slugs: str) -> Any:
    """Refuse users who can't open any of these menus, so hiding a menu also closes its APIs."""

    def check(db: SessionDep, user: CurrentUser) -> None:
        if not menus_service.has_menu(db, user, slugs):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You don't have access to this page.")

    return Depends(check)
