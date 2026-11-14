from typing import Annotated, Any

from pydantic import BaseModel, Field

from app.core.schemas import ORM, PublicUuid


class IntegrationOut(ORM):
    id: PublicUuid
    name: str
    kind: str
    url: str | None
    enabled: bool
    auto_send: bool = False
    mapping: dict[str, Any] | None = None


class IntegrationUpdate(BaseModel):
    url: str | None = Field(default=None, max_length=500)
    enabled: bool | None = None
    auto_send: bool | None = None
    mapping: dict[Annotated[str, Field(max_length=80)], Annotated[str, Field(max_length=60)] | None] | None = Field(
        default=None, max_length=100
    )


class MappingIn(BaseModel):
    targets: list[Annotated[str, Field(max_length=80)]] | None = Field(default=None, max_length=100)
