from fastapi import HTTPException, status
from sqlalchemy import and_, delete, select
from sqlalchemy.orm import Session

from app.models import Menu, RoleMenu, User, UserMenu
from app.schemas.menus import MenuChanges, UserMenuItem, UserMenuOut
from app.schemas.users import Role

# Everyone needs Settings, and without Menu permission an admin could not undo a mistake
LOCKED = {"student": {"settings"}, "admin": {"settings", "menus"}}
ALWAYS_ACTIVE = {"settings", "menus"}
# The APIs behind these pages refuse students, so students can't get the menus either
ADMIN_ONLY = {"users", "menus", "manage-jobs", "manage-resources"}


def invalid(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


# --- Who may use which menu ---


def get_user_menus(db: Session, user: User) -> list[UserMenuOut]:
    """Every menu, with the default of the user's role and what this user gets."""
    rows = db.execute(
        select(Menu, RoleMenu.id, UserMenu.is_allowed)
        .outerjoin(RoleMenu, and_(RoleMenu.menu_id == Menu.id, RoleMenu.role == user.role))
        .outerjoin(UserMenu, and_(UserMenu.menu_id == Menu.id, UserMenu.user_id == user.id))
        .order_by(Menu.sort_order, Menu.id)
    )
    result = []
    for menu, role_menu_id, own_setting in rows:
        is_default = role_menu_id is not None
        is_allowed = is_default if own_setting is None else own_setting
        # An own setting can be left over from before the user's role changed
        if menu.slug in LOCKED[user.role]:
            is_allowed = True
        elif user.role == "student" and menu.slug in ADMIN_ONLY:
            is_allowed = False
        result.append(
            UserMenuOut(
                id=menu.id,
                name=menu.name,
                slug=menu.slug,
                path=menu.path,
                icon=menu.icon,
                is_active=menu.is_active,
                is_default=is_default,
                is_allowed=is_allowed,
            )
        )
    return result


def get_sidebar(db: Session, user: User) -> list[UserMenuOut]:
    return [menu for menu in get_user_menus(db, user) if menu.is_active and menu.is_allowed]


def has_menu(db: Session, user: User, slugs: tuple[str, ...]) -> bool:
    """Whether the user can open at least one of these menus."""
    return any(menu.slug in slugs for menu in get_sidebar(db, user))


# --- Menu list ---


def list_menus(db: Session) -> list[Menu]:
    return list(db.scalars(select(Menu).order_by(Menu.sort_order, Menu.id)))


def lock_menus(db: Session) -> dict[int, Menu]:
    """All menus by id. Changes to menus and permissions wait for each other."""
    menus = db.scalars(select(Menu).order_by(Menu.id).with_for_update(key_share=True))
    return {menu.id: menu for menu in menus}


def update_menu(db: Session, menu_id: int, changes: MenuChanges) -> Menu:
    menus = lock_menus(db)
    menu = menus.get(menu_id)
    if menu is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This menu does not exist.")
    if changes.is_active is False and menu.slug in ALWAYS_ACTIVE:
        raise invalid(f"{menu.name} can't be turned off.")
    if changes.name and any(
        other.id != menu_id and other.name.lower() == changes.name.lower()
        for other in menus.values()
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Another menu has this name.")
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(menu, field, value)
    db.commit()
    return menu


def set_order(db: Session, menu_ids: list[int]) -> list[Menu]:
    menus = lock_menus(db)
    if sorted(menu_ids) != sorted(menus):
        raise invalid("Send every menu exactly once.")
    for position, menu_id in enumerate(menu_ids, start=1):
        menus[menu_id].sort_order = position
    db.commit()
    return list_menus(db)


# --- Permissions ---


def list_role_menus(db: Session, role: Role) -> list[Menu]:
    query = select(Menu).join(RoleMenu).where(RoleMenu.role == role)
    return list(db.scalars(query.order_by(Menu.sort_order, Menu.id)))


def set_role_menus(db: Session, role: Role, menu_ids: list[int]) -> list[Menu]:
    menus = lock_menus(db)
    check_permissions(menus, role, {menu.id: menu.id in menu_ids for menu in menus.values()})
    check_ids(menus, menu_ids)
    db.execute(delete(RoleMenu).where(RoleMenu.role == role))
    db.add_all(RoleMenu(role=role, menu_id=menu_id) for menu_id in menu_ids)
    db.commit()
    return list_role_menus(db, role)


def set_user_menus(db: Session, user: User, items: list[UserMenuItem]) -> list[UserMenuOut]:
    """Replace the user's own settings. Those equal to the role default are not kept."""
    menus = lock_menus(db)
    wanted = {item.menu_id: item.is_allowed for item in items}
    check_ids(menus, [item.menu_id for item in items])
    check_permissions(menus, user.role, wanted)
    defaults = {menu.id for menu in list_role_menus(db, user.role)}
    db.execute(delete(UserMenu).where(UserMenu.user_id == user.id))
    db.add_all(
        UserMenu(user_id=user.id, menu_id=menu_id, is_allowed=is_allowed)
        for menu_id, is_allowed in wanted.items()
        if is_allowed != (menu_id in defaults)
    )
    db.commit()
    return get_user_menus(db, user)


def check_ids(menus: dict[int, Menu], menu_ids: list[int]) -> None:
    if len(set(menu_ids)) != len(menu_ids):
        raise invalid("Send each menu only once.")
    if not menus.keys() >= set(menu_ids):
        raise invalid("One of these menus does not exist.")


def check_permissions(menus: dict[int, Menu], role: Role, wanted: dict[int, bool]) -> None:
    for menu_id, is_allowed in wanted.items():
        menu = menus[menu_id]
        if not is_allowed and menu.slug in LOCKED[role]:
            raise invalid(f"{menu.name} can't be removed.")
        if is_allowed and role == "student" and menu.slug in ADMIN_ONLY:
            raise invalid(f"{menu.name} is only for admins.")
