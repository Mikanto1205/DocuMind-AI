import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.orm import PublicId, utcnow

if TYPE_CHECKING:
    from app.features.documents.models import Document


class DocumentEmbedding(Base):
    """Vecteur d'un document pour la recherche sémantique de l'assistant."""

    __tablename__ = "document_embeddings"
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    model: Mapped[str] = mapped_column(String(80))
    digest: Mapped[str] = mapped_column(String(64))
    vector: Mapped[list] = mapped_column(JSON)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Conversation(PublicId, Base):
    """Conversation de l'assistant : appartient à un utilisateur et à son tenant ; supprimée avec lui.
    Partagée (`shared`), elle reste lisible en lecture seule par les membres du même tenant, jamais au-delà."""

    __tablename__ = "assistant_conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    archived_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    shared: Mapped[bool] = mapped_column(Boolean, default=False)
    messages: Mapped[list["ConversationMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="ConversationMessage.id"
    )
    documents: Mapped[list["ConversationDocument"]] = relationship(
        cascade="all, delete-orphan", order_by="ConversationDocument.added_at"
    )


class ConversationMessage(Base):
    """Message d'une conversation : question (role « user ») ou réponse (role « ai ») avec ses sources et ses faits."""

    __tablename__ = "assistant_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("assistant_conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(10))
    text: Mapped[str] = mapped_column(Text)
    data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class ConversationDocument(Base):
    """Lien conversation ↔ document (plusieurs à plusieurs). `origin` : « joint » par l'utilisateur ou « cite »
    comme source d'une réponse. Supprimer la conversation supprime le lien, jamais le document."""

    __tablename__ = "assistant_conversation_documents"
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("assistant_conversations.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    origin: Mapped[str] = mapped_column(String(10), default="cite")
    added_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    document: Mapped["Document"] = relationship()
