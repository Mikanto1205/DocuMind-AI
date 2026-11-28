import datetime as dt
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.schemas import ORM, FieldName, PublicUuid

MAX_REGEX = 200
# Motifs à retour arrière catastrophique (ReDoS) : quantificateur appliqué à un groupe déjà quantifié
_NESTED_QUANTIFIER = re.compile(r"\((?:[^()\\]|\\.)*[+*}](?:[^()\\]|\\.)*\)\s*[+*{]")

Operator = Literal["gt", "gte", "lt", "lte", "eq", "neq", "contains", "regex", "required", "empty"]
# Gravités du moteur d'anomalies : « haute » bloque la validation tant que l'anomalie n'est pas résolue
Severity = Literal["info", "moyenne", "haute"]
Category = Literal["validation", "finance", "dates", "format", "conformite"]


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
    description: str | None = Field(default=None, max_length=500)
    category: Category = "validation"
    doc_type: str = Field(default="*", pattern=r"^(\*|[a-z_]{1,60})$")
    field: FieldName
    operator: Operator
    value: str | None = Field(default=None, max_length=255)
    severity: Severity = "moyenne"
    active: bool = True

    @field_validator("value")
    @classmethod
    def _regex_ok(cls, v, info):
        if info.data.get("operator") == "regex":
            check_rule_regex(v)
        return v

    @model_validator(mode="after")
    def _value_matches_operator(self):
        from app.features.rules.service import NUMERIC_OPS, VALUE_OPS, to_number

        self.value = (self.value or "").strip() or None
        self.description = (self.description or "").strip() or None
        if self.operator in ("required", "empty"):
            self.value = None  # sans objet : la condition porte sur la présence du champ
        elif self.operator in VALUE_OPS and self.value is None:
            raise ValueError("Valeur attendue requise pour cet opérateur")
        if self.operator in NUMERIC_OPS and to_number(self.value) is None:
            raise ValueError("Cet opérateur compare des nombres : la valeur attendue doit être un nombre")
        return self


class RuleOut(ORM):
    id: PublicUuid
    name: str
    description: str | None = None
    category: str | None = None
    doc_type: str
    field: str
    operator: str
    value: str | None = None
    severity: str
    active: bool
    created_at: dt.datetime | None = None
    updated_at: dt.datetime | None = None


class RuleToggle(BaseModel):
    active: bool


class RuleTestIn(BaseModel):
    """Simulation : une règle enregistrée (`rule_id`) ou en cours de saisie (`rule`), sur un document existant."""

    document_id: UUID
    rule_id: UUID | None = None
    rule: RuleIn | None = None

    @model_validator(mode="after")
    def _one_rule(self):
        if (self.rule_id is None) == (self.rule is None):
            raise ValueError("Indiquez une règle enregistrée ou une règle à tester, pas les deux")
        return self


class SuggestionAccept(BaseModel):
    """Acceptation d'une suggestion : proposition éventuellement modifiée, portée choisie par l'administrateur."""

    decision: Literal["ponctuelle", "permanente"]
    activate: bool = False  # permanente seulement : « Activer dès maintenant », jamais implicite
    rule: RuleIn


class SuggestionRefuse(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class SuggestionPreview(BaseModel):
    rule: RuleIn | None = None  # proposition modifiée ; sinon la proposition d'origine
