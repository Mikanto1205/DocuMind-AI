import datetime as dt
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.schemas import ORM, PublicUuid


class AnomalyOut(ORM):
    id: PublicUuid
    document_id: Annotated[UUID | None, Field(validation_alias="document_uuid")] = None
    document_filename: str | None = None
    kind: str
    severity: str
    message: str
    related_document_id: Annotated[UUID | None, Field(validation_alias="related_document_uuid")] = None
    resolved: bool
    resolved_at: dt.datetime | None = None
    resolved_by_name: str | None = None
    resolution_note: str | None = None
    created_at: dt.datetime


class ResolveIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class ReopenIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
