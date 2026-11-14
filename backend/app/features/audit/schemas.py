from typing import Any

from app.core.schemas import ORM


class AuditOut(ORM):
    """Entrée du journal : numéros entiers conservés, ils font partie des données signées."""

    id: int
    user_id: int | None
    action: str
    entity: str
    entity_id: int | None
    details: dict[str, Any]
    ts: str
    hash: str
    prev_hash: str
