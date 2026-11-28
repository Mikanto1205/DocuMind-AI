"""API de l'Analyse des achats.

Lecture : administrateur, superviseur, auditeur. Statut d'une anomalie et rapprochement manuel : administrateur et
superviseur. Chaque décision est journalisée."""

import datetime as dt
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_owned, require_roles
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.audit.service import log_action
from app.features.documents.models import Document
from app.features.finance.router import Period, period_bounds
from app.features.purchases import service
from app.features.purchases.models import PurchaseAnomalyState, PurchaseLink
from app.features.users.models import User

router = APIRouter(prefix="/purchases", tags=["purchases"])
READ = ("admin", "superviseur", "auditeur")
WRITE = ("admin", "superviseur")


class StatusIn(BaseModel):
    key: str = Field(max_length=200)
    status: Literal["nouvelle", "a_examiner", "en_cours", "resolue", "ignoree"]
    note: str | None = Field(None, max_length=500)


class LinkIn(BaseModel):
    a: UUID
    b: UUID
    decision: Literal["associe", "refuse", "annule"]
    note: str | None = Field(None, max_length=300)


def _bounds(period: Period, date_from, date_to):
    return period_bounds(period, date_from, date_to)


@router.get("/overview")
def overview(
    period: Period = "all",
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    start, end = _bounds(period, date_from, date_to)
    return service.overview(service.snapshot(db, require_tenant()), start, end)


@router.get("/spending")
def spending(
    period: Period = "all",
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    supplier: str | None = Query(None, max_length=120),
    category: str | None = Query(None, max_length=60),
    kind: Literal["facture", "bon_commande", "devis", "avoir"] | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    start, end = _bounds(period, date_from, date_to)
    return service.spending(service.snapshot(db, require_tenant()), start, end, supplier, category, kind)


@router.get("/suppliers")
def suppliers(
    period: Period = "all",
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    start, end = _bounds(period, date_from, date_to)
    return service.suppliers(service.snapshot(db, require_tenant()), start, end)


@router.get("/suppliers/detail")
def supplier_detail(
    key: str = Query(max_length=120), db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))
):
    out = service.supplier_detail(service.snapshot(db, require_tenant()), key)
    if out is None:
        raise HTTPException(status_code=404, detail="Fournisseur introuvable")
    return out


@router.get("/anomalies")
def anomalies(
    status: Literal["ouvertes", "toutes", "nouvelle", "a_examiner", "en_cours", "resolue", "ignoree"] = "toutes",
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    items = service.snapshot(db, require_tenant()).anomalies
    if status == "ouvertes":
        items = [a for a in items if a["status"] in service.OPEN]
    elif status != "toutes":
        items = [a for a in items if a["status"] == status]
    return items


@router.post("/anomalies/status")
def set_status(body: StatusIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))):
    tid = require_tenant()
    if body.status == "ignoree" and not (body.note or "").strip():
        raise HTTPException(status_code=422, detail="Indiquez pourquoi l'anomalie est ignorée.")
    known = {a["key"] for a in service.snapshot(db, tid).anomalies}
    if body.key not in known:
        raise HTTPException(status_code=404, detail="Anomalie introuvable (les documents ont peut-être changé).")
    st = db.query(PurchaseAnomalyState).filter_by(tenant_id=tid, key=body.key).one_or_none()
    if st is None:
        st = PurchaseAnomalyState(tenant_id=tid, key=body.key)
        db.add(st)
    st.status, st.note = body.status, (body.note or "").strip() or None
    st.updated_by, st.updated_at = user.id, utcnow()
    log_action(
        db, user.id, "purchase.anomaly_status", "document", None, {"anomalie": body.key[:80], "statut": body.status}
    )
    db.commit()
    return {"status": st.status}


@router.get("/reconciliation")
def reconciliation(db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    snap = service.snapshot(db, require_tenant())
    return {"dossiers": [service.dossier_view(k) for k in snap.dossiers], "suggestions": snap.suggestions}


@router.post("/links")
def link(body: LinkIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))):
    """Associer deux documents, refuser une association automatique erronée, ou annuler sa décision."""
    tid = require_tenant()
    a = get_owned(db, Document, body.a, "Document introuvable")
    b = get_owned(db, Document, body.b, "Document introuvable")
    if a.id == b.id:
        raise HTTPException(status_code=422, detail="Choisissez deux documents différents.")
    x, y = sorted((a.id, b.id))
    lk = db.query(PurchaseLink).filter_by(tenant_id=tid, doc_a=x, doc_b=y).one_or_none()
    if body.decision == "annule":
        if lk:
            db.delete(lk)
    else:
        if lk is None:
            lk = PurchaseLink(tenant_id=tid, doc_a=x, doc_b=y)
            db.add(lk)
        lk.decision, lk.note, lk.decided_by, lk.decided_at = body.decision, body.note, user.id, utcnow()
    log_action(db, user.id, "purchase.link", "document", x, {"decision": body.decision, "avec": y})
    db.commit()
    return {"decision": body.decision}


@router.get("/documents")
def documents(
    period: Period = "all",
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    start, end = _bounds(period, date_from, date_to)
    snap = service.snapshot(db, require_tenant())
    return [service.doc_row(d, snap.anomalies) for d in service.in_period(snap.docs, start, end)]


@router.get("/documents/{doc_id}")
def document_detail(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    doc = get_owned(db, Document, doc_id, "Document introuvable")
    out = service.document_detail(db, service.snapshot(db, require_tenant()), doc)
    if out is None:
        raise HTTPException(status_code=404, detail="Ce document n'est pas un document d'achat.")
    return out
