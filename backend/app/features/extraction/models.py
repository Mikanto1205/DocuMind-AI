import datetime as dt

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.orm import PublicId, utcnow


class FieldAlias(PublicId, Base):
    """Règle de mapping approuvée : nom de champ variant produit par l'IA → nom standard."""

    __tablename__ = "field_aliases"
    __table_args__ = (UniqueConstraint("tenant_id", "alias", name="ux_field_aliases_tenant_alias"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    alias: Mapped[str] = mapped_column(String(80))
    canonical: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
