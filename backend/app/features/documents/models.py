import datetime as dt
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.orm import PublicId, utcnow
from app.features.users.models import User

if TYPE_CHECKING:  # relations déclarées par leur nom : pas d'import circulaire entre fonctionnalités
    from app.features.anomalies.models import Anomaly
    from app.features.notifications.models import Notification


class Document(PublicId, Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(500))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    # Type : un des types connus (règles métier, rapprochement) ou un type reconnu par l'IA (« ordre_virement »)
    doc_type: Mapped[str] = mapped_column(String(60), default="inconnu", index=True)
    doc_type_label: Mapped[str | None] = mapped_column(
        String(120), nullable=True
    )  # « Autorisation d'ordre de virement »
    status: Mapped[str] = mapped_column(String(20), default="uploaded", index=True)
    stage: Mapped[str | None] = mapped_column(String(20), nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="upload")
    language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Position du début de chaque page dans ocr_text (pages séparées par une ligne vide) : [0, 1830, …]
    page_starts: Mapped[list | None] = mapped_column(JSON, nullable=True)
    ocr_method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    global_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    engine: Mapped[str | None] = mapped_column(String(60), nullable=True)
    # Données détaillées selon le type (CV : expériences, formations…), en lecture ; les champs plats (fields)
    # restent la référence corrigée par les opérateurs et lue par les autres modules
    structured: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    processing_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    had_corrections: Mapped[bool] = mapped_column(Boolean, default=False)
    fraud_score: Mapped[int] = mapped_column(Integer, default=0)
    fraud_score_prev: Mapped[int] = mapped_column(Integer, default=0)
    confidence_score: Mapped[float] = mapped_column(Float, default=1.0, index=True)
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    validated_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    uploader: Mapped[User | None] = relationship(foreign_keys="Document.uploaded_by")
    assignee: Mapped[User | None] = relationship(foreign_keys="Document.assigned_to")
    fields: Mapped[list["ExtractionField"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    events: Mapped[list["ValidationEvent"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    anomalies: Mapped[list["Anomaly"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    comments: Mapped[list["DocumentComment"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    notifications: Mapped[list["Notification"]] = relationship(back_populates="document", cascade="all, delete-orphan")

    @property
    def uploaded_by_name(self) -> str | None:
        return self.uploader.full_name if self.uploader else None

    @property
    def assigned_to_name(self) -> str | None:
        return self.assignee.full_name if self.assignee else None

    @property
    def assigned_to_uuid(self) -> UUID | None:
        return self.assignee.uuid if self.assignee else None

    @property
    def anomaly_count(self) -> int:
        return sum(1 for a in self.anomalies if not a.resolved)


class ExtractionField(PublicId, Base):
    __tablename__ = "extraction_fields"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(15), default="ok")
    bbox: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Harmonisation : nom lu sur le document avant correspondance (« total_facture ») et règle appliquée
    # (id de field_aliases ; 0 = correspondance intégrée). None : champ extrait directement sous ce nom.
    source_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    alias_rule_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    document: Mapped[Document] = relationship(back_populates="fields")


class ValidationEvent(PublicId, Base):
    __tablename__ = "validation_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(30))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    document: Mapped[Document] = relationship(back_populates="events")
    user: Mapped[User | None] = relationship()

    @property
    def user_name(self) -> str | None:
        return self.user.full_name if self.user else "Système"


class DocumentComment(PublicId, Base):
    __tablename__ = "document_comments"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), default="commentaire")
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    document: Mapped[Document] = relationship(back_populates="comments")
    user: Mapped[User | None] = relationship()

    @property
    def user_name(self) -> str | None:
        return self.user.full_name if self.user else "Système"


class DocumentLine(PublicId, Base):
    """Ligne d'article d'un tableau (facture, bon de commande…)."""

    __tablename__ = "document_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    line_no: Mapped[int] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    quantity: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    total: Mapped[float | None] = mapped_column(Float, nullable=True)
    tax_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
