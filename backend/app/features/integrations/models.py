import datetime as dt

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text  # type: ignore
from sqlalchemy.orm import Mapped, mapped_column, relationship  # type: ignore

from app.core.database import Base
from app.core.orm import PublicId, utcnow
from app.features.documents.models import Document
from app.features.users.models import User


class Integration(PublicId, Base):
    __tablename__ = "integrations"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(20))
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_send: Mapped[bool] = mapped_column(Boolean, default=False)
    mapping: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class IntegrationDelivery(PublicId, Base):
    """Un envoi d'un document vers un système cible : réussi ou échoué, manuel ou automatique."""

    __tablename__ = "integration_deliveries"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)  # vide : envoi automatique
    auto: Mapped[bool] = mapped_column(Boolean, default=False)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    integration: Mapped[Integration] = relationship()
    document: Mapped[Document] = relationship()
    user: Mapped[User | None] = relationship()
