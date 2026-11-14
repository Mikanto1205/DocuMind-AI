from types import SimpleNamespace
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_owned, require_roles
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.audit.service import log_action
from app.features.documents.models import Document
from app.features.rules import manage
from app.features.rules.models import BusinessRule
from app.features.rules.schemas import RuleIn, RuleTestIn, RuleToggle
from app.features.users.models import User

router = APIRouter(prefix="/rules", tags=["rules"])
DB = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(require_roles("admin", "superviseur"))]
Admin = Annotated[User, Depends(require_roles("admin"))]


def _rules(db: Session) -> list[BusinessRule]:
    return db.query(BusinessRule).filter(BusinessRule.tenant_id == require_tenant()).order_by(BusinessRule.id).all()


def _one(db: Session, rule: BusinessRule) -> dict:
    """Une règle présentée avec le diagnostic calculé sur l'ensemble des règles (conflits, doublons)."""
    return next(r for r in manage.serialize(_rules(db), db) if r["id"] == rule.uuid)


def _audit(db: Session, user: User, action: str, rule: BusinessRule, extra: dict | None = None) -> None:
    log_action(db, user.id, action, "rule", rule.id, {"name": rule.name, **(extra or {})})


# ------------------------------------------------------------------ lecture


@router.get("")
def list_rules(db: DB, user: Reader):
    """Toutes les règles du tenant, avec statut et diagnostic (le tableau filtre et pagine côté écran)."""
    return manage.serialize(_rules(db), db)


@router.get("/fields")
def rule_fields(db: DB, user: Reader):
    return manage.fields_catalog(db)


@router.get("/history")
def rules_history(db: DB, user: Reader, limit: Annotated[int, Query(ge=1, le=500)] = 20):
    return manage.history(db, limit)


@router.get("/{rule_id}")
def rule_detail(rule_id: UUID, db: DB, user: Reader):
    rule = get_owned(db, BusinessRule, rule_id, "Règle introuvable")
    return {**_one(db, rule), "applications": manage.applications(db, rule), "history": manage.history(db, 20, rule)}


# ------------------------------------------------------------------ écriture (administrateurs)


@router.post("", status_code=201)
def create_rule(body: RuleIn, db: DB, admin: Admin):
    rule = BusinessRule(tenant_id=require_tenant(), **body.model_dump(), updated_by=admin.id)
    db.add(rule)
    db.flush()
    _audit(db, admin, "rule.create", rule)
    db.commit()
    return _one(db, rule)


@router.put("/{rule_id}")
def update_rule(rule_id: UUID, body: RuleIn, db: DB, admin: Admin):
    rule = get_owned(db, BusinessRule, rule_id, "Règle introuvable")
    data = body.model_dump()
    changed = sorted(k for k, v in data.items() if getattr(rule, k) != v)
    for k, v in data.items():
        setattr(rule, k, v)
    if changed:
        rule.updated_at, rule.updated_by = utcnow(), admin.id
        _audit(db, admin, "rule.update", rule, {"modifie": changed})
    db.commit()
    return _one(db, rule)


@router.patch("/{rule_id}")
def toggle_rule(rule_id: UUID, body: RuleToggle, db: DB, admin: Admin):
    rule = get_owned(db, BusinessRule, rule_id, "Règle introuvable")
    if rule.active != body.active:
        rule.active = body.active
        rule.updated_at, rule.updated_by = utcnow(), admin.id
        _audit(db, admin, "rule.toggle", rule, {"active": body.active})
    db.commit()
    return _one(db, rule)


@router.post("/{rule_id}/duplicate", status_code=201)
def duplicate_rule(rule_id: UUID, db: DB, admin: Admin):
    """Copie indépendante, créée désactivée : elle ne s'applique pas en double tant qu'on ne l'a pas modifiée."""
    src = get_owned(db, BusinessRule, rule_id, "Règle introuvable")
    copy = BusinessRule(
        tenant_id=src.tenant_id,
        name=f"{src.name[:140]} (copie)",
        description=src.description,
        category=src.category,
        doc_type=src.doc_type,
        field=src.field,
        operator=src.operator,
        value=src.value,
        severity=src.severity,
        active=False,
        updated_by=admin.id,
    )
    db.add(copy)
    db.flush()
    _audit(db, admin, "rule.duplicate", copy, {"source": src.name})
    db.commit()
    return _one(db, copy)


@router.delete("/{rule_id}", status_code=204)
def delete_rule(rule_id: UUID, db: DB, admin: Admin):
    """Supprime la règle ; les anomalies déjà levées sur des documents restent (historique de validation)."""
    rule = get_owned(db, BusinessRule, rule_id, "Règle introuvable")
    _audit(db, admin, "rule.delete", rule)
    db.delete(rule)
    db.commit()


# ------------------------------------------------------------------ simulation


@router.post("/test")
def test_rule(body: RuleTestIn, db: DB, user: Reader):
    """Applique une règle (enregistrée ou en cours de saisie) à un document existant, en lecture seule :
    aucune anomalie créée, aucun statut ni champ modifié, rien n'est enregistré."""
    doc = get_owned(db, Document, body.document_id, "Document introuvable")
    if body.rule_id is not None:
        rule = get_owned(db, BusinessRule, body.rule_id, "Règle introuvable")
    else:
        rule = SimpleNamespace(**body.rule.model_dump())  # règle saisie, non enregistrée : objet en mémoire
    result = manage.simulate(rule, doc)
    db.rollback()  # garantie supplémentaire : rien ne peut être écrit par une simulation
    return result
