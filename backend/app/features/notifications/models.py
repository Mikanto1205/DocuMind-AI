import datetime as dt

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.orm import PublicId, utcnow
from app.features.documents.models import Document


class Notification(PublicId, Base):
    """Notification persistante : alerte métier (détectée par une analyse) ou événement système.

    Une notification est partagée par les utilisateurs autorisés (audience = rôles) ; l'état lu / archivé est
    propre à chaque utilisateur (NotificationState). dedup_key évite de recréer la même alerte à chaque calcul."""

    __tablename__ = "notifications"
    __table_args__ = (Index("ux_notifications_dedup", "tenant_id", "dedup_key", unique=True),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=True, index=True
    )
    kind: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(10), default="info")  # historique ; remplacé par priority
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    read_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # historique
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    # Centralisation des alertes
    type: Mapped[str] = mapped_column(String(10), default="alerte")  # « alerte » (métier) ou « evenement »
    category: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    priority: Mapped[str] = mapped_column(String(10), default="info")  # info, faible, moyenne, elevee, critique
    link: Mapped[str | None] = mapped_column(String(300), nullable=True)
    dedup_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    audience: Mapped[str | None] = mapped_column(String(80), nullable=True)  # « ,admin,superviseur, » ; vide = tous
    updated_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    document: Mapped[Document | None] = relationship(back_populates="notifications")


class NotificationState(Base):
    """Lecture et archivage propres à chaque utilisateur (une notification lue par l'un reste non lue pour l'autre)."""

    __tablename__ = "notification_states"
    __table_args__ = (UniqueConstraint("notification_id", "user_id", name="uq_notification_state"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    read_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archived_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationPreference(Base):
    """Préférences d'affichage d'un utilisateur. Elles filtrent l'affichage, jamais la détection des alertes."""

    __tablename__ = "notification_preferences"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
