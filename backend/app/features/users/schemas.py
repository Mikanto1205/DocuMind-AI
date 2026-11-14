from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from app.core.schemas import ORM, PublicUuid
from app.core.security import check_password_policy

Role = Literal["operateur", "superviseur", "admin", "auditeur"]


def _policy(v: str | None) -> str | None:
    if v is not None:
        check_password_policy(v)
    return v


Password = Annotated[str, Field(max_length=128), AfterValidator(_policy)]


class UserOut(ORM):
    id: PublicUuid
    email: str
    full_name: str
    role: str
    is_active: bool


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: Password
    role: Role = "operateur"


class UserUpdate(BaseModel):
    email: EmailStr | None = None
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    role: Role | None = None
    is_active: bool | None = None
    password: Password | None = None
