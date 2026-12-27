from fastapi import APIRouter, Depends

from app.api.deps import CurrentUser, SessionDep, get_admin, needs_menu
from app.schemas.common import RowId
from app.schemas.menus import (
    MenuChanges,
    MenuIds,
    MenuOut,
    SidebarMenu,
    UserMenuOut,
    UserMenusIn,
)
from app.schemas.users import Role
from app.services import menus as menus_service
from app.services import users as users_service

router = APIRouter(tags=["Menus"])
admin_router = APIRouter(dependencies=[Depends(get_admin), needs_menu("menus")])


@router.get("/me/menus", response_model=list[SidebarMenu])
def get_sidebar(db: SessionDep, user: CurrentUser):
    return menus_service.get_sidebar(db, user)


@admin_router.get("/menus", response_model=list[MenuOut])
def list_menus(db: SessionDep):
    return menus_service.list_menus(db)


@admin_router.put("/menus/order", response_model=list[MenuOut])
def set_order(body: MenuIds, db: SessionDep):
    """Send every menu id in the new order."""
    return menus_service.set_order(db, body.menu_ids)


@admin_router.patch("/menus/{menu_id}", response_model=MenuOut)
def update_menu(menu_id: RowId, body: MenuChanges, db: SessionDep):
    return menus_service.update_menu(db, menu_id, body)


@admin_router.get("/role-menus/{role}", response_model=list[MenuOut])
def list_role_menus(role: Role, db: SessionDep):
    return menus_service.list_role_menus(db, role)


@admin_router.put("/role-menus/{role}", response_model=list[MenuOut])
def set_role_menus(role: Role, body: MenuIds, db: SessionDep):
    return menus_service.set_role_menus(db, role, body.menu_ids)


@admin_router.get("/users/{user_id}/menus")
def get_user_menus(user_id: RowId, db: SessionDep) -> list[UserMenuOut]:
    return menus_service.get_user_menus(db, users_service.get_user(db, user_id))


@admin_router.put("/users/{user_id}/menus")
def set_user_menus(user_id: RowId, body: UserMenusIn, db: SessionDep) -> list[UserMenuOut]:
    """Send only the menus that differ from the role. An empty list goes back to the default."""
    return menus_service.set_user_menus(db, users_service.get_user(db, user_id), body.menus)


router.include_router(admin_router)
