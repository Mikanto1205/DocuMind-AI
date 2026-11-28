from types import SimpleNamespace
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_owned, require_roles
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.audit.service import log_action
from app.features.documents.models import Document
from app.features.rules import manage
from app.features.rules import suggestions as sugg
from app.features.rules.models import BusinessRule, RuleSuggestion
from app.features.rules.schemas import (
    RuleIn,
    RuleTestIn,
    RuleToggle,
    SuggestionAccept,
    SuggestionPreview,
    SuggestionRefuse,
)
from app.features.rules.service import check_rule, describe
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


# ------------------------------------------------------------------ suggestions (analyse automatique)
# Déclarées avant /{rule_id}. Consultation : administrateur et superviseur ; décisions : administrateur seul.
EDITABLE = ("name", "description", "field", "operator", "value", "severity")
STATUS_LABELS = {"en_attente": "En attente", "acceptee": "Acceptée", "refusee": "Refusée"}


def _suggestion_view(db: Session, s: RuleSuggestion, users: dict[int, str]) -> dict:
    doc = db.get(Document, s.document_id) if s.document_id else None
    return {
        "id": s.uuid,
        "name": s.name,
        "description": s.description,
        "doc_type": s.doc_type,
        "field": s.field,
        "operator": s.operator,
        "value": s.value,
        "severity": s.severity,
        "needs_value": s.needs_value,
        "condition": describe(sugg.as_rule(s)) if not s.needs_value or s.value else None,
        "source": s.source,
        "source_label": sugg.SOURCES.get(s.source, s.source),
        "engine": s.engine,
        "reason": s.reason,
        "evidence": s.evidence or [],
        "documents_count": s.documents_count,
        "document": {"id": doc.uuid, "filename": doc.filename, "status": doc.status} if doc else None,
        "status": s.status,
        "status_label": STATUS_LABELS.get(s.status, s.status),
        "decision": s.decision,
        "modified": s.modified,
        "decision_note": s.decision_note,
        "decided_by": users.get(s.decided_by) if s.decided_by else None,
        "decided_at": s.decided_at,
        "created_at": s.created_at,
    }


def _pending(db: Session, suggestion_id: UUID) -> RuleSuggestion:
    s = get_owned(db, RuleSuggestion, suggestion_id, "Suggestion introuvable")
    if s.status != "en_attente":
        raise HTTPException(status_code=409, detail="Cette suggestion a déjà été traitée.")
    return s


@router.get("/suggestions")
def list_suggestions(
    db: DB, user: Reader, status: Annotated[str | None, Query(pattern="^(en_attente|acceptee|refusee)$")] = None
):
    q = db.query(RuleSuggestion).filter(RuleSuggestion.tenant_id == require_tenant())
    if status:
        q = q.filter(RuleSuggestion.status == status)
    rows = q.order_by(RuleSuggestion.created_at.desc(), RuleSuggestion.id.desc()).limit(200).all()
    users = manage._users(db, {r.decided_by for r in rows if r.decided_by})
    return [_suggestion_view(db, r, users) for r in rows]


@router.get("/suggestions/summary")
def suggestions_summary(db: DB, user: Reader):
    pending = db.query(RuleSuggestion).filter_by(tenant_id=require_tenant(), status="en_attente").count()
    return {"pending": pending}


@router.post("/suggestions/{suggestion_id}/preview")
def preview_suggestion(suggestion_id: UUID, body: SuggestionPreview, db: DB, user: Reader):
    """Conséquences, en lecture seule : sur le document d'origine, puis sur les documents à valider du même
    type si la règle devenait permanente et active. Rien n'est enregistré."""
    s = get_owned(db, RuleSuggestion, suggestion_id, "Suggestion introuvable")
    proposal = {k: getattr(body.rule, k) for k in EDITABLE} if body.rule else None
    out = sugg.preview(db, s, proposal)
    rule = sugg.as_rule(s)
    for k, v in (proposal or {}).items():
        setattr(rule, k, v)
    if rule.value is None and s.needs_value:
        out["scope"] = None  # seuil à définir : portée non calculable
    else:
        docs = (
            db.query(Document)
            .filter(
                Document.tenant_id == require_tenant(),
                Document.doc_type == s.doc_type,
                Document.status == "a_valider",
            )
            .limit(500)
            .all()
        )
        flagged = [d for d in docs if check_rule(rule, d.doc_type, {f.name: f.value for f in d.fields})["issue"]]
        out["scope"] = {"checked": len(docs), "flagged": len(flagged)}
    db.rollback()  # garantie : un aperçu n'écrit jamais rien
    return out


