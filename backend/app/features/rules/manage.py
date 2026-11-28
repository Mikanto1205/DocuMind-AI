"""Gestion des règles métier : présentation (statut, diagnostic), champs proposés, historique, simulation.

Le contrôle lui-même reste dans rules/service (check_rule, utilisé aussi par le traitement des documents).
"""

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.tenant_context import require_tenant
from app.features.documents.models import Document, ExtractionField
from app.features.rules.models import BusinessRule
from app.features.rules.service import OPERATORS_BY_KIND, REQUIRED, check_rule, describe, diagnose, field_kind
from app.features.users.models import User

HISTORY_ACTIONS = {
    "rule.create": "Règle créée",
    "rule.update": "Règle modifiée",
    "rule.toggle": "Règle activée ou désactivée",
    "rule.duplicate": "Règle dupliquée",
    "rule.delete": "Règle supprimée",
    "rule_suggestion.accept": "Suggestion acceptée",
    "rule_suggestion.refuse": "Suggestion refusée",
}
DECISIONS = {"ponctuelle": "appliquée à ce document seulement", "permanente": "enregistrée comme règle"}


def known_fields(db: Session, tid: int) -> dict[str, set[str]]:
    """Champs connus par type : champs obligatoires du moteur + champs réellement extraits dans ce tenant."""
    out: dict[str, set[str]] = {t: set(f) for t, f in REQUIRED.items()}
    rows = (
        db.query(Document.doc_type, ExtractionField.name)
        .join(ExtractionField, ExtractionField.document_id == Document.id)
        .filter(Document.tenant_id == tid, ExtractionField.tenant_id == tid)
        .distinct()
        .all()
    )
    for doc_type, name in rows:
        out.setdefault(doc_type, set()).add(name)
    return out


def fields_catalog(db: Session) -> dict:
    """Champs proposés dans le formulaire (avec leur nature) et opérateurs compatibles par nature."""
    fields: dict[str, set[str]] = {}
    for doc_type, names in known_fields(db, require_tenant()).items():
        for n in names:
            fields.setdefault(n, set()).add(doc_type)
    return {
        "fields": [
            {"name": n, "kind": field_kind(n), "doc_types": sorted(types)} for n, types in sorted(fields.items())
        ],
        "operators": OPERATORS_BY_KIND,
    }


def _users(db: Session, ids: set[int]) -> dict[int, str]:
    ids = {i for i in ids if i}
    return dict(db.query(User.id, User.full_name).filter(User.id.in_(ids)).all()) if ids else {}


def serialize(rules: list[BusinessRule], db: Session) -> list[dict]:
    """Règles avec leur condition lisible, leur diagnostic et leur statut (active, desactivee, erreur)."""
    problems = diagnose(rules, known_fields(db, require_tenant()))
    names = _users(db, {r.updated_by for r in rules if r.updated_by})
    out = []
    for r in rules:
        issues = problems.get(r.id, [])
        error = any(p["niveau"] == "erreur" for p in issues)
        out.append(
            {
                "id": r.uuid,
                "name": r.name,
                "description": r.description,
                "category": r.category,
                "doc_type": r.doc_type,
                "field": r.field,
                "field_kind": field_kind(r.field),
                "operator": r.operator,
                "value": r.value,
                "severity": r.severity,
                "active": r.active,
                "origin": r.origin or "manuelle",
                "status": "erreur" if error else ("active" if r.active else "desactivee"),
                "condition": describe(r),
                "problems": issues,
                "created_at": r.created_at,
                "updated_at": r.updated_at,
                "updated_by": names.get(r.updated_by),
            }
        )
    return out


def applications(db: Session, rule: BusinessRule) -> dict:
    """Résultats d'application conservés : anomalies levées par la règle. Elles ne gardent pas l'identifiant
    de la règle, seulement son nom dans le message : une règle renommée perd le lien avec ses anomalies passées."""
    from app.features.anomalies.models import Anomaly

    q = db.query(Anomaly).filter(Anomaly.tenant_id == rule.tenant_id, Anomaly.message.like(f"Règle « {rule.name} »%"))
    total = q.count()
    open_ = q.filter(Anomaly.resolved.is_(False)).count()
    last = q.with_entities(func.max(Anomaly.created_at)).scalar()
    docs = q.with_entities(func.count(func.distinct(Anomaly.document_id))).scalar() or 0
    return {"anomalies": total, "ouvertes": open_, "documents": docs, "derniere": last}


def history(db: Session, limit: int, rule: BusinessRule | None = None) -> list[dict]:
    """Événements réels du journal d'audit sur les règles (création, modification, (dés)activation, suppression)."""
    from app.features.audit.models import AuditLog

    tid = require_tenant()
    q = db.query(AuditLog).filter(AuditLog.tenant_id == tid, AuditLog.action.in_(HISTORY_ACTIONS))
    if rule is not None:
        q = q.filter(AuditLog.entity == "rule", AuditLog.entity_id == rule.id)
    rows = q.order_by(AuditLog.id.desc()).limit(limit).all()
    users = _users(db, {r.user_id for r in rows if r.user_id})
    current = dict(
        db.query(BusinessRule.id, BusinessRule.name)
        .filter(BusinessRule.tenant_id == tid, BusinessRule.id.in_({r.entity_id for r in rows if r.entity_id}))
        .all()
    )
    out = []
    for r in rows:
        details = r.details or {}
        label = HISTORY_ACTIONS[r.action]
        if r.action == "rule.toggle" and "active" in details:
            label = "Règle activée" if details["active"] else "Règle désactivée"
        if r.action == "rule_suggestion.accept":
            label = f"Suggestion acceptée, {DECISIONS.get(details.get('decision'), 'décision inconnue')}"
            if details.get("modifiee"):
                label += ", après modification"
            if details.get("resultat"):
                label += f" — {details['resultat']}"
        out.append(
            {
                "action": r.action,
                "label": label,
                # Nom au moment de l'action s'il a été journalisé, sinon nom actuel ; une règle supprimée sans nom
                # journalisé reste anonyme plutôt que d'en inventer un
                "rule": details.get("name")
                or (current.get(r.entity_id) if r.entity == "rule" else None)
                or "Règle supprimée",
                "changes": details.get("modifie"),
                "user": users.get(r.user_id) if r.user_id else "Système",
                "at": r.ts,
            }
        )
    return out


def simulate(rule, doc: Document) -> dict:
    """Simulation en lecture seule : la règle (même inactive) est appliquée aux valeurs actuelles du document.
    Rien n'est écrit : ni anomalie, ni statut, ni champ."""
    values = {f.name: f.value for f in doc.fields}
    result = check_rule(rule, doc.doc_type, values)
    issue = result.pop("issue")
    return {
        **result,
        "rule": rule.name,
        "document": {"id": doc.uuid, "filename": doc.filename, "doc_type": doc.doc_type, "status": doc.status},
        "anomaly": None if issue is None else {"kind": issue[0], "severity": issue[1], "message": issue[2]},
    }
