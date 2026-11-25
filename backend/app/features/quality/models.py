import datetime as dt
from uuid import UUID

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.orm import PublicId, utcnow
from app.features.documents.models import Document


class ReferenceCase(PublicId, Base):
    """Cas du jeu de référence : copie d'un document validé par un humain (vérité terrain).
    Supprimé automatiquement par la base si le document source est supprimé (droit à l'oubli)."""

    __tablename__ = "reference_cases"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    doc_type: Mapped[str] = mapped_column(String(60))
    ocr_text: Mapped[str] = mapped_column(Text)
    expected: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    document: Mapped[Document] = relationship()

    @property
    def document_uuid(self) -> UUID | None:
        return self.document.uuid if self.document else None


class ReferenceRun(PublicId, Base):
    __tablename__ = "reference_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    mode: Mapped[str] = mapped_column(String(15))  # heuristique | complet | apprentissage
    model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="running")  # running | done | error
    total: Mapped[int] = mapped_column(Integer, default=0)
    done: Mapped[int] = mapped_column(Integer, default=0)
    precision: Mapped[float | None] = mapped_column(Float, nullable=True)
    classification_accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline: Mapped[bool] = mapped_column(Boolean, default=False)
    verdict: Mapped[str | None] = mapped_column(String(15), nullable=True)  # reference | ok | regression
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    details: Mapped[list | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Version du prompt évaluée (empreinte, modes avec IA) ; décision humaine d'adoption ou de refus
    prompt_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    decision: Mapped[str | None] = mapped_column(String(10), nullable=True)  # adoptee | refusee
    decided_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decided_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class FinetuneExport(PublicId, Base):
    """Export d'un jeu de données de fine-tuning (historique, page « Export fine-tuning »).

    Les corrections ne sont PAS recopiées ici : elles restent dans extraction_fields / validation_events. On ne
    conserve que les critères, les compteurs, le fichier généré (chiffré, durée limitée) et la provenance des
    lignes (identifiants publics des documents et noms des champs corrigés : aucune valeur, aucune donnée
    personnelle)."""

    __tablename__ = "finetune_exports"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    criteria: Mapped[dict] = mapped_column(JSON, default=dict)
    format: Mapped[str] = mapped_column(String(30))
    target: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(12))  # « termine » ou « echec »
    selected: Mapped[int] = mapped_column(Integer, default=0)
    conforming: Mapped[int] = mapped_column(Integer, default=0)
    nonconforming_included: Mapped[int] = mapped_column(Integer, default=0)
    exported: Mapped[int] = mapped_column(Integer, default=0)
    excluded: Mapped[dict] = mapped_column(JSON, default=dict)  # motif → nombre d'exemples écartés
    manifest: Mapped[list] = mapped_column(JSON, default=list)  # provenance de chaque ligne, sans valeur
    filename: Mapped[str | None] = mapped_column(String(120), nullable=True)
    file_ref: Mapped[str | None] = mapped_column(String(500), nullable=True)  # fichier chiffré (storage)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    expires_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    downloads: Mapped[int] = mapped_column(Integer, default=0)
    last_download_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
