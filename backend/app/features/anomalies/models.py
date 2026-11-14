import datetime as dt
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.orm import PublicId, utcnow
from app.features.documents.models import Document
from app.features.users.models import User


class Anomaly(PublicId, Base):
    __tablename__ = "anomalies"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(25))
    severity: Mapped[str] = mapped_column(String(10), default="moyenne")
    message: Mapped[str] = mapped_column(Text)
    related_document_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    # Résolution : qui, quand, pourquoi (effacés si l'anomalie est rouverte ; l'historique garde la trace)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resolved_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    document: Mapped[Document] = relationship(back_populates="anomalies")
    related_document: Mapped[Document | None] = relationship(
        primaryjoin="foreign(Anomaly.related_document_id) == Document.id", viewonly=True
    )
    resolver: Mapped[User | None] = relationship()

    @property
    def resolved_by_name(self) -> str | None:
        return self.resolver.full_name if self.resolver else None

    @property
    def document_filename(self) -> str | None:
        return self.document.filename if self.document else None

    @property
    def document_uuid(self) -> UUID | None:
        return self.document.uuid if self.document else None

    @property
    def related_document_uuid(self) -> UUID | None:
        return self.related_document.uuid if self.related_document else None
