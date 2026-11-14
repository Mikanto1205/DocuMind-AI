"""Modèles pour les insights et l'historique des améliorations."""

import datetime as dt

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.orm import PublicId, utcnow


class LearningEvent(PublicId, Base):
    """Historique des événements d'apprentissage (suggestions, promotions, rejets)."""

    __tablename__ = "learning_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)

    event_type: Mapped[str] = mapped_column(String(30), index=True)
    title: Mapped[str] = mapped_column(String(255))
    domain: Mapped[str] = mapped_column(String(30), default="rules")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    origin: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")

    related_suggestion_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    related_reference_run_id: Mapped[int | None] = mapped_column(ForeignKey("reference_runs.id"), nullable=True)

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
