from typing import Literal

from pydantic import BaseModel

from app.schemas.common import FullName, RowId, UniversityEmail
from app.schemas.profile import ProfileChanges, UserInfo

Role = Literal["student", "admin"]
UserStatus = Literal["active", "inactive"]


class UserOut(UserInfo):
    status: UserStatus
    is_email_verified: bool


class NewUser(BaseModel):
    full_name: FullName
    email: UniversityEmail
    role: Role
    department_id: RowId | None = None


class UserChanges(ProfileChanges):
    role: Role = None
    status: UserStatus = None
