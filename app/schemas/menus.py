from pydantic import BaseModel

from app.schemas.common import Changes, FromModel, RowId, ShortText


class SidebarMenu(FromModel):
    id: int
    name: str
    slug: str
    path: str
    icon: str | None


class MenuOut(SidebarMenu):
    is_active: bool


class UserMenuOut(MenuOut):
    # The user has a different setting than their role when these two are not the same
    is_default: bool
    is_allowed: bool


class MenuChanges(Changes):
    # The None defaults only mean "not sent"
    name: ShortText = None
    is_active: bool = None


class MenuIds(BaseModel):
    menu_ids: list[RowId]


class UserMenuItem(BaseModel):
    menu_id: RowId
    is_allowed: bool


class UserMenusIn(BaseModel):
    # An empty list gives the user the menus of their role again
    menus: list[UserMenuItem]
