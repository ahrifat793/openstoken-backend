from pydantic import BaseModel

from app.schemas.common import Changes, Description, FromModel, Link, RowId, ShortText, one_line


class CategoryOut(FromModel):
    id: int
    name: str


class SocialLinkOut(FromModel):
    platform: str
    url: str


class ResourceOut(FromModel):
    id: int
    title: str
    description: str | None
    url: str
    source_name: str | None
    category: CategoryOut
    is_featured: bool
    is_free: bool


class NewResource(BaseModel):
    title: one_line(200)
    description: Description | None = None
    url: Link
    source_name: ShortText
    category_id: RowId
    is_featured: bool = False
    is_free: bool = False


class ResourceChanges(Changes):
    # The None defaults only mean "not sent"
    title: one_line(200) = None
    description: Description | None = None
    url: Link = None
    source_name: ShortText = None
    category_id: RowId = None
    is_featured: bool = None
    is_free: bool = None
