import datetime as dt
import logging
from typing import Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.deps import get_current_user, get_owned, require_roles
from app.core.orm import utcnow
from app.core.outbound import UnsafeUrl, check_url, post_json
from app.core.tenant_context import require_tenant
from app.features.audit.service import log_action
from app.features.documents.models import Document, ValidationEvent
from app.features.integrations import errors as transmission_errors
from app.features.integrations import mapping as mapping_service
from app.features.integrations import spreadsheet
from app.features.integrations.dolibarr import DolibarrError
from app.features.integrations.dolibarr import send_invoice as dolibarr_send
from app.features.integrations.export import build_payload
from app.features.integrations.models import Integration, IntegrationDelivery
from app.features.integrations.odoo import OdooError
from app.features.integrations.odoo import send_invoice as odoo_send
from app.features.integrations.schemas import IntegrationOut, IntegrationUpdate, MappingIn
from app.features.users.models import User

router = APIRouter(tags=["integrations"])
log = logging.getLogger("documind")
PRIVILEGED = ("admin", "superviseur")


@router.get("/integrations", response_model=list[IntegrationOut])
def list_integrations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tid = require_tenant()
    out = []
    for i in db.query(Integration).filter(Integration.tenant_id == tid).order_by(Integration.id).all():
        item = IntegrationOut.model_validate(i)
        if user.role not in PRIVILEGED:
            item.url, item.mapping = None, None
        out.append(item)
    return out


@router.patch("/integrations/{integ_id}", response_model=IntegrationOut)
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
        integ.enabled = body.enabled
    if body.auto_send is not None:
        integ.auto_send = body.auto_send
    if body.mapping is not None:
        integ.mapping = {t: s for t, s in body.mapping.items() if s} or None
    log_action(
        db,
        admin.id,
        "integration.update",
        "integration",
        integ.id,
        {"enabled": integ.enabled, "auto_send": integ.auto_send},
    )
    db.commit()
    db.refresh(integ)
    return integ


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
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "superviseur", "auditeur")),
):
    """Historique des envois : résumé par système cible et liste filtrable (système, réussis/échoués, période)."""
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
    if status:
        q = q.filter(IntegrationDelivery.ok.is_(status == "ok"))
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
            # Message compréhensible pour tous ; détail technique réservé aux administrateurs (diagnostic)
            "erreur": None if d.ok else transmission_errors.describe(d.error),
            "error": None if d.ok or user.role != "admin" else transmission_errors.scrub(d.error or "non enregistré"),
            "user_name": d.user.full_name if d.user else None,
            "created_at": d.created_at.isoformat(),
        }
        for d in q.order_by(IntegrationDelivery.created_at.desc()).limit(limit)
    ]
    return {"systems": systems, "items": items}


@router.post("/integrations/{integ_id}/send/{doc_id}")
def send(
    integ_id: UUID,
    doc_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("superviseur", "admin")),
):
    tid = require_tenant()
    integ = get_owned(db, Integration, integ_id, "Intégration introuvable")
    doc = get_owned(db, Document, doc_id, "Document introuvable")
    if not integ.enabled:
        raise HTTPException(status_code=400, detail="Intégration désactivée.")
    if doc.status not in ("valide", "integre"):
        raise HTTPException(status_code=409, detail="Seuls les documents validés peuvent être envoyés")
    if integ.kind not in ("odoo", "dolibarr") and not integ.url:
        raise HTTPException(status_code=400, detail="Intégration non configurée.")
    payload = build_payload(doc, integ.mapping)
    failure: HTTPException | None = None
    error: str | None = None  # détail technique conservé (sans secret) pour le diagnostic
    try:
        if integ.kind == "odoo":
            result = odoo_send(payload)
        elif integ.kind == "dolibarr":
            result = dolibarr_send(payload)
        else:
            post_json(integ.url, payload)
            result = {"ok": True, "webhook": integ.name}
    except (OdooError, DolibarrError, UnsafeUrl, httpx.HTTPError) as exc:
        error = transmission_errors.technical(exc)
        log.warning("Envoi manuel vers %s en échec : %s", integ.name, error)
        info = transmission_errors.describe(error)
        status = 400 if isinstance(exc, UnsafeUrl) else 502
        failure = HTTPException(status_code=status, detail=f"{info['statut']} : {info['message']}")
    # Chaque tentative, réussie ou non, figure dans l'historique des envois du système cible
    db.add(
        IntegrationDelivery(
            tenant_id=tid,
            integration_id=integ.id,
            document_id=doc.id,
            user_id=user.id,
            auto=False,
            ok=failure is None,
            error=error,
        )
    )
    if failure:
        db.commit()
        raise failure
    doc.status = "integre"
    db.add(
        ValidationEvent(
            tenant_id=tid,
            document_id=doc.id,
            user_id=user.id,
            action="integration",
            details={"cible": integ.name, "result": result},
        )
    )
    log_action(db, user.id, "document.integrate", "document", doc.id, {"cible": integ.name})
    db.commit()
    return result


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
