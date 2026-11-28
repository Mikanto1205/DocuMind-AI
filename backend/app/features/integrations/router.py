import datetime as dt
import logging
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.deps import get_current_user, get_owned, require_roles
from app.core.orm import utcnow
from app.core.outbound import UnsafeUrl, check_url
from app.core.tenant_context import require_tenant
from app.features.audit.service import log_action
from app.features.documents.models import Document
from app.features.integrations import connection as connection_service
from app.features.integrations import delivery as delivery_service
from app.features.integrations import erp_schemas, spreadsheet
from app.features.integrations import errors as transmission_errors
from app.features.integrations import mapping as mapping_service
from app.features.integrations import templates as templates_service
from app.features.integrations import transform as tf
from app.features.integrations.export import build_payload
from app.features.integrations.models import ErpTemplate, Integration, IntegrationDelivery
from app.features.integrations.schemas import (
    ConnectionIn,
    FromTemplateIn,
    IntegrationCreate,
    IntegrationMappingIn,
    IntegrationUpdate,
    MappingIn,
)
from app.features.users.models import User

router = APIRouter(tags=["integrations"])
log = logging.getLogger("documind")
PRIVILEGED = ("admin", "superviseur")


def _summary(db: Session, integ: Integration, privileged: bool) -> dict:
    """Intégration vue par l'interface : connexion (sans secret), modèle associé, état du mapping."""
    tpl = integ.template
    rows = delivery_service.rows_of(integ)
    author = db.get(User, integ.mapping_updated_by) if integ.mapping_updated_by else None
    out = {
        "id": str(integ.uuid),
        "name": integ.name,
        "kind": integ.kind,
        "kind_label": erp_schemas.KIND_LABELS.get(integ.kind, integ.kind),
        "erp": delivery_service.erp_of(integ),
        "enabled": integ.enabled,
        "auto_send": integ.auto_send,
        "configured": not connection_service.missing(integ),
        # Types acceptés (choisis + modèle associé), types choisis seuls, type imposé par le modèle
        "doc_types": sorted(delivery_service.allowed_types(integ)),
        "doc_types_own": sorted(set(integ.doc_types or [])),
        "template_doc_type": tpl.doc_type if tpl else None,
        # Types sensibles autorisés explicitement, et types considérés comme sensibles (pour l'interface)
        "sensitive_types": sorted(set(integ.sensitive_types or [])),
        "sensitive_known": sorted(delivery_service.SENSITIVE_TYPES | {"contrat"}),
        "template": {"id": str(tpl.uuid), "name": tpl.name, "version": tpl.version} if tpl else None,
        "template_version": integ.template_version,
        "outdated": bool(tpl and integ.template_version is not None and tpl.version > integ.template_version),
        "mapping_count": sum(1 for r in rows if r["source"]),
        "mapping_updated_at": integ.mapping_updated_at.isoformat() if integ.mapping_updated_at else None,
        "mapping_updated_by": author.full_name if author else None,
        "url": None,
        "mapping": None,
        "connection": None,
    }
    if privileged:
        out["url"], out["mapping"] = integ.url, integ.mapping
        out["connection"] = connection_service.public(integ)
    return out


@router.get("/integrations")
def list_integrations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tid = require_tenant()
    rows = db.query(Integration).filter(Integration.tenant_id == tid).order_by(Integration.id).all()
    return [_summary(db, i, user.role in PRIVILEGED) for i in rows]


@router.post("/integrations", status_code=201)
def create_integration(
    body: IntegrationCreate, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))
):
    """Nouvelle connexion (Odoo, Dolibarr ou JSON), désactivée tant qu'elle n'est pas configurée."""
    tid = require_tenant()
    name = body.name.strip()
    if db.query(Integration.id).filter(Integration.tenant_id == tid, Integration.name == name).first():
        raise HTTPException(status_code=409, detail=f"Une intégration nommée « {name} » existe déjà.")
    integ = Integration(tenant_id=tid, name=name, kind=body.kind, enabled=False, doc_types=[], sensitive_types=[])
    db.add(integ)
    db.flush()
    log_action(db, admin.id, "integration.create", "integration", integ.id, {"nom": name, "type": body.kind})
    db.commit()
    return _summary(db, integ, True)


