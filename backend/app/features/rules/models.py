import datetime as dt

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.orm import PublicId, utcnow


class BusinessRule(PublicId, Base):
    """Règle métier : condition qui DOIT être vraie sur un champ extrait ; sinon une anomalie est levée
    (rules/service.check_rule, appelé par evaluate pendant le traitement)."""

    __tablename__ = "business_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(20), nullable=True, default="validation")
    doc_type: Mapped[str] = mapped_column(String(60), default="*")
    field: Mapped[str] = mapped_column(String(60))
    operator: Mapped[str] = mapped_column(String(15))
    value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    severity: Mapped[str] = mapped_column(String(10), default="moyenne")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Dates inconnues (NULL) pour les règles créées avant leur ajout et absentes du journal d'audit
    created_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=utcnow)
    updated_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=utcnow)
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
