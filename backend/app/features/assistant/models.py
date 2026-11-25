import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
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


class EmbeddingConfig(Base):
    """Fournisseur d'embeddings d'un tenant (distinct de Groq, qui génère les réponses).
    La clé API est chiffrée (Fernet, FILE_ENCRYPTION_KEY) et n'est jamais renvoyée par l'API."""

    __tablename__ = "embedding_configs"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), unique=True, index=True)
    provider: Mapped[str] = mapped_column(String(20))
    base_url: Mapped[str] = mapped_column(String(255))
    model: Mapped[str] = mapped_column(String(80))
    api_key_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    dimension: Mapped[int | None] = mapped_column(nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_test_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_test_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[int | None] = mapped_column(nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DocumentChunk(Base):
    """Fragment de texte d'un document et son vecteur, pour un modèle donné. Réindexer remplace les fragments
    du couple (document, modèle) dans une même transaction : jamais de doublon."""

    __tablename__ = "document_chunks"
    __table_args__ = (UniqueConstraint("document_id", "model", "chunk_index", name="ux_document_chunks"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    chunk_index: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(80), index=True)
    dimension: Mapped[int]
    digest: Mapped[str] = mapped_column(String(64))
    vector: Mapped[list] = mapped_column(JSON)
    # Référence dans le document : page (1…n ; None pour la fiche ou un document sans repère de page) et
    # position du fragment dans ocr_text
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DocumentIndexState(Base):
    """État d'indexation vectorielle d'un document : « en_cours », « indexe » ou « echec » (avec l'erreur et le
    nombre de tentatives). Sans ligne, ou si le contenu a changé depuis : « en attente »."""

    __tablename__ = "document_index_states"
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    status: Mapped[str] = mapped_column(String(12), index=True)
    model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class VectorIndexRun(Base):
    """Opération sur l'index (indexation, synchronisation, nettoyage) : progression, bilan, erreurs."""

    __tablename__ = "vector_index_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    kind: Mapped[str] = mapped_column(String(15))  # indexation | nettoyage
    model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="running")  # running | done | error
    total: Mapped[int] = mapped_column(default=0)
    done: Mapped[int] = mapped_column(default=0)
    ok: Mapped[int] = mapped_column(default=0)
    failed: Mapped[int] = mapped_column(default=0)
    chunks: Mapped[int] = mapped_column(default=0)
    errors: Mapped[list | None] = mapped_column(JSON, nullable=True)
    started_by: Mapped[int | None] = mapped_column(nullable=True)
    started_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VectorSearchFeedback(Base):
    """Évaluation d'un résultat de test de recherche par un administrateur (pertinent, partiel, non pertinent)."""

    __tablename__ = "vector_search_feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(nullable=True)
    query: Mapped[str] = mapped_column(String(300))
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    chunk_index: Mapped[int | None] = mapped_column(nullable=True)
    model: Mapped[str] = mapped_column(String(80))
    rating: Mapped[str] = mapped_column(String(10))  # pertinent | partiel | non
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