@router.patch("/integrations/{integ_id}")
def update_integration(
    integ_id: UUID,
    body: IntegrationUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    integ = get_owned(db, Integration, integ_id, "Intégration introuvable")
    if body.url is not None:
        url = body.url.strip()
        if url:
            try:
                url = check_url(url)
            except UnsafeUrl as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        integ.url = url or None
    if body.enabled is not None:
        if body.enabled and connection_service.missing(integ):
            lacking = ", ".join(connection_service.missing(integ))
            raise HTTPException(status_code=400, detail=f"Connexion incomplète ({lacking}) : configurez-la d'abord.")
        integ.enabled = body.enabled
    if body.auto_send is not None:
        integ.auto_send = body.auto_send
    if body.doc_types is not None:
        integ.doc_types = sorted(set(body.doc_types))
    if body.sensitive_types is not None:
        integ.sensitive_types = sorted(set(body.sensitive_types))
    if body.mapping is not None:  # ancien format {cible: source} : repris en lignes, contrôlé comme les autres
        legacy = [{"target": t, "source": s, "type": tf.source_kind(s) or "texte"} for t, s in body.mapping.items()]
        _save_rows(db, integ, admin, legacy, integ.template)
    log_action(
        db,
        admin.id,
        "integration.update",
        "integration",
        integ.id,
        {
            "enabled": integ.enabled,
            "auto_send": integ.auto_send,
            "types": integ.doc_types,
            "sensibles": integ.sensitive_types,
        },
    )
    db.commit()
    db.refresh(integ)
    return _summary(db, integ, True)


@router.put("/integrations/{integ_id}/connection")
def update_connection(
    integ_id: UUID, body: ConnectionIn, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))
):
    """Paramètres de connexion propres à l'intégration. Le secret est chiffré et jamais renvoyé."""
    integ = get_owned(db, Integration, integ_id, "Intégration introuvable")
    if body.name is not None and body.name.strip() != integ.name:
        clash = db.query(Integration.id).filter(
            Integration.tenant_id == integ.tenant_id, Integration.name == body.name.strip(), Integration.id != integ.id
        )
        if clash.first():
            raise HTTPException(status_code=409, detail="Une intégration porte déjà ce nom.")
        integ.name = body.name.strip()
    if body.url is not None:
        url = body.url.strip()
        try:
            url = (
                (connection_service.check_url(url) if integ.kind in connection_service.FIELDS else check_url(url))
                if url
                else ""
            )
        except UnsafeUrl as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if integ.kind in connection_service.FIELDS:
            integ.config = {**(integ.config or {}), "url": url}
        else:
            integ.url = url or None
    if integ.kind == "odoo":
        cfg = dict(integ.config or {})
        if body.database is not None:
            cfg["database"] = body.database.strip()
        if body.login is not None:
            cfg["login"] = body.login.strip()
        integ.config = cfg
    if body.secret and integ.kind in connection_service.FIELDS:
        integ.secret_enc = connection_service.encrypt(body.secret.strip())
    if connection_service.missing(integ):
        integ.enabled = False
    integ.last_test_at, integ.last_test_ok, integ.last_test_error = None, None, None
    log_action(db, admin.id, "integration.connection", "integration", integ.id, {"type": integ.kind})  # sans secret
    db.commit()
    return _summary(db, integ, True)


@router.post("/integrations/{integ_id}/test")
def test_connection(integ_id: UUID, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))):
    integ = get_owned(db, Integration, integ_id, "Intégration introuvable")
    result = connection_service.test(integ)
    if result.get("tested"):
        integ.last_test_at, integ.last_test_ok = utcnow(), result["ok"]
        integ.last_test_error = None if result["ok"] else transmission_errors.scrub(result["message"])
        db.commit()
    return result


