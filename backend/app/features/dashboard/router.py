import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, defer

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.anomalies.models import Anomaly
from app.features.documents.models import Document, ExtractionField
from app.features.users.models import User

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
DONE = ("valide", "integre")
PENDING = ("uploaded", "processing", "a_valider")


def _utc_date(d: Document) -> dt.date:
    t = d.created_at
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.UTC)
    return t.astimezone(dt.UTC).date()


@router.get("/stats")
def stats(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tid = require_tenant()
    since = utcnow() - dt.timedelta(days=days)
    docs = (
        db.query(Document)
        .options(defer(Document.ocr_text))
        .filter(Document.tenant_id == tid, Document.created_at >= since)
        .all()
    )
    validated = [d for d in docs if d.status in DONE]
    processed = [d for d in docs if d.status in ("a_valider", "valide", "integre", "rejete")]
    total_fields = (
        db.query(func.count(ExtractionField.id))
        .join(Document)
        .filter(Document.tenant_id == tid, Document.created_at >= since, Document.status.in_(DONE))
        .scalar()
        or 0
    )
    corrected = (
        db.query(func.count(ExtractionField.id))
        .join(Document)
        .filter(
            Document.tenant_id == tid,
            Document.created_at >= since,
            Document.status.in_(DONE),
            ExtractionField.status == "corrige",
        )
        .scalar()
        or 0
    )
    precision = round(100 * (1 - corrected / total_fields), 1) if total_fields else None
    automation = (
        round(100 * sum(1 for d in validated if not d.had_corrections) / len(validated), 1) if validated else None
    )
    times = [d.processing_seconds for d in processed if d.processing_seconds]
    by_type: dict[str, int] = {}
    for d in docs:
        by_type[d.doc_type] = by_type.get(d.doc_type, 0) + 1
    today = utcnow().date()  # un point par jour sur toute la période choisie (365 au plus)
    buckets = {
        (today - dt.timedelta(days=i)).isoformat(): {"traites": 0, "en_attente": 0} for i in range(days - 1, -1, -1)
    }
    for d in docs:
        key = _utc_date(d).isoformat()
        if key in buckets:
            buckets[key]["en_attente" if d.status in PENDING else "traites"] += 1
    open_anomalies = (
        db.query(func.count(Anomaly.id))
        .join(Document, Document.id == Anomaly.document_id)
        .filter(Anomaly.tenant_id == tid, Anomaly.resolved.is_(False), Document.status.notin_(("rejete", "erreur")))
        .scalar()
        or 0
    )
    return {
        "total": len(docs),
        "processed": len(processed),
        "validated": len(validated),
        "pending": sum(1 for d in docs if d.status == "a_valider"),
        "errors": sum(1 for d in docs if d.status == "erreur"),
        "open_anomalies": open_anomalies,
        "precision": precision,
        "automation_rate": automation,
        "avg_seconds": round(sum(times) / len(times), 1) if times else None,
        "by_type": [{"type": k, "count": v} for k, v in sorted(by_type.items(), key=lambda x: -x[1])],
        "timeline": [{"date": k, **v} for k, v in buckets.items()],
    }
