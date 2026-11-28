import datetime as dt

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text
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
    # « manuelle » (créée dans le formulaire) ou « suggestion » (proposée par l'analyse, acceptée par un humain)
    origin: Mapped[str] = mapped_column(String(12), default="manuelle")
    suggestion_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class RuleSuggestion(PublicId, Base):
    """Proposition de règle issue de l'analyse automatique des documents (règles fixes, sans IA générative).

    Jamais appliquée ni activée sans décision d'un administrateur. Décision « ponctuelle » : la règle est
    contrôlée sur le seul document d'origine (anomalies/service.refresh_anomalies) ; « permanente » : une
    BusinessRule est créée, inactive sauf choix explicite « Activer dès maintenant »."""

    __tablename__ = "rule_suggestions"
    __table_args__ = (Index("ux_rule_suggestions_key", "tenant_id", "dedup_key", unique=True),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    dedup_key: Mapped[str] = mapped_column(String(200))  # type:champ:contrôle (même clé = même règle)
    source: Mapped[str] = mapped_column(String(20))  # corrections, champ_manquant, format, montant
    engine: Mapped[str] = mapped_column(String(20), default="regles")  # moteur ; « groq » possible plus tard
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    doc_type: Mapped[str] = mapped_column(String(60))
    field: Mapped[str] = mapped_column(String(60))
    operator: Mapped[str] = mapped_column(String(15))
    value: Mapped[str | None] = mapped_column(String(255), nullable=True)  # vide : à définir par l'utilisateur
    severity: Mapped[str] = mapped_column(String(10), default="moyenne")
    needs_value: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str] = mapped_column(Text)
    evidence: Mapped[list | None] = mapped_column(JSON, nullable=True)  # [{label, value}] affichés à l'écran
    documents_count: Mapped[int] = mapped_column(Integer, default=1)
    document_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)  # documents concernés, comptés une fois
    status: Mapped[str] = mapped_column(String(12), default="en_attente")  # en_attente, acceptee, refusee
    decision: Mapped[str | None] = mapped_column(String(12), nullable=True)  # ponctuelle, permanente
    modified: Mapped[bool] = mapped_column(Boolean, default=False)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decided_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rule_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
