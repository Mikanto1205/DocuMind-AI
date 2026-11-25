"""Modèles ERP : source unique des correspondances réutilisables (page « Qualité & conformité › Modèles ERP »).

- Les modèles fournis (Odoo, Dolibarr, JSON générique) sont créés pour chaque organisation au premier accès ;
  modifiables, et réinitialisables à leurs valeurs d'origine.
- Chaque modification des lignes incrémente la version : les intégrations qui en dérivent voient qu'une
  actualisation est disponible, sans que leur mapping (et leurs adaptations) soit modifié.
- Un modèle n'est enregistré que s'il est valide (champs obligatoires du connecteur, sources existantes…)."""

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import get_owned
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.audit.service import log_action
from app.features.extraction import aliases as alias_service
from app.features.integrations import erp_schemas
from app.features.integrations import transform as tf
from app.features.integrations.models import ErpTemplate, Integration
from app.features.users.models import User


def ensure_builtin(db: Session, tid: int) -> None:
    have = {k for (k,) in db.query(ErpTemplate.builtin_key).filter(ErpTemplate.tenant_id == tid)}
    added = False
    for key, spec in erp_schemas.BUILTIN.items():
        if key in have:
            continue
        name = spec["name"]
        if db.query(ErpTemplate.id).filter(ErpTemplate.tenant_id == tid, ErpTemplate.name == name).first():
            name = f"{name} (fourni)"
        db.add(
            ErpTemplate(
                tenant_id=tid, name=name, erp=spec["erp"], doc_type=spec["doc_type"],
                description=spec["description"], rows=spec["rows"](), builtin_key=key,
            )
        )  # fmt: skip
        added = True
    if added:
        db.commit()


def _names(db: Session, ids) -> dict[int, str]:
    ids = {i for i in ids if i}
    return {u.id: u.full_name for u in db.query(User).filter(User.id.in_(ids))} if ids else {}


def out(t: ErpTemplate, usage: dict[int, list[dict]], names: dict[int, str], sources: set[str]) -> dict:
    errors, warnings = tf.check_rows(t.erp, tf.normalize_rows(t.erp, t.rows), sources)
    used = usage.get(t.id, [])
    return {
        "id": str(t.uuid),
        "name": t.name,
        "erp": t.erp,
        "erp_label": erp_schemas.ERPS.get(t.erp, {}).get("label", t.erp),
        "object": erp_schemas.ERPS.get(t.erp, {}).get("object"),
        "doc_type": t.doc_type,
        "description": t.description,
        "rows": tf.normalize_rows(t.erp, t.rows),
        "version": t.version,
        "builtin": bool(t.builtin_key),
        "modified": bool(t.builtin_key) and tf.normalize_rows(t.erp, t.rows) != _builtin_rows(t.builtin_key),
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        "updated_by": names.get(t.updated_by),
        "errors": errors,
        "warnings": warnings,
        "integrations": used,
    }


def _builtin_rows(key: str) -> list[dict]:
    spec = erp_schemas.BUILTIN.get(key)
    return tf.normalize_rows(spec["erp"], spec["rows"]()) if spec else []


def _usage(db: Session, tid: int) -> dict[int, list[dict]]:
    usage: dict[int, list[dict]] = {}
    for i in db.query(Integration).filter(Integration.tenant_id == tid, Integration.template_id.isnot(None)):
        usage.setdefault(i.template_id, []).append({"id": str(i.uuid), "name": i.name, "version": i.template_version})
    return usage


def overview(db: Session) -> dict:
    tid = require_tenant()
    ensure_builtin(db, tid)
    rows = db.query(ErpTemplate).filter(ErpTemplate.tenant_id == tid).order_by(ErpTemplate.erp, ErpTemplate.name)
    rows = rows.all()
    usage, names, sources = _usage(db, tid), _names(db, [t.updated_by for t in rows]), tf.known_sources(db, tid)
    return {
        "templates": [out(t, usage, names, sources) for t in rows],
        "erps": [
            {"id": k, "label": v["label"], "object": v["object"], "fields": list(erp_schemas.schema(k).values())}
            for k, v in erp_schemas.ERPS.items()
        ],
        "types": [{"id": k, "label": v} for k, v in erp_schemas.TYPES.items()],
        "doc_types": sorted(alias_service.CANON),
        "sources": {t: tf.available_sources(db, tid, t) for t in sorted(alias_service.CANON)},
    }


def _validated(db: Session, tid: int, erp: str, rows) -> list[dict]:
    rows = tf.normalize_rows(erp, rows)
    errors, _ = tf.check_rows(erp, rows, tf.known_sources(db, tid))
    if errors:
        raise HTTPException(status_code=400, detail={"message": "Correspondances invalides.", "errors": errors})
    return rows


