"""Briques communes aux modèles SQLAlchemy de toutes les fonctionnalités."""

import datetime as dt
from uuid import UUID, uuid4

from sqlalchemy import Uuid
from sqlalchemy.orm import Mapped, mapped_column


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class PublicId:
    """Identifiant public (UUID) : seul identifiant exposé par l'API, les URL et les exports. L'entier `id` reste
    la clé interne (clés étrangères, journal d'audit signé, files de traitement) et n'est jamais montré."""

    uuid: Mapped[UUID] = mapped_column(Uuid, unique=True, index=True, default=uuid4)
