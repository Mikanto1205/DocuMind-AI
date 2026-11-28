from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, get_owned
from app.features.bank import service as bank_service
from app.features.documents.models import Document
from app.features.users.models import User

router = APIRouter(prefix="/bank", tags=["bank"])


@router.get("/{doc_id}/matching")
def matching(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.features.documents.access import ensure_access

    doc = ensure_access(user, get_owned(db, Document, doc_id, "Document introuvable"))
    if doc.doc_type != "releve_bancaire":
        raise HTTPException(status_code=409, detail="Ce document n'est pas un relevé bancaire")
    return bank_service.match(db, doc)
