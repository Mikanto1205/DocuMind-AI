from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_owned, require_roles
from app.features.anomalies import fraud_ml as fraud_ml_service
from app.features.documents.models import Document
from app.features.users.models import User

router = APIRouter(prefix="/ml", tags=["ml"])


@router.post("/fraud/train")
def train(db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    try:
        return fraud_ml_service.train(db)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.get("/fraud/score/{doc_id}")
def score(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "superviseur"))):
    doc = get_owned(db, Document, doc_id, "Document introuvable")
    return fraud_ml_service.score(db, doc)