def _detail(db: Session, t: ErpTemplate) -> dict:
    tid = t.tenant_id
    return out(t, _usage(db, tid), _names(db, [t.updated_by]), tf.known_sources(db, tid))


def get(db: Session, template_id) -> dict:
    return _detail(db, get_owned(db, ErpTemplate, template_id, "Modèle introuvable"))


def create(db: Session, user: User, body) -> dict:
    tid = require_tenant()
    if body.erp not in erp_schemas.ERPS:
        raise HTTPException(status_code=400, detail="Système ERP inconnu.")
    if body.doc_type not in alias_service.CANON:
        raise HTTPException(status_code=400, detail="Type de document inconnu.")
    rows = body.rows
    if rows is None and body.copy_from:
        src = get_owned(db, ErpTemplate, body.copy_from, "Modèle à copier introuvable")
        if src.erp != body.erp:
            raise HTTPException(status_code=400, detail="Le modèle copié doit viser le même système ERP.")
        rows = src.rows
    if rows is None:
        sch = erp_schemas.schema(body.erp)
        rows = [{**spec, "source": None} for spec in sch.values()] if sch else []
    rows = tf.normalize_rows(body.erp, rows)
    # Un modèle vide (nouveau) peut être créé pour être complété ; il ne sera utilisable qu'une fois valide
    if any(r["source"] for r in rows):
        rows = _validated(db, tid, body.erp, rows)
    t = ErpTemplate(
        tenant_id=tid, name=body.name.strip(), erp=body.erp, doc_type=body.doc_type,
        description=(body.description or "").strip() or None, rows=rows, created_by=user.id, updated_by=user.id,
    )  # fmt: skip
    db.add(t)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Un modèle nommé « {body.name.strip()} » existe déjà.") from None
    log_action(db, user.id, "erp_template.create", "erp_template", t.id, {"nom": t.name, "erp": t.erp})
    db.commit()
    return _detail(db, t)


def update(db: Session, user: User, template_id, body) -> dict:
    t = get_owned(db, ErpTemplate, template_id, "Modèle introuvable")
    changes: dict = {}
    if body.name is not None and body.name.strip() != t.name:
        clash = db.query(ErpTemplate.id).filter(
            ErpTemplate.tenant_id == t.tenant_id, ErpTemplate.name == body.name.strip(), ErpTemplate.id != t.id
        )
        if clash.first():
            raise HTTPException(status_code=409, detail=f"Un modèle nommé « {body.name.strip()} » existe déjà.")
        changes["nom"] = {"avant": t.name, "apres": body.name.strip()}
        t.name = body.name.strip()
    if body.description is not None:
        t.description = body.description.strip() or None
    if body.rows is not None:
        rows = _validated(db, t.tenant_id, t.erp, body.rows)
        if rows != tf.normalize_rows(t.erp, t.rows):
            changes["correspondances"] = len(rows)
            t.rows, t.version = rows, t.version + 1
    if not changes and body.description is None:
        raise HTTPException(status_code=400, detail="Aucune modification.")
    t.updated_by, t.updated_at = user.id, utcnow()
    log_action(db, user.id, "erp_template.update", "erp_template", t.id, {"version": t.version, **changes})
    db.commit()
    return _detail(db, t)


def reset(db: Session, user: User, template_id) -> dict:
    t = get_owned(db, ErpTemplate, template_id, "Modèle introuvable")
    if not t.builtin_key:
        raise HTTPException(status_code=400, detail="Seul un modèle fourni peut être réinitialisé.")
    rows = _builtin_rows(t.builtin_key)
    if rows != tf.normalize_rows(t.erp, t.rows):
        t.rows, t.version = rows, t.version + 1
    t.description = erp_schemas.BUILTIN[t.builtin_key]["description"]
    t.updated_by, t.updated_at = user.id, utcnow()
    log_action(db, user.id, "erp_template.reset", "erp_template", t.id, {"version": t.version})
    db.commit()
    return _detail(db, t)


def delete(db: Session, user: User, template_id) -> None:
    t = get_owned(db, ErpTemplate, template_id, "Modèle introuvable")
    if t.builtin_key:
        raise HTTPException(status_code=400, detail="Un modèle fourni ne peut pas être supprimé (réinitialisable).")
    used = db.query(func.count(Integration.id)).filter(Integration.template_id == t.id).scalar()
    if used:
        raise HTTPException(
            status_code=409,
            detail=f"Ce modèle est utilisé par {used} intégration(s) : associez-leur un autre modèle d'abord.",
        )
    log_action(db, user.id, "erp_template.delete", "erp_template", t.id, {"nom": t.name})
    db.delete(t)
    db.commit()