def _save_rows(db: Session, integ: Integration, user: User, rows, template) -> list[str]:
    erp = delivery_service.erp_of(integ)
    if template is not None and template.erp != erp:
        raise HTTPException(
            status_code=400,
            detail=f"Le modèle « {template.name} » vise {erp_schemas.ERPS[template.erp]['label']} : incompatible "
            f"avec une intégration {erp_schemas.KIND_LABELS.get(integ.kind, integ.kind)}.",
        )
    rows = tf.normalize_rows(erp, rows)
    errors, warnings = tf.check_rows(erp, rows, tf.known_sources(db, integ.tenant_id))
    if errors:
        raise HTTPException(status_code=400, detail={"message": "Correspondances invalides.", "errors": errors})
    integ.mapping_rows, integ.mapping = rows, tf.legacy_dict(rows)
    integ.mapping_updated_at, integ.mapping_updated_by = utcnow(), user.id
    return warnings


@router.get("/integrations/{integ_id}/mapping")
def get_mapping(integ_id: UUID, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))):
    """Mapping actif, modèle d'origine (et ses lignes, pour comparaison), champs sources disponibles."""
    integ = get_owned(db, Integration, integ_id, "Intégration introuvable")
    tid = integ.tenant_id
    templates_service.ensure_builtin(db, tid)
    erp = delivery_service.erp_of(integ)
    rows = delivery_service.rows_of(integ)
    tpl = integ.template
    doc_type = tpl.doc_type if tpl else "facture"
    errors, warnings = tf.check_rows(erp, rows, tf.known_sources(db, tid)) if rows else ([], [])
    compatible = (
        db.query(ErpTemplate).filter(ErpTemplate.tenant_id == tid, ErpTemplate.erp == erp).order_by(ErpTemplate.name)
    )
    return {
        "integration": _summary(db, integ, True),
        "erp": erp,
        "fields": list(erp_schemas.schema(erp).values()),
        "rows": rows,
        "errors": errors,
        "warnings": warnings,
        # base_rows : modèle tel que copié (référence des adaptations) ; template_rows : version actuelle du modèle
        "base_rows": tf.normalize_rows(erp, integ.template_snapshot)
        if tpl and integ.template_snapshot
        else (tf.normalize_rows(tpl.erp, tpl.rows) if tpl else None),
        "template_rows": tf.normalize_rows(tpl.erp, tpl.rows) if tpl else None,
        "templates": [
            {
                "id": str(t.uuid),
                "name": t.name,
                "version": t.version,
                "doc_type": t.doc_type,
                "rows": tf.normalize_rows(t.erp, t.rows),
            }
            for t in compatible
        ],  # fmt: skip
        "sources": tf.available_sources(db, tid, doc_type),
        "types": [{"id": k, "label": v} for k, v in erp_schemas.TYPES.items()],
    }


