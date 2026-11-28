"""Résultat de l'analyse contractuelle d'un document (une ligne par document analysé).

Table nécessaire : l'analyse doit être enregistrée, consultable, rattachée à son contrat principal (avenants,
annexes) et vérifiée par un humain (statut, auteur, date). Le document lui-même n'est jamais modifié.
Retour arrière : python -m app.core.migrate rollback analyse_contrats"""

import datetime as dt

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.orm import PublicId, utcnow
from app.features.documents.models import Document


class ContractAnalysis(PublicId, Base):
    __tablename__ = "contract_analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), unique=True, index=True)
    # « principal », « complementaire » ou « non_contractuel » (gardé pour ne pas réanalyser à chaque affichage)
    kind: Mapped[str] = mapped_column(String(20), index=True)
    category: Mapped[str] = mapped_column(String(30), default="indetermine", index=True)
    subtype: Mapped[str | None] = mapped_column(String(80), nullable=True)
    complement: Mapped[str | None] = mapped_column(String(30), nullable=True)
    risk_level: Mapped[str] = mapped_column(String(10), default="faible", index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    # Contrat principal d'un avenant / d'une annexe : rattachement automatique (référence, parties) ou manuel
    parent_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    link_source: Mapped[str | None] = mapped_column(String(10), nullable=True)  # « auto » ou « manuel »
    link_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Empreinte du texte et des champs analysés : réanalyse automatique dès qu'ils changent
    fingerprint: Mapped[str] = mapped_column(String(64))
    engine: Mapped[str] = mapped_column(String(20), default="local")  # « local » ou « local+ia »
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(12), default="a_verifier")  # « a_verifier » ou « verifie »
    analyzed_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    analyzed_by: Mapped[int | None] = mapped_column(Integer, nullable=True)  # None : analyse automatique
    reviewed_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reviewed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    document: Mapped[Document] = relationship(foreign_keys=[document_id])
    parent: Mapped[Document | None] = relationship(foreign_keys=[parent_document_id])
