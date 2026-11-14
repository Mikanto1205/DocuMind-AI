"""Briques communes aux schémas Pydantic de toutes les fonctionnalités."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# Identifiant public : lu dans la colonne uuid de l'objet, exposé sous le nom « id »
PublicUuid = Annotated[UUID, Field(validation_alias="uuid")]
# Nom de champ extrait (snake_case)
FieldName = Annotated[str, Field(pattern=r"^[a-z0-9_]{1,60}$")]


class ORM(BaseModel):
    """Schéma de sortie construit depuis un objet SQLAlchemy."""

    model_config = ConfigDict(from_attributes=True)