@router.post("/suggestions/{suggestion_id}/accept")
def accept_suggestion(suggestion_id: UUID, body: SuggestionAccept, db: DB, admin: Admin):
    """Acceptation explicite. « ponctuelle » : contrôlée sur le seul document d'origine ; « permanente » : règle
    créée INACTIVE, sauf si l'administrateur coche « Activer dès maintenant »."""
    from app.features.anomalies.service import refresh_anomalies

    s = _pending(db, suggestion_id)
    data = body.rule.model_dump()
    data["doc_type"] = s.doc_type  # la suggestion porte sur ce type de document
    modified = any(data[k] != getattr(s, k) for k in EDITABLE)
    doc = db.get(Document, s.document_id) if s.document_id else None
    if body.decision == "ponctuelle" and doc is None:
        raise HTTPException(
            status_code=409, detail="Le document d'origine n'existe plus : choisissez une règle permanente."
        )
    for k in EDITABLE:
        setattr(s, k, data[k])
    s.status, s.decision, s.modified = "acceptee", body.decision, modified
    s.decided_by, s.decided_at = admin.id, utcnow()
    details = {"name": s.name, "decision": body.decision, "modifiee": modified}
    rule = None
    if body.decision == "ponctuelle":
        db.flush()
        refresh_anomalies(db, doc, cascade=False)  # la règle s'applique à ce seul document (punctual_rules)
        issue = check_rule(sugg.as_rule(s), doc.doc_type, {f.name: f.value for f in doc.fields})["issue"]
        details["resultat"] = "anomalie signalée" if issue else "règle respectée, aucune anomalie"
        details["document"] = doc.id
    else:
        fields = {k: v for k, v in data.items() if k != "active"}
        rule = BusinessRule(tenant_id=s.tenant_id, **fields, active=body.activate, origin="suggestion",
                            suggestion_id=s.id, updated_by=admin.id)  # fmt: skip
        db.add(rule)
        db.flush()
        s.rule_id = rule.id
        _audit(db, admin, "rule.create", rule, {"origine": "suggestion", "active": body.activate})
        details["active"] = body.activate
    log_action(db, admin.id, "rule_suggestion.accept", "rule_suggestion", s.id, details)
    db.commit()
    return {
        "suggestion": _suggestion_view(db, s, {admin.id: admin.full_name}),
        "rule": _one(db, rule) if rule is not None else None,
    }


@router.post("/suggestions/{suggestion_id}/refuse")
def refuse_suggestion(suggestion_id: UUID, body: SuggestionRefuse, db: DB, admin: Admin):
    """Refus mémorisé : la même règle ne sera plus proposée. Rien n'est appliqué."""
    s = _pending(db, suggestion_id)
    s.status, s.decided_by, s.decided_at = "refusee", admin.id, utcnow()
    s.decision_note = (body.reason or "").strip() or None
    log_action(db, admin.id, "rule_suggestion.refuse", "rule_suggestion", s.id, {"name": s.name})
    db.commit()
    return _suggestion_view(db, s, {admin.id: admin.full_name})


@router.get("/{rule_id}")
def rule_detail(rule_id: UUID, db: DB, user: Reader):
    rule = get_owned(db, BusinessRule, rule_id, "Règle introuvable")
    return {**_one(db, rule), "applications": manage.applications(db, rule), "history": manage.history(db, 20, rule)}


# ------------------------------------------------------------------ écriture (administrateurs)


@router.post("", status_code=201)
def create_rule(body: RuleIn, db: DB, admin: Admin):
    rule = BusinessRule(tenant_id=require_tenant(), **body.model_dump(), origin="manuelle", updated_by=admin.id)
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
