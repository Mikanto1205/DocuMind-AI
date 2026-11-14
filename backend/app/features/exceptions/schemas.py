from uuid import UUID

from pydantic import BaseModel, Field


class CommentIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class AssignIn(BaseModel):
    user_id: UUID | None = None


class EscalateIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
    escalate: bool = True
