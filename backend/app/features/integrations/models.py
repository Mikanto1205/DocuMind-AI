import datetime as dt

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint  # type: ignore
from sqlalchemy.orm import Mapped, mapped_column, relationship  # type: ignore

from app.core.database import Base
from app.core.orm import PublicId, utcnow
from app.features.documents.models import Document
from app.features.users.models import User


class ErpTemplate(PublicId, Base):
    """Modèle de correspondance réutilisable : champs standards DocuMind → champs d'un ERP.

    Source unique des modèles (page « Modèles ERP »). Une intégration en copie les lignes dans son propre mapping
    (adaptations possibles) et retient la version copiée : une modification du modèle n'écrase jamais un mapping
    d'intégration ; elle est signalée, et l'actualisation est une action explicite.
    rows : [{"target", "source", "type", "required", "label"}] ; builtin_key : modèle fourni (réinitialisable)."""

    __tablename__ = "erp_templates"
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="ux_erp_templates_tenant_name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    erp: Mapped[str] = mapped_column(String(20))
    doc_type: Mapped[str] = mapped_column(String(40), default="facture")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    rows: Mapped[list] = mapped_column(JSON, default=list)
    version: Mapped[int] = mapped_column(Integer, default=1)
    builtin_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Integration(PublicId, Base):
    __tablename__ = "integrations"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(20))
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Types de documents autorisés (ex. ["facture"]) ; le type du modèle associé est aussi autorisé.
    # Liste vide : aucun envoi possible tant que l'administrateur n'a pas choisi les types.
    doc_types: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Types sensibles (CV, RH, relevé bancaire…) explicitement autorisés par un administrateur ; vide par défaut
    sensitive_types: Mapped[list | None] = mapped_column(JSON, nullable=True)
    auto_send: Mapped[bool] = mapped_column(Boolean, default=False)
    # Ancien format {champ_cible: champ_source}, tenu à jour pour compatibilité ; la référence est mapping_rows
    mapping: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    mapping_rows: Mapped[list | None] = mapped_column(JSON, nullable=True)
    template_id: Mapped[int | None] = mapped_column(
        ForeignKey("erp_templates.id", ondelete="SET NULL"), nullable=True, index=True
    )
    template_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Lignes du modèle telles que copiées (version template_version) : référence des adaptations et des écarts
    template_snapshot: Mapped[list | None] = mapped_column(JSON, nullable=True)
    mapping_updated_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mapping_updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Connexion ERP propre à l'intégration (Odoo : url, database, login ; Dolibarr : url) ; secret chiffré
    config: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    secret_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_test_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_test_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    template: Mapped[ErpTemplate | None] = relationship()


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
    erp_id: Mapped[str | None] = mapped_column(String(100), nullable=True)  # enregistrement créé dans l'ERP
    resend: Mapped[bool] = mapped_column(Boolean, default=False)  # renvoi volontaire, confirmé par l'utilisateur
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    integration: Mapped[Integration] = relationship()
    document: Mapped[Document] = relationship()
    user: Mapped[User | None] = relationship()