@router.put("/integrations/{integ_id}/mapping")
def save_mapping(
    integ_id: UUID,
    body: IntegrationMappingIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    """Enregistre le mapping de l'intégration (adaptations comprises). Le modèle d'origine n'est jamais modifié.
    Sans template_id, le modèle associé est conservé (la version de référence aussi)."""
    integ = get_owned(db, Integration, integ_id, "Intégration introuvable")
    tpl = get_owned(db, ErpTemplate, body.template_id, "Modèle introuvable") if body.template_id else integ.template
    warnings = _save_rows(db, integ, admin, [r.model_dump() for r in body.rows], tpl)
    if tpl is not None and integ.template_id != tpl.id:
        integ.template_id, integ.template_version = tpl.id, tpl.version
        integ.template_snapshot = tf.normalize_rows(tpl.erp, tpl.rows)
    log_action(db, admin.id, "integration.mapping", "integration", integ.id,
               {"modele": tpl.name if tpl else None, "version": integ.template_version,
                "correspondances": len(integ.mapping_rows or [])})  # fmt: skip
    db.commit()
    return {"integration": _summary(db, integ, True), "warnings": warnings}


@router.post("/integrations/{integ_id}/mapping/from-template")
def mapping_from_template(
    integ_id: UUID, body: FromTemplateIn, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))
):
    """Action explicite : remplace le mapping de l'intégration par les lignes actuelles du modèle (associer un
    modèle, ou actualiser après une modification du modèle). Les adaptations précédentes sont remplacées."""
    integ = get_owned(db, Integration, integ_id, "Intégration introuvable")
    tpl = get_owned(db, ErpTemplate, body.template_id, "Modèle introuvable")
    before = delivery_service.rows_of(integ)
    warnings = _save_rows(db, integ, admin, tpl.rows, tpl)
    integ.template_id, integ.template_version = tpl.id, tpl.version
    integ.template_snapshot = tf.normalize_rows(tpl.erp, tpl.rows)
    log_action(db, admin.id, "integration.template", "integration", integ.id,
               {"modele": tpl.name, "version": tpl.version, "remplace": len(before)})  # fmt: skip
    db.commit()
    return {"integration": _summary(db, integ, True), "warnings": warnings}


@router.post("/integrations/{integ_id}/preview/{doc_id}")
def preview_transform(
    integ_id: UUID, doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*PRIVILEGED))
):
    """Teste la transformation d'un document avec le mapping actif, sans rien envoyer."""
    integ = get_owned(db, Integration, integ_id, "Intégration introuvable")
    doc = get_owned(db, Document, doc_id, "Document introuvable")
    return delivery_service.preview(doc, integ)


@router.post("/integrations/{integ_id}/suggest-mapping")
def suggest_mapping(
    integ_id: UUID, body: MappingIn, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))
):
    integ = get_owned(db, Integration, integ_id, "Intégration introuvable")
    targets = [t.strip() for t in (body.targets or []) if t.strip()] or mapping_service.PRESETS.get(integ.kind, [])
    if not targets:
        raise HTTPException(status_code=400, detail="Indiquez les champs cibles.")
    from app.features.integrations import ml_mapping as ml_mapping_service

    return {"sources": mapping_service.SOURCES, "mapping": ml_mapping_service.suggest(db, targets)}


