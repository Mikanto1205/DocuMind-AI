import datetime as dt

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.orm import PublicId, utcnow


class FieldAlias(PublicId, Base):
    """Correspondance d'harmonisation : nom de champ variant (« total_facture ») → champ standard (« montant_ttc »).

    Statuts : « proposee » (détectée par le système, en attente de décision), « validee » (seule appliquée aux
    traitements), « refusee » (n'est plus proposée), « desactivee » (règle validée mise en pause). Un nom variant
    n'a qu'une correspondance par organisation : pas de règles contradictoires."""

    __tablename__ = "field_aliases"
    __table_args__ = (UniqueConstraint("tenant_id", "alias", name="ux_field_aliases_tenant_alias"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    alias: Mapped[str] = mapped_column(String(80))
    canonical: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(12), default="validee", index=True)
    source: Mapped[str] = mapped_column(String(12), default="manuel")  # « manuel » ou « suggestion »
    doc_type: Mapped[str | None] = mapped_column(String(40), nullable=True)  # type où le nom a été détecté
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    occurrences: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decided_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decided_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AIConfiguration(Base):
    """Configuration IA adoptée pour un tenant après évaluation sur le jeu de référence.

    Une seule ligne active par tenant ; les précédentes restent (historique des adoptions). Sans ligne active,
    l'extraction utilise GROQ_MODEL de la configuration du serveur. Le fournisseur reste Groq."""

    __tablename__ = "ai_configurations"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    model: Mapped[str] = mapped_column(String(80))
    prompt_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    previous_model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("reference_runs.id", ondelete="SET NULL"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    adopted_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    adopted_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
