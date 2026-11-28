from collections import Counter
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, get_owned, require_roles
from app.core.tenant_context import require_tenant
from app.features.anomalies.reconcile import field_value, related_documents
from app.features.audit.service import log_action
from app.features.documents.models import Document, DocumentComment, ValidationEvent
from app.features.documents.schemas import CommentOut
from app.features.exceptions.schemas import AssignIn, CommentIn, EscalateIn
from app.features.users.models import User

router = APIRouter(tags=["exceptions"])
WRITE = ("operateur", "superviseur", "admin")
SUP = ("superviseur", "admin")


def _reasons(d: Document) -> list[str]:
    r = []
    if d.status == "erreur":
        r.append("erreur")
    if d.escalated:
        r.append("escalade")
    if any(not a.resolved and a.severity == "haute" for a in d.anomalies):
        r.append("anomalie")
    if d.fraud_score >= 60:
        r.append("fraude")
    if (
        d.status == "a_valider"
        and d.global_confidence is not None
        and d.global_confidence < settings.EXCEPTION_CONFIDENCE
    ):
        r.append("confiance")
    return r


def _collect(db: Session, tid: int, user: User) -> list[dict]:
    from app.features.documents.access import hidden_ids

    hidden = hidden_ids(db, tid, user)  # documents sensibles : ni nom ni compteur pour les rôles sans accès
    docs = (
        db.query(Document)
        .filter(Document.tenant_id == tid, Document.status.in_(["a_valider", "erreur"]), Document.id.notin_(hidden))
        .options(
            selectinload(Document.anomalies),
            selectinload(Document.assignee),
            selectinload(Document.comments).selectinload(DocumentComment.user),
        )
        .all()
    )
    items = []
    for d in docs:
        reasons = _reasons(d)
        if not reasons:
            continue
        last = d.comments[-1] if d.comments else None
        priority = (
            d.fraud_score
            + (100 if "escalade" in reasons else 0)
            + (60 if "erreur" in reasons else 0)
            + (30 if "anomalie" in reasons else 0)
            + (10 if "confiance" in reasons else 0)
        )
        items.append(
            {
                "id": str(d.uuid),
                "filename": d.filename,
                "doc_type": d.doc_type,
                "status": d.status,
                "global_confidence": d.global_confidence,
                "fraud_score": d.fraud_score,
                "escalated": d.escalated,
                "assigned_to": str(d.assigned_to_uuid) if d.assigned_to else None,
                "assigned_to_name": d.assigned_to_name,
                "reasons": reasons,
                "priority": priority,
                "anomaly_count": d.anomaly_count,
                "error_message": d.error_message,
                "comments_count": len(d.comments),
                "created_at": d.created_at.isoformat(),
                "last_comment": {
                    "text": last.text,
                    "user": last.user_name,
                    "kind": last.kind,
                    "at": last.created_at.isoformat(),
                }
                if last
                else None,
            }
        )
    items.sort(key=lambda i: -i["priority"])
    return items


@router.get("/exceptions")
def list_exceptions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _collect(db, require_tenant(), user)[:300]


@router.get("/exceptions/summary")
def summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tid = require_tenant()
    items = _collect(db, tid, user)
    counts = Counter(r for i in items for r in i["reasons"])
    return {
        "total": len(items),
        "mine": sum(1 for i in items if i["assigned_to"] == str(user.uuid)),
        "by_reason": dict(counts),
    }


@router.get("/exceptions/assignees")
def assignees(db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))):
    tid = require_tenant()
    users = (
        db.query(User)
        .filter(User.tenant_id == tid, User.is_active.is_(True), User.role != "auditeur")
        .order_by(User.full_name)
        .all()
    )
    return [{"id": str(u.uuid), "full_name": u.full_name, "role": u.role} for u in users]


def _doc(db: Session, doc_id: UUID, tid: int, user: User) -> Document:
    from app.features.documents.access import ensure_access

    return ensure_access(user, get_owned(db, Document, doc_id, "Document introuvable"))


def _note(db: Session, doc: Document, user: User, kind: str, text: str) -> DocumentComment:
    tid = require_tenant()
    c = DocumentComment(tenant_id=tid, document_id=doc.id, user_id=user.id, kind=kind, text=text)
    db.add(c)
    db.flush()
    db.add(
        ValidationEvent(tenant_id=tid, document_id=doc.id, user_id=user.id, action=kind, details={"texte": text[:200]})
    )
    # Texte libre (données personnelles possibles) : dans le commentaire effaçable, pas dans l'audit inaltérable
    log_action(db, user.id, f"document.{kind}", "document", doc.id, {"comment_id": c.id})
    return c


@router.post("/documents/{doc_id}/comments", response_model=CommentOut, status_code=201)
def comment(doc_id: UUID, body: CommentIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))):
    tid = require_tenant()
    c = _note(db, _doc(db, doc_id, tid, user), user, "commentaire", body.text.strip())
    db.commit()
    db.refresh(c)
    return c


@router.post("/documents/{doc_id}/assign")
def assign(doc_id: UUID, body: AssignIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))):
    tid = require_tenant()
    doc = _doc(db, doc_id, tid, user)
    if user.role == "operateur" and body.user_id not in (None, user.uuid):
        raise HTTPException(status_code=403, detail="Un opérateur ne peut s'assigner que lui-même")
    target = None
    if body.user_id is not None:
        target = db.query(User).filter(User.uuid == body.user_id).first()
        if not target or not target.is_active or target.role == "auditeur" or target.tenant_id != tid:
            raise HTTPException(status_code=400, detail="Utilisateur non assignable")
    doc.assigned_to = target.id if target else None
    _note(db, doc, user, "assignation", f"Assigné à {target.full_name}" if target else "Assignation retirée")
    db.commit()
    return {"ok": True}


@router.post("/documents/{doc_id}/escalate")
def escalate(
    doc_id: UUID, body: EscalateIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))
):
    tid = require_tenant()
    doc = _doc(db, doc_id, tid, user)
    if doc.status in ("valide", "integre", "rejete"):
        raise HTTPException(status_code=409, detail="Document déjà clôturé")
    if not body.escalate and user.role not in SUP:
        raise HTTPException(status_code=403, detail="Seul un superviseur peut lever l'escalade")
    doc.escalated = body.escalate
    if body.escalate:
        _note(db, doc, user, "escalade", f"Escaladé vers un superviseur : {body.reason or 'sans motif'}")
    else:
        _note(db, doc, user, "fin_escalade", "Escalade levée")
    db.commit()
    return {"ok": True, "escalated": doc.escalated}


@router.get("/documents/{doc_id}/links")
def links(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tid = require_tenant()
    doc = _doc(db, doc_id, tid, user)
    from app.features.documents.access import hidden_ids

    hidden = hidden_ids(db, tid, user)  # documents liés sensibles : invisibles pour les rôles sans accès
    return [
        {
            "id": str(d.uuid),
            "filename": d.filename,
            "doc_type": d.doc_type,
            "status": d.status,
            "reference": field_value(d, "numero_commande"),
            "montant_ttc": field_value(d, "montant_ttc"),
        }
        for d in related_documents(db, doc)
        if d.tenant_id == tid and d.id not in hidden
    ]
