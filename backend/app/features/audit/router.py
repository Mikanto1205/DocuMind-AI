import csv
import datetime as dt
import io
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_roles
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.audit import labels as action_labels
from app.features.audit.models import AuditLog
from app.features.audit.schemas import AuditOut
from app.features.audit.service import log_action, verify_all
from app.features.integrations.export import spreadsheet_safe
from app.features.users.models import User

router = APIRouter(prefix="/audit", tags=["audit"])
READ = ("admin", "auditeur")


def _like(value: str) -> str:
    return "%" + value.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _scope(db: Session, tid: int, q, category: str | None, date_from, date_to):
    """Filtres communs au tableau et à l'export : type d'action (catégorie) et plage de dates (UTC)."""
    if date_from:  # horodatages ISO en UTC : comparaison lexicale exacte
        q = q.filter(AuditLog.ts >= date_from.isoformat())
    if date_to:
        q = q.filter(AuditLog.ts < (date_to + dt.timedelta(days=1)).isoformat())
    if category:
        if category not in action_labels.CATEGORIES:
            raise HTTPException(status_code=422, detail="Catégorie d'action inconnue.")
        known = [a for (a,) in db.query(AuditLog.action).filter(AuditLog.tenant_id == tid).distinct()]
        q = q.filter(AuditLog.action.in_([a for a in known if action_labels.category(a) == category] or [""]))
    return q


@router.get("")
def list_audit(
    limit: int = Query(200, ge=1, le=1000),
    skip: int = Query(0, ge=0),
    action: str | None = None,
    entity: str | None = None,
    days: int | None = Query(None, ge=1, le=365),
    category: str | None = Query(None, pattern=r"^[a-z]{1,20}$"),
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    view: Literal["complet", "tableau"] = "complet",
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    """« complet » : entrées signées telles qu'enregistrées (liste, compatibilité). « tableau » : ce que l'écran
    affiche, avec le total pour la pagination — {total, items} : date, auteur et son rôle à la date de
    l'événement, action, description, résultat, pseudonyme de l'IP. Tous les filtres sont appliqués ici."""
    tid = require_tenant()
    q = db.query(AuditLog).filter(AuditLog.tenant_id == tid)
    if days:
        q = q.filter(AuditLog.ts >= (utcnow() - dt.timedelta(days=days)).isoformat())
    q = _scope(db, tid, q, category, date_from, date_to)
    if action and action.strip():
        codes = action_labels.matching_actions(action[:60])  # « document validé » comme « document.validate »
        cond = AuditLog.action.ilike(_like(action[:60]), escape="\\")
        q = q.filter(or_(cond, AuditLog.action.in_(codes)) if codes else cond)
    if entity and entity.strip():
        q = q.filter(AuditLog.entity == entity.strip()[:40])
    if view == "tableau":
        total = q.count()
        rows = q.order_by(AuditLog.id.desc()).offset(skip).limit(limit).all()
        return {"total": total, "items": action_labels.table_rows(db, tid, rows)}
    rows = q.order_by(AuditLog.id.desc()).offset(skip).limit(limit).all()
    return [AuditOut.model_validate(r).model_dump() for r in rows]


@router.get("/categories")
def audit_categories(db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    """Types d'action présents dans le journal de l'organisation (liste déroulante), avec leur nombre."""
    tid = require_tenant()
    counts: dict[str, int] = {}
    for action, n in (
        db.query(AuditLog.action, func.count(AuditLog.id)).filter(AuditLog.tenant_id == tid).group_by(AuditLog.action)
    ):
        cat = action_labels.category(action)
        counts[cat] = counts.get(cat, 0) + n
    return [{"id": k, "label": v, "count": counts[k]} for k, v in action_labels.CATEGORIES.items() if counts.get(k)]


@router.get("/events/{entry_id}")
def audit_event(entry_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    """Détail d'un événement du tenant courant (404 sinon) : élément concerné, valeurs avant/après si connues."""
    tid = require_tenant()
    e = db.query(AuditLog).filter(AuditLog.id == entry_id, AuditLog.tenant_id == tid).first()
    if e is None:
        raise HTTPException(status_code=404, detail="Événement introuvable")
    return action_labels.event_detail(db, tid, e)


@router.get("/verify")
def verify(db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    """Chaîne de hachages et scellés Merkle dans une seule réponse."""
    return verify_all(db)


@router.get("/export")
def export_audit(
    action: str | None = None,
    entity: str | None = None,
    days: int | None = Query(None, ge=1, le=3650),
    family: str | None = Query(None, max_length=40, pattern=r"^[a-z_]+$"),
    search: str | None = Query(None, max_length=100),
    category: str | None = Query(None, pattern=r"^[a-z]{1,20}$"),
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    """Export CSV lisible (mêmes filtres que le tableau). Pour un export signé, utiliser /integrity/export."""
    tid = require_tenant()

    # ✅ La jointure pour l'export CSV fonctionne parfaitement, on la garde !
    q = (
        db.query(AuditLog, User.full_name)
        .outerjoin(User, AuditLog.user_id == User.id)
        .filter(AuditLog.tenant_id == tid)
    )

    if days:
        q = q.filter(AuditLog.ts >= (utcnow() - dt.timedelta(days=days)).isoformat())
    if action and action.strip():
        q = q.filter(AuditLog.action.ilike(_like(action[:60]), escape="\\"))
    if entity and entity.strip():
        q = q.filter(AuditLog.entity == entity.strip()[:40])
    q = _scope(db, tid, q, category, date_from, date_to)
    if family or (search and search.strip()):  # mêmes filtres que le tableau du tableau de bord d'intégrité
        from app.features.audit.integrity_view import _filtered

        q = _filtered(db, tid, None, family, search).filter(AuditLog.id.in_(q.with_entities(AuditLog.id)))

    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";", quotechar='"', quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")

    writer.writerow(
        ["id", "horodatage", "utilisateur", "action", "entite", "entite_id", "details", "hash", "hash_precedent"]
    )

    n = 0
    for e, full_name in q.order_by(AuditLog.id):
        details = json.dumps(e.details or {}, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
        writer.writerow(
            [
                e.id,
                e.ts,
                full_name or "système",
                e.action,
                e.entity,
                e.entity_id,
                spreadsheet_safe(details),
                e.hash,
                e.prev_hash,
            ]
        )
        n += 1

    log_action(db, user.id, "audit.export", "audit", None, {"entrees": n, "format": "csv"})
    db.commit()

    body = "\ufeff" + buf.getvalue()
    return Response(
        content=body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="audit_documind.csv"', "Cache-Control": "no-store"},
    )
