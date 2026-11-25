"""Harmonisation des champs : propositions à vérifier, règles validées, ajout manuel, détails et traçabilité.

Cycle d'une correspondance (table field_aliases) :
- « proposee » : détectée par le système (noms observés dans les documents), en attente de décision ;
- « validee »  : approuvée ou saisie par un administrateur ; seule appliquée aux prochains traitements ;
- « refusee »  : rejetée ; n'est plus proposée et n'est jamais appliquée ;
- « desactivee » : règle validée mise en pause (réactivable), conservée pour la traçabilité.
Les documents déjà traités ne sont jamais modifiés : une règle s'applique aux traitements suivants."""

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.deps import get_owned
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.audit.models import AuditLog
from app.features.audit.service import log_action
from app.features.documents.models import Document, ExtractionField
from app.features.extraction import aliases as alias_service
from app.features.extraction.models import FieldAlias
from app.features.users.models import User

RULE_STATUSES = ("validee", "desactivee")
HISTORY_LABELS = {
    "quality.alias": "Correspondance validée",
    "quality.alias_reject": "Proposition refusée",
    "quality.alias_update": "Règle modifiée",
    "quality.alias_disable": "Règle désactivée",
    "quality.alias_enable": "Règle réactivée",
}


def _names(db: Session, ids) -> dict[int, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {u.id: u.full_name for u in db.query(User).filter(User.id.in_(ids))}


def _usage(db: Session, tid: int) -> dict[int, int]:
    """Nombre de champs harmonisés par règle (documents traités depuis sa validation)."""
    return dict(
        db.query(ExtractionField.alias_rule_id, func.count(ExtractionField.id))
        .filter(ExtractionField.tenant_id == tid, ExtractionField.alias_rule_id.isnot(None))
        .group_by(ExtractionField.alias_rule_id)
        .all()
    )


def _out(a: FieldAlias, names: dict[int, str], usage: dict[int, int] | None = None) -> dict:
    return {
        "id": str(a.uuid),
        "alias": a.alias,
        "canonical": a.canonical,
        "status": a.status,
        "source": a.source,
        "doc_type": a.doc_type,
        "confidence": a.confidence,
        "occurrences": a.occurrences,
        "applies_to": alias_service.applies_to(a.canonical),
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "created_by": names.get(a.created_by) if a.created_by else ("Système" if a.source == "suggestion" else None),
        "decided_at": a.decided_at.isoformat() if a.decided_at else None,
        "decided_by": names.get(a.decided_by),
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
        "note": a.note,
        "applied": (usage or {}).get(a.id, 0),
    }


def overview(db: Session) -> dict:
    tid = require_tenant()
    alias_service.refresh_proposals(db)
    rows = db.query(FieldAlias).filter(FieldAlias.tenant_id == tid).all()
    names = _names(db, [r.created_by for r in rows] + [r.decided_by for r in rows])
    usage = _usage(db, tid)
    proposals = sorted(
        (r for r in rows if r.status == "proposee"), key=lambda r: (-(r.occurrences or 0), -(r.confidence or 0))
    )
    rules = sorted((r for r in rows if r.status in RULE_STATUSES), key=lambda r: (r.status != "validee", r.alias))
    refused = sorted(
        (r for r in rows if r.status == "refusee"), key=lambda r: r.decided_at or r.created_at, reverse=True
    )
    builtin_used = (
        db.query(func.count(ExtractionField.id))
        .filter(ExtractionField.tenant_id == tid, ExtractionField.alias_rule_id == 0)
        .scalar()
    )
    return {
        "proposals": [_out(r, names, usage) for r in proposals],
        "rules": [_out(r, names, usage) for r in rules],
        "refused": [_out(r, names, usage) for r in refused],
        "categories": alias_service.categories(),
        "builtin": {
            "count": len(alias_service.BUILTIN),
            "applied": builtin_used,
            "items": [{"alias": a, "canonical": c} for a, c in sorted(alias_service.BUILTIN.items())],
        },
        "counts": {
            "proposals": len(proposals),
            "validated": sum(r.status == "validee" for r in rules),
            "disabled": sum(r.status == "desactivee" for r in rules),
            "refused": len(refused),
        },
    }


def _check(alias: str, canonical: str) -> None:
    reason = alias_service.conflict_reason(alias, canonical)
    if reason:
        raise HTTPException(status_code=400, detail=reason)


def _row(db: Session, rule_id) -> FieldAlias:
    return get_owned(db, FieldAlias, rule_id, "Correspondance introuvable")


def _done(db: Session, user: User, action: str, row: FieldAlias, details: dict) -> dict:
    log_action(db, user.id, action, "field_alias", row.id, {"alias": row.alias, **details})
    db.commit()
    alias_service.invalidate()
    return _out(row, _names(db, [row.created_by, row.decided_by]), _usage(db, row.tenant_id))


def create(db: Session, user: User, alias: str, canonical: str) -> dict:
    """Ajout manuel : la règle est validée d'emblée. Un nom déjà validé (ou désactivé) n'est pas dupliqué ;
    une proposition ou un refus antérieurs sur ce nom sont remplacés par cette décision explicite."""
    tid = require_tenant()
    alias = alias_service.key(alias)
    _check(alias, canonical)
    row = db.query(FieldAlias).filter(FieldAlias.tenant_id == tid, FieldAlias.alias == alias).first()
    if row and row.status in RULE_STATUSES:
        state = "validée" if row.status == "validee" else "désactivée"
        raise HTTPException(
            status_code=409,
            detail=f"« {alias} » a déjà une règle {state} vers « {row.canonical} » : modifiez-la plutôt "
            "que d'en créer une autre.",
        )
    previous = row.status if row else None
    if row is None:
        row = FieldAlias(tenant_id=tid, alias=alias, created_by=user.id, source="manuel")
        db.add(row)
    row.canonical, row.status, row.decided_by, row.decided_at = canonical, "validee", user.id, utcnow()
    row.source = "manuel"
    db.flush()
    return _done(db, user, "quality.alias", row, {"canonical": canonical, "origine": "manuel", "avant": previous})


def approve(db: Session, user: User, rule_id) -> dict:
    row = _row(db, rule_id)
    if row.status != "proposee":
        raise HTTPException(status_code=409, detail="Cette correspondance n'est plus en attente de décision.")
    _check(row.alias, row.canonical)
    row.status, row.decided_by, row.decided_at = "validee", user.id, utcnow()
    details = {"canonical": row.canonical, "origine": "suggestion", "confiance": row.confidence}
    return _done(db, user, "quality.alias", row, {**details, "occurrences": row.occurrences})


def reject(db: Session, user: User, rule_id, reason: str | None) -> dict:
    row = _row(db, rule_id)
    if row.status != "proposee":
        raise HTTPException(status_code=409, detail="Cette correspondance n'est plus en attente de décision.")
    row.status, row.decided_by, row.decided_at = "refusee", user.id, utcnow()
    row.note = (reason or "").strip() or None
    return _done(db, user, "quality.alias_reject", row, {"canonical": row.canonical, "motif": row.note})


def update(db: Session, user: User, rule_id, canonical: str | None, active: bool | None, note: str | None) -> dict:
    """Modifie le champ standard d'une règle, la désactive ou la réactive. Les documents déjà traités gardent
    leurs champs tels quels : seule la suite des traitements est concernée."""
    row = _row(db, rule_id)
    if row.status not in RULE_STATUSES:
        raise HTTPException(status_code=409, detail="Seule une règle validée ou désactivée peut être modifiée.")
    action, details = "quality.alias_update", {}
    if canonical is not None and canonical != row.canonical:
        _check(row.alias, canonical)
        details = {"avant": row.canonical, "apres": canonical}
        row.canonical = canonical
    if active is not None and active != (row.status == "validee"):
        if active:
            _check(row.alias, row.canonical)
        row.status = "validee" if active else "desactivee"
        action = "quality.alias_enable" if active else "quality.alias_disable"
    if note is not None:
        row.note = note.strip() or None
    if not details and action == "quality.alias_update" and note is None:
        raise HTTPException(status_code=400, detail="Aucune modification.")
    row.updated_at = utcnow()
    return _done(db, user, action, row, {"canonical": row.canonical, **details})


def detail(db: Session, rule_id) -> dict:
    """Détails d'une correspondance : décision, portée, documents harmonisés, documents antérieurs, historique."""
    row = _row(db, rule_id)
    tid = row.tenant_id
    history = (
        db.query(AuditLog)
        .filter(AuditLog.tenant_id == tid, AuditLog.entity == "field_alias", AuditLog.entity_id == row.id)
        .order_by(AuditLog.id.desc())
        .limit(20)
        .all()
    )
    names = _names(db, [row.created_by, row.decided_by] + [h.user_id for h in history])
    docs = (
        db.query(Document.uuid, Document.filename, Document.doc_type, func.max(Document.created_at))
        .join(ExtractionField, ExtractionField.document_id == Document.id)
        .filter(ExtractionField.tenant_id == tid, ExtractionField.alias_rule_id == row.id)
        .group_by(Document.uuid, Document.filename, Document.doc_type)
        .order_by(func.max(Document.created_at).desc())
        .limit(8)
        .all()
    )
    # Documents où le nom alternatif est resté tel quel (traités avant la règle, ou type non concerné)
    raw = (
        db.query(func.count(func.distinct(ExtractionField.document_id)))
        .filter(ExtractionField.tenant_id == tid, ExtractionField.name == row.alias)
        .scalar()
    )
    samples = [
        v
        for (v,) in db.query(ExtractionField.value)
        .filter(
            ExtractionField.tenant_id == tid,
            (ExtractionField.name == row.alias) | (ExtractionField.source_name == row.alias),
            ExtractionField.value.isnot(None),
        )
        .limit(5)
    ]
    return {
        **_out(row, names, _usage(db, tid)),
        "documents": [
            {"id": str(u), "filename": f, "doc_type": t, "processed_at": d.isoformat() if d else None}
            for u, f, t, d in docs
        ],
        "raw_documents": raw,
        "samples": [s[:120] for s in samples if s],
        "history": [
            {
                "action": h.action,
                "label": HISTORY_LABELS.get(h.action, h.action),
                "user": names.get(h.user_id, "Système"),
                "at": h.ts,
                "details": {k: v for k, v in (h.details or {}).items() if k != "alias"},
            }
            for h in history
        ],
    }
