import csv
import datetime as dt
import io
import json

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_roles
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.audit.models import AuditLog
from app.features.audit.schemas import AuditOut
from app.features.audit.service import log_action, verify_all
from app.features.integrations.export import spreadsheet_safe
from app.features.users.models import User

router = APIRouter(prefix="/audit", tags=["audit"])
READ = ("admin", "auditeur")


def _like(value: str) -> str:
    return "%" + value.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@router.get("", response_model=list[AuditOut])
def list_audit(
    limit: int = Query(200, ge=1, le=1000),
    skip: int = Query(0, ge=0),
    action: str | None = None,
    entity: str | None = None,
    days: int | None = Query(None, ge=1, le=365),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    tid = require_tenant()
    q = db.query(AuditLog).filter(AuditLog.tenant_id == tid)
    if days:  # ts est un texte signé, toujours en ISO UTC : l'ordre alphabétique est l'ordre chronologique
        q = q.filter(AuditLog.ts >= (utcnow() - dt.timedelta(days=days)).isoformat())
    if action and action.strip():
        q = q.filter(AuditLog.action.ilike(_like(action[:60]), escape="\\"))
    if entity and entity.strip():
        q = q.filter(AuditLog.entity == entity.strip()[:40])
    return q.order_by(AuditLog.id.desc()).offset(skip).limit(limit).all()


@router.get("/verify")
def verify(db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    """Chaîne de hachages et scellés Merkle dans une seule réponse."""
    return verify_all(db)


@router.get("/export")
def export_audit(db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    """Export CSV lisible. Pour un export signé et vérifiable hors ligne, utiliser /integrity/export."""
    tid = require_tenant()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        ["id", "horodatage", "utilisateur", "action", "entite", "entite_id", "details", "hash", "hash_precedent"]
    )
    n = 0
    for e in db.query(AuditLog).filter(AuditLog.tenant_id == tid).order_by(AuditLog.id):
        details = json.dumps(e.details or {}, sort_keys=True, ensure_ascii=False, default=str)
        w.writerow(
            [e.id, e.ts, e.user_id, e.action, e.entity, e.entity_id, spreadsheet_safe(details), e.hash, e.prev_hash]
        )
        n += 1
    log_action(db, user.id, "audit.export", "audit", None, {"entrees": n, "format": "csv"})
    db.commit()
    return Response(
        "\ufeff" + buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=audit_documind.csv"},
    )
