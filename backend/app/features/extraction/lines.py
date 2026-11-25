"""Extraction et gestion des lignes d'articles (tableaux multi-lignes)."""

import re

from sqlalchemy.orm import Session  # type: ignore

from app.core.config import settings
from app.core.tenant_context import require_tenant
from app.features.documents.models import Document, DocumentLine

LINE_PATTERN = re.compile(
    r"^\s*(?P<desc>.+?)\s+(?P<qty>\d+(?:[.,]\d+)?)\s+(?:x\s*)?(?P<price>\d[\d\s.,]*\d)\s+(?P<total>\d[\d\s.,]*\d)\s*$",
    re.MULTILINE,
)


def _num(s: str) -> float | None:
    if not s:
        return None
    s = re.sub(r"[^\d,.]", "", s)
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def extract_lines(text: str) -> list[dict]:
    """Extrait les lignes d'un texte OCR (format : description quantité prix total)."""
    out = []
    for m in LINE_PATTERN.finditer(text):
        if len(out) >= settings.LINE_MAX:
            break
        qty = _num(m.group("qty"))
        price = _num(m.group("price"))
        total = _num(m.group("total"))
        if qty is None or price is None:
            continue
        out.append(
            {
                "line_no": len(out) + 1,
                "description": m.group("desc").strip()[:255],
                "quantity": qty,
                "unit_price": price,
                "total": total if total is not None else qty * price,
            }
        )
    return out


def save_lines(db: Session, doc: Document, lines: list[dict]) -> int:
    """Enregistre les lignes extraites (remplace les anciennes)."""
    tid = doc.tenant_id
    for old in db.query(DocumentLine).filter(DocumentLine.document_id == doc.id, DocumentLine.tenant_id == tid).all():
        db.delete(old)
    for line in lines:
        db.add(DocumentLine(tenant_id=tid, document_id=doc.id, **line))
    db.flush()
    return len(lines)


def get_lines(db: Session, doc_id: int) -> list[dict]:
    tid = require_tenant()
    rows = (
        db.query(DocumentLine)
        .filter(DocumentLine.document_id == doc_id, DocumentLine.tenant_id == tid)
        .order_by(DocumentLine.line_no)
        .all()
    )
    return [
        {
            "line_no": r.line_no,
            "description": r.description,
            "quantity": r.quantity,
            "unit_price": r.unit_price,
            "total": r.total,
            "tax_rate": r.tax_rate,
        }
        for r in rows
    ]