@router.get("/integrations/deliveries")
def deliveries(
    integration: UUID | None = None,
    status: Literal["ok", "erreur"] | None = None,
    days: int | None = Query(None, ge=1, le=365),
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "superviseur", "auditeur")),
):
    """Historique des envois : résumé par système cible et liste filtrable (système, réussis/échoués, période),
    paginée côté serveur (limit/offset). `total` = nombre d'envois correspondant aux filtres ; `counts` = compteurs
    Tous / Réussis / Échecs pour le système et la période choisis (indépendants du filtre de résultat)."""
    tid = require_tenant()
    scope = [IntegrationDelivery.tenant_id == tid]
    if days:  # s'applique aussi aux compteurs par système, pour qu'ils correspondent à la liste
        scope.append(IntegrationDelivery.created_at >= utcnow() - dt.timedelta(days=days))
    rows = (
        db.query(
            IntegrationDelivery.integration_id,
            func.count(IntegrationDelivery.id),
            func.count(IntegrationDelivery.id).filter(IntegrationDelivery.ok.is_(False)),
            func.max(IntegrationDelivery.created_at),
        )
        .filter(*scope)
        .group_by(IntegrationDelivery.integration_id)
        .all()
    )
    stats = {i: (total, errors, last) for i, total, errors, last in rows}
    systems = []
    for integ in db.query(Integration).filter(Integration.tenant_id == tid).order_by(Integration.id):
        total, errors, last = stats.get(integ.id, (0, 0, None))
        systems.append(
            {
                "id": str(integ.uuid),
                "name": integ.name,
                "kind": integ.kind,
                "total": total,
                "errors": errors,
                "last_at": last.isoformat() if last else None,
            }
        )

    q = (
        db.query(IntegrationDelivery)
        .filter(*scope)
        .options(
            selectinload(IntegrationDelivery.integration),
            selectinload(IntegrationDelivery.document),
            selectinload(IntegrationDelivery.user),
        )
    )
    if integration:
        integ = get_owned(db, Integration, integration, "Intégration introuvable")
        q = q.filter(IntegrationDelivery.integration_id == integ.id)
    ok_n, err_n = (
        q.with_entities(
            func.count(IntegrationDelivery.id).filter(IntegrationDelivery.ok.is_(True)),
            func.count(IntegrationDelivery.id).filter(IntegrationDelivery.ok.is_(False)),
        )
        .order_by(None)
        .one()
    )
    counts = {"all": ok_n + err_n, "ok": ok_n, "erreur": err_n}
    if status:
        q = q.filter(IntegrationDelivery.ok.is_(status == "ok"))
    total = counts[status] if status else counts["all"]
    items = [
        {
            "id": str(d.uuid),
            "integration": {"id": str(d.integration.uuid), "name": d.integration.name},
            "document": {
                "id": str(d.document.uuid),
                "filename": d.document.filename,
                "doc_type": d.document.doc_type,
                "doc_type_label": d.document.doc_type_label,
                "status": d.document.status,
            },
            "auto": d.auto,
            "ok": d.ok,
            "resend": bool(d.resend),
            "erp_id": d.erp_id,
            # Message compréhensible pour tous ; détail technique réservé aux administrateurs (diagnostic)
            "erreur": None if d.ok else transmission_errors.describe(d.error),
            "error": None if d.ok or user.role != "admin" else transmission_errors.scrub(d.error or "non enregistré"),
            "user_name": d.user.full_name if d.user else None,
            "created_at": d.created_at.isoformat(),
        }
        # Tri stable (date puis id) : une page ne répète ni ne saute aucun envoi
        for d in q.order_by(IntegrationDelivery.created_at.desc(), IntegrationDelivery.id.desc())
        .offset(offset)
        .limit(limit)
    ]
    return {"systems": systems, "items": items, "total": total, "counts": counts}


@router.post("/integrations/{integ_id}/send/{doc_id}")
def send(
    integ_id: UUID,
    doc_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("superviseur", "admin")),
    force: bool = Query(False, description="Renvoi volontaire d'un document déjà transmis (après confirmation)"),
):
    integ = get_owned(db, Integration, integ_id, "Intégration introuvable")
    doc = get_owned(db, Document, doc_id, "Document introuvable")
    if not integ.enabled:
        raise HTTPException(status_code=400, detail="Intégration désactivée.")
    if doc.status not in ("valide", "integre"):
        raise HTTPException(status_code=409, detail="Seuls les documents validés peuvent être envoyés")
    try:
        return delivery_service.deliver(db, integ, doc, user.id, force=force)
    except delivery_service.DeliveryFailed as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


@router.get("/export")
def export(
    format: str = Query("csv", pattern="^(csv|xlsx|json)$"),
    include_all: bool = False,
    status: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("superviseur", "admin", "auditeur")),
):
    tid = require_tenant()
    q = db.query(Document).filter(Document.tenant_id == tid)
    if status:
        q = q.filter(Document.status == status)
    elif not include_all:
        q = q.filter(Document.status.in_(["valide", "integre"]))
    docs = q.order_by(Document.validated_at.desc().nulls_last(), Document.id.desc()).all()
    log_action(db, user.id, "export", "document", None, {"format": format, "lignes": len(docs)})
    db.commit()
    if format == "json":
        return JSONResponse(
            [build_payload(d) for d in docs],
            headers={"Content-Disposition": "attachment; filename=documind_export.json"},
        )
    if format == "xlsx":
        return Response(
            spreadsheet.to_xlsx(docs),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=documind_export.xlsx"},
        )
    return Response(
        spreadsheet.to_csv(docs),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=documind_export.csv"},
    )
