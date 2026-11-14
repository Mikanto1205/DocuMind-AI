import datetime as dt
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.deps import get_current_user, get_owned
from app.core.tenant_context import require_tenant
from app.features.notifications.models import Notification
from app.features.users.models import User

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    unread_only: bool = Query(False),
    kind: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    skip: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tid = require_tenant()
    q = db.query(Notification).filter(Notification.tenant_id == tid).options(selectinload(Notification.document))
    if unread_only:
        q = q.filter(Notification.read_at.is_(None))
    if kind:
        q = q.filter(Notification.kind == kind)
    rows = q.order_by(Notification.created_at.desc()).offset(skip).limit(limit).all()
    return [
        {
            "id": str(n.uuid),
            "kind": n.kind,
            "title": n.title,
            "message": n.message,
            "severity": n.severity,
            "document_id": str(n.document.uuid) if n.document else None,
            "payload": n.payload,
            "read": n.read_at is not None,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in rows
    ]


@router.get("/unread_count")
def unread_count(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tid = require_tenant()
    n = db.query(Notification).filter(Notification.tenant_id == tid, Notification.read_at.is_(None)).count()
    return {"unread": n}


@router.post("/{notif_id}/read")
def mark_read(notif_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = get_owned(db, Notification, notif_id, "Notification introuvable")
    if n.read_at is None:
        n.read_at = dt.datetime.now(dt.UTC)
        db.commit()
    return {"ok": True}


@router.post("/read_all")
def mark_all_read(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tid = require_tenant()
    now = dt.datetime.now(dt.UTC)
    (
        db.query(Notification)
        .filter(Notification.tenant_id == tid, Notification.read_at.is_(None))
        .update({Notification.read_at: now})
    )
    db.commit()
    return {"ok": True}
