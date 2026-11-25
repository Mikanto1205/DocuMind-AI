import datetime as dt
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.schemas import ORM, FieldName, PublicUuid
from app.features.anomalies.schemas import AnomalyOut


class FieldOut(ORM):
    id: PublicUuid
    name: str
    value: str | None
    original_value: str | None
    confidence: float
    status: str
    bbox: dict | None = None
    source_name: str | None = None  # nom lu sur le document avant harmonisation (« total_facture »)


class FieldUpdate(BaseModel):
    name: FieldName
    value: str = Field(max_length=2000)


class FieldsUpdate(BaseModel):
    fields: list[FieldUpdate] = Field(max_length=200)


class EventOut(ORM):
    id: PublicUuid
    action: str
    details: dict[str, Any]
    user_name: str | None
    created_at: dt.datetime


class CommentOut(ORM):
    id: PublicUuid
    kind: str
    text: str
    user_name: str | None
    created_at: dt.datetime


class DocumentOut(ORM):
    id: PublicUuid
    filename: str
    mime_type: str
    size_bytes: int
    doc_type: str
    doc_type_label: str | None = None
    status: str
    stage: str | None = None
    source: str
    language: str | None
    global_confidence: float | None
    ocr_confidence: float | None
    engine: str | None
    processing_seconds: float | None
    error_message: str | None
    fraud_score: int = 0
    fraud_score_prev: int = 0
    confidence_score: float = 1.0
    escalated: bool = False
    assigned_to: Annotated[UUID | None, Field(validation_alias="assigned_to_uuid")] = None
    assigned_to_name: str | None = None
    uploaded_by_name: str | None
    anomaly_count: int
    created_at: dt.datetime
    validated_at: dt.datetime | None


class DocumentDetail(DocumentOut):
    ocr_text: str | None
    ocr_method: str | None
    sha256: str
    structured: dict | None = None
    fields: list[FieldOut]
    anomalies: list[AnomalyOut]
    events: list[EventOut]
    comments: list[CommentOut]


class RejectIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
