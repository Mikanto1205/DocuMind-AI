from uuid import UUID

from pydantic import BaseModel, Field


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    # Absente : une nouvelle conversation est créée, titrée d'après la question
    conversation_id: UUID | None = None


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    document_ids: list[UUID] = Field(default_factory=list, max_length=10)


class ConversationUpdate(BaseModel):
    """Champs modifiables ; un champ absent reste inchangé."""

    title: str | None = Field(default=None, min_length=1, max_length=120)
    pinned: bool | None = None
    archived: bool | None = None
    shared: bool | None = None


class AttachIn(BaseModel):
    document_ids: list[UUID] = Field(min_length=1, max_length=10)
