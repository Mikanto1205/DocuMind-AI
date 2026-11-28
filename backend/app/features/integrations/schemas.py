from typing import Annotated, Any, Literal
from uuid import UUID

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
    doc_types: list[Annotated[str, Field(pattern=r"^[a-z_]{1,60}$")]] | None = Field(default=None, max_length=50)
    sensitive_types: list[Annotated[str, Field(pattern=r"^[a-z_]{1,60}$")]] | None = Field(default=None, max_length=50)
    enabled: bool | None = None
    auto_send: bool | None = None
    mapping: dict[Annotated[str, Field(max_length=80)], Annotated[str, Field(max_length=60)] | None] | None = Field(
        default=None, max_length=100
    )


class MappingIn(BaseModel):
    targets: list[Annotated[str, Field(max_length=80)]] | None = Field(default=None, max_length=100)


Kind = Literal["odoo", "dolibarr", "erp", "crm", "webhook"]
ErpKind = Literal["odoo", "dolibarr", "generique"]


class MappingRowIn(BaseModel):
    target: str = Field(min_length=1, max_length=80)
    source: str | None = Field(default=None, max_length=60)
    type: Literal["texte", "nombre", "date", "devise", "tiers"] = "texte"
    required: bool = False
    label: str | None = Field(default=None, max_length=200)


class IntegrationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    kind: Kind


class ConnectionIn(BaseModel):
    """Connexion : seuls les champs fournis sont modifiés ; secret vide = conservé."""

    name: str | None = Field(default=None, min_length=2, max_length=80)
    url: str | None = Field(default=None, max_length=500)
    database: str | None = Field(default=None, max_length=120)
    login: str | None = Field(default=None, max_length=120)
    secret: str | None = Field(default=None, max_length=500)


class IntegrationMappingIn(BaseModel):
    template_id: UUID | None = None
    rows: list[MappingRowIn] = Field(max_length=60)


class FromTemplateIn(BaseModel):
    template_id: UUID


class TemplateCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    erp: ErpKind
    doc_type: str = Field(default="facture", max_length=40)
    description: str | None = Field(default=None, max_length=1000)
    copy_from: UUID | None = None
    rows: list[MappingRowIn] | None = Field(default=None, max_length=60)


class TemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    rows: list[MappingRowIn] | None = Field(default=None, max_length=60)
