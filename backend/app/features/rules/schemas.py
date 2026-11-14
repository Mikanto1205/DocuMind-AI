import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.schemas import ORM, FieldName, PublicUuid

MAX_REGEX = 200
# Motifs à retour arrière catastrophique (ReDoS) : quantificateur appliqué à un groupe déjà quantifié
_NESTED_QUANTIFIER = re.compile(r"\((?:[^()\\]|\\.)*[+*}](?:[^()\\]|\\.)*\)\s*[+*{]")


def check_rule_regex(v: str | None) -> None:
    """Expression d'une règle métier : compilable, courte, sans quantificateurs imbriqués (OWASP ReDoS)."""
    if not v:
        raise ValueError("Expression régulière requise")
    if len(v) > MAX_REGEX:
        raise ValueError(f"Expression régulière trop longue ({MAX_REGEX} caractères maximum)")
    try:
        re.compile(v)
    except re.error as exc:
        raise ValueError(f"Expression régulière invalide : {exc}") from exc
    if _NESTED_QUANTIFIER.search(v):
        raise ValueError("Expression refusée : quantificateurs imbriqués (risque de blocage du serveur)")


class RuleIn(BaseModel):
    name: str = Field(min_length=3, max_length=150)
    doc_type: str = Field(default="*", pattern=r"^(\*|[a-z_]{1,60})$")
    field: FieldName
    operator: Literal["gt", "gte", "lt", "lte", "eq", "regex", "required"]
    value: str | None = Field(default=None, max_length=255)
    severity: Literal["info", "moyenne", "haute"] = "moyenne"
    active: bool = True

    @field_validator("value")
    @classmethod
    def _regex_ok(cls, v, info):
        if info.data.get("operator") == "regex":
            check_rule_regex(v)
        return v


class RuleOut(RuleIn, ORM):
    id: PublicUuid


class RuleToggle(BaseModel):
    active: bool
