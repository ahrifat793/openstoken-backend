from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import LearningResource, ResourceCategory, SocialLink
from app.schemas.resources import NewResource, ResourceChanges


def list_categories(db: Session) -> list[ResourceCategory]:
    query = select(ResourceCategory).order_by(ResourceCategory.sort_order, ResourceCategory.id)
    return list(db.scalars(query))


def list_social_links(db: Session) -> list[SocialLink]:
    query = select(SocialLink).where(SocialLink.is_active)
    return list(db.scalars(query.order_by(SocialLink.sort_order, SocialLink.id)))


def list_resources(
    db: Session,
    *,
    category_id: int | None,
    is_featured: bool | None,
    is_free: bool | None,
    search: str,
) -> list[LearningResource]:
    query = select(LearningResource).options(joinedload(LearningResource.category))
    if category_id is not None:
        query = query.where(LearningResource.category_id == category_id)
    if is_featured is not None:
        query = query.where(LearningResource.is_featured == is_featured)
    if is_free is not None:
        query = query.where(LearningResource.is_free == is_free)
    if search := search.strip():
        query = query.where(
            or_(
                LearningResource.title.icontains(search, autoescape=True),
                LearningResource.source_name.icontains(search, autoescape=True),
            )
        )
    return list(
        db.scalars(query.order_by(LearningResource.is_featured.desc(), LearningResource.id.desc()))
    )


def create_resource(db: Session, data: NewResource) -> LearningResource:
    check_category(db, data.category_id)
    resource = LearningResource(**data.model_dump())
    db.add(resource)
    db.commit()
    return resource


def update_resource(db: Session, resource_id: int, changes: ResourceChanges) -> LearningResource:
    resource = get_resource(db, resource_id)
    check_category(db, changes.category_id)
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(resource, field, value)
    db.commit()
    return resource


def delete_resource(db: Session, resource_id: int) -> None:
    db.delete(get_resource(db, resource_id))
    db.commit()


def get_resource(db: Session, resource_id: int) -> LearningResource:
    resource = db.get(LearningResource, resource_id)
    if resource is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This resource does not exist.")
    return resource


def check_category(db: Session, category_id: int | None) -> None:
    if category_id is not None and db.get(ResourceCategory, category_id) is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "This category does not exist."
        )
