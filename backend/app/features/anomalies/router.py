from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.deps import get_current_user, get_owned, require_roles
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.anomalies.models import Anomaly
from app.features.anomalies.schemas import AnomalyOut, ReopenIn, ResolveIn
from app.features.anomalies.service import update_scores
from app.features.audit.service import log_action
from app.features.documents.access import hidden_ids
from app.features.documents.models import ValidationEvent
from app.features.users.models import User

router = APIRouter(prefix="/anomalies", tags=["anomalies"])
DECIDERS = ("superviseur", "admin")
CLOSED = ("valide", "integre", "rejete")


@router.get("/summary")
def summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tid = require_tenant()
    rows = (
        db.query(Anomaly.severity, func.count(Anomaly.id))
        .filter(
            Anomaly.tenant_id == tid, Anomaly.resolved.is_(False), Anomaly.document_id.notin_(hidden_ids(db, tid, user))
        )
        .group_by(Anomaly.severity)
        .all()
    )
    counts = dict(rows)
    return {
        "haute": counts.get("haute", 0),
        "moyenne": counts.get("moyenne", 0),
        "info": counts.get("info", 0),
        "total": sum(counts.values()),
    }


@router.get("", response_model=list[AnomalyOut])
def list_anomalies(resolved: bool | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tid = require_tenant()
    q = (
        db.query(Anomaly)
        .filter(Anomaly.tenant_id == tid, Anomaly.document_id.notin_(hidden_ids(db, tid, user)))  # sensibles exclus
        .options(selectinload(Anomaly.document), selectinload(Anomaly.resolver))
    )
    if resolved is not None:
        q = q.filter(Anomaly.resolved == resolved)
    # Résolues : les plus récemment résolues d'abord ; ouvertes : les plus récentes d'abord
    order = Anomaly.resolved_at.desc().nulls_last() if resolved else Anomaly.created_at.desc()
    return q.order_by(order, Anomaly.created_at.desc()).limit(500).all()


AUDIT_ACTIONS = {"anomalie_resolue": "anomaly.resolve", "anomalie_rouverte": "anomaly.reopen"}


def _trace(db: Session, a: Anomaly, user: User, action: str, motif: str | None) -> None:
    """Historique du document (motif en clair, effaçable) et audit inaltérable (sans texte libre)."""
    details = {"anomalie": a.kind, "message": a.message[:200]}
    if motif:
        details["motif"] = motif
    db.add(
        ValidationEvent(
            tenant_id=require_tenant(), document_id=a.document_id, user_id=user.id, action=action, details=details
        )
    )
    log_action(db, user.id, AUDIT_ACTIONS[action], "anomaly", a.id, {"kind": a.kind, "motif_renseigne": bool(motif)})


@router.post("/{anomaly_id}/resolve", response_model=AnomalyOut)
def resolve(
    anomaly_id: UUID,
    body: ResolveIn | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*DECIDERS)),
):
    a = get_owned(db, Anomaly, anomaly_id, "Anomalie introuvable")
    if a.resolved:
        raise HTTPException(status_code=409, detail="Anomalie déjà résolue")
    note = (body.note or "").strip() if body else ""
    a.resolved, a.resolved_by, a.resolved_at, a.resolution_note = True, user.id, utcnow(), note or None
    _trace(db, a, user, "anomalie_resolue", note)
    update_scores(db, a.document)
    db.commit()
    db.refresh(a)
    return a


@router.post("/{anomaly_id}/reopen", response_model=AnomalyOut)
def reopen(
    anomaly_id: UUID,
    body: ReopenIn | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*DECIDERS)),
):
    """Résolution jugée insatisfaisante : l'anomalie redevient active (et bloquante si elle est critique)."""
    a = get_owned(db, Anomaly, anomaly_id, "Anomalie introuvable")
    if not a.resolved:
        raise HTTPException(status_code=409, detail="Cette anomalie n'est pas résolue")
    if a.document.status in CLOSED:
        raise HTTPException(
            status_code=409, detail="Document clôturé (validé, intégré ou rejeté) : réouverture impossible"
        )
    reason = (body.reason or "").strip() if body else ""
    a.resolved, a.resolved_by, a.resolved_at, a.resolution_note = False, None, None, None
    _trace(db, a, user, "anomalie_rouverte", reason)
    update_scores(db, a.document)
    db.commit()
    db.refresh(a)
    return a
