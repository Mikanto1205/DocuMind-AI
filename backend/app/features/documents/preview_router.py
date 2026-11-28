import io
from uuid import UUID

import pymupdf as fitz  # PyMuPDF
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, get_owned
from app.core.storage import read_file
from app.features.documents.models import Document
from app.features.users.models import User

router = APIRouter(prefix="/documents", tags=["preview"])


def _load(db: Session, doc_id: UUID, user: User) -> tuple[Document, bytes]:
    from app.features.documents.access import ensure_access

    doc = ensure_access(user, get_owned(db, Document, doc_id, "Document introuvable"))
    try:
        return doc, read_file(doc.stored_path)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Fichier introuvable sur le disque") from None


@router.get("/{doc_id}/pages")
def page_count(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc, data = _load(db, doc_id, user)
    if doc.mime_type == "application/pdf":
        with fitz.open(stream=data, filetype="pdf") as pdf:
            n = len(pdf)
    else:
        with Image.open(io.BytesIO(data)) as im:
            n = getattr(im, "n_frames", 1)
    return {"count": max(1, min(n, settings.MAX_PAGES))}


@router.get("/{doc_id}/preview/{page}")
def preview(doc_id: UUID, page: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc, data = _load(db, doc_id, user)
    if page < 1 or page > settings.MAX_PAGES:
        raise HTTPException(status_code=404, detail="Page introuvable")
    if doc.mime_type == "application/pdf":
        with fitz.open(stream=data, filetype="pdf") as pdf:
            if page > len(pdf):
                raise HTTPException(status_code=404, detail="Page introuvable")
            png = pdf[page - 1].get_pixmap(dpi=130).tobytes("png")
    else:
        with Image.open(io.BytesIO(data)) as im:
            if page > getattr(im, "n_frames", 1):
                raise HTTPException(status_code=404, detail="Page introuvable")
            im.seek(page - 1)
            frame = ImageOps.exif_transpose(im).convert("RGB")
            frame.thumbnail((1800, 1800))
            buf = io.BytesIO()
            frame.save(buf, "PNG")
            png = buf.getvalue()
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})
