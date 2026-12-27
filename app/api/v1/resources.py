from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import SessionDep, get_admin, needs_menu
from app.schemas.common import Message, RowId
from app.schemas.resources import (
    CategoryOut,
    NewResource,
    ResourceChanges,
    ResourceOut,
    SocialLinkOut,
)
from app.services import resources as resources_service

router = APIRouter(tags=["Learning resources"])
# The jobs page shows the resources about career growth
can_read = [needs_menu("resources", "manage-resources", "jobs")]
can_manage = [Depends(get_admin), needs_menu("manage-resources")]


@router.get("/resource-categories", response_model=list[CategoryOut], dependencies=can_read)
def list_categories(db: SessionDep):
    return resources_service.list_categories(db)


@router.get("/social-links", response_model=list[SocialLinkOut], dependencies=can_read)
def list_social_links(db: SessionDep):
    return resources_service.list_social_links(db)


@router.get("/resources", response_model=list[ResourceOut], dependencies=can_read)
def list_resources(
    db: SessionDep,
    category_id: RowId | None = None,
    is_featured: bool | None = None,
    is_free: bool | None = None,
    search: Annotated[str, Query(max_length=100)] = "",
):
    """Featured ones first, then the newest. `search` looks in the title and the source."""
    return resources_service.list_resources(
        db, category_id=category_id, is_featured=is_featured, is_free=is_free, search=search
    )


@router.post(
    "/resources",
    status_code=status.HTTP_201_CREATED,
    response_model=ResourceOut,
    dependencies=can_manage,
)
def create_resource(body: NewResource, db: SessionDep):
    return resources_service.create_resource(db, body)


@router.patch("/resources/{resource_id}", response_model=ResourceOut, dependencies=can_manage)
def update_resource(resource_id: RowId, body: ResourceChanges, db: SessionDep):
    return resources_service.update_resource(db, resource_id, body)


@router.delete("/resources/{resource_id}", dependencies=can_manage)
def delete_resource(resource_id: RowId, db: SessionDep) -> Message:
    resources_service.delete_resource(db, resource_id)
    return Message(message="Resource deleted.")
