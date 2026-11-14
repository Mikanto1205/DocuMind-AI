import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.documents.models import Document
from app.features.users.models import User

router = APIRouter(prefix="/savings", tags=["savings"])


@router.get("")
def savings(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tid = require_tenant()
    since = utcnow() - dt.timedelta(days=days)
    rows = (
        db.query(Document.had_corrections)
        .filter(Document.tenant_id == tid, Document.status.in_(["valide", "integre"]), Document.validated_at >= since)
        .all()
    )
    n = len(rows)
    corrected = sum(1 for (c,) in rows if c)
    manual = n * settings.MANUAL_MINUTES_PER_DOC * 60
    review = (n - corrected) * settings.REVIEW_SECONDS_CLEAN + corrected * settings.REVIEW_SECONDS_CORRECTED
    saved = max(0.0, manual - review)
    return {
        "days": days,
        "documents": n,
        "corrected": corrected,
        "manual_hours": round(manual / 3600, 1),
        "review_hours": round(review / 3600, 1),
        "saved_hours": round(saved / 3600, 1),
        "saved_percent": round(100 * saved / manual) if manual else None,
        "assumptions": {
            "manual_minutes": settings.MANUAL_MINUTES_PER_DOC,
            "review_seconds_clean": settings.REVIEW_SECONDS_CLEAN,
            "review_seconds_corrected": settings.REVIEW_SECONDS_CORRECTED,
        },
    }
