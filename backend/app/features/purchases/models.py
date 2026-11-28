"""Tables de l'Analyse des achats (retour arrière : python -m app.core.migrate rollback analyse_achats).

- purchase_links : rapprochements décidés par un humain (associer deux documents, ou refuser une association
  automatique erronée). Nécessaire pour la traçabilité et la correction des rapprochements.
- purchase_anomaly_states : suivi du traitement d'une anomalie d'achat (nouvelle, à examiner, en cours, résolue,
  ignorée avec justification). Les anomalies elles-mêmes sont recalculées à partir des documents ; seule la décision
  humaine est conservée, sous une clé stable (type + documents concernés)."""

import datetime as dt

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.orm import PublicId, utcnow


class PurchaseLink(PublicId, Base):
    __tablename__ = "purchase_links"
    __table_args__ = (UniqueConstraint("tenant_id", "doc_a", "doc_b", name="ux_purchase_links_pair"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    # Paire ordonnée (plus petit identifiant d'abord) : une seule décision par paire de documents
    doc_a: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    doc_b: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    decision: Mapped[str] = mapped_column(String(10))  # « associe » ou « refuse »
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decided_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PurchaseAnomalyState(PublicId, Base):
    __tablename__ = "purchase_anomaly_states"
    __table_args__ = (UniqueConstraint("tenant_id", "key", name="ux_purchase_anomaly_states_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    key: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(12))  # nouvelle, a_examiner, en_cours, resolue, ignoree
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
