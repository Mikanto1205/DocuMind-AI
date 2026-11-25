from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, model_validator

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
    db_id: int | None = None  # ✅ On garde db_id
    email: str
    full_name: str
    role: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)

    # ✅ C'est CETTE ligne qui va forcer Pydantic à lire l'attribut "db_id"
    @model_validator(mode="before")
    @classmethod
    def get_db_id(cls, data):
        if hasattr(data, "db_id"):
            return data
        # Si le routeur n'a pas mis db_id, on triche : on utilise l'ID numérique si dispo
        if hasattr(data, "id") and isinstance(data.id, int):
            data.db_id = data.id
        return data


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
