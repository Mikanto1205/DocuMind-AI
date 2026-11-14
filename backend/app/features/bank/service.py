"""Pointage d'un relevé bancaire contre les factures validées."""

import re

from sqlalchemy.orm import Session, selectinload

from app.core.tenant_context import require_tenant
from app.features.documents.models import Document
from app.features.extraction.doctypes import num
from app.features.rules.service import parse_date

_NUM = re.compile(
    r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d{1,2})?|\d{1,3}(?:[,.]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
)
_DATE = re.compile(r"\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}")


def _val(doc: Document, name: str):
    for f in doc.fields:
        if f.name == name:
            return f.value
    return None


def _norm(s: str) -> str:
    return re.sub(r"[\W_]+", "", s.lower())


def amounts_in(text: str) -> set[float]:
    out: set[float] = set()
    for line in text.splitlines():
        for m in _NUM.finditer(_DATE.sub(" ", line)):
            n = num(m.group(0))
            if n is not None:
                out.add(round(abs(n), 2))
    return out


def match(db: Session, stmt: Document) -> dict:
    tid = require_tenant()
    d0, d1 = parse_date(_val(stmt, "date_debut")), parse_date(_val(stmt, "date_fin"))
    text = stmt.ocr_text or ""
    flat, amounts = _norm(text), amounts_in(text)
    invoices = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.doc_type == "facture", Document.status.in_(["valide", "integre"]))
        .order_by(Document.id.desc())
        .limit(500)
        .all()
    )
    matched, missing, checked = [], [], 0
    for inv in invoices:
        issued, due = parse_date(_val(inv, "date_emission")), parse_date(_val(inv, "echeance"))
        if d1 and issued and issued > d1:
            continue
        checked += 1
        number = _norm(_val(inv, "numero_facture") or "")
        ttc = num(_val(inv, "montant_ttc"))
        by = None
        if len(number) >= 4 and number in flat:
            by = "numero"
        elif ttc and round(abs(ttc), 2) in amounts:
            by = "montant"
        row = {
            "id": str(inv.uuid),
            "filename": inv.filename,
            "fournisseur": _val(inv, "fournisseur"),
            "numero_facture": _val(inv, "numero_facture"),
            "montant_ttc": ttc,
            "echeance": due.isoformat() if due else None,
        }
        if by:
            matched.append({**row, "by": by})
        elif d0 and d1 and due and d0 <= due <= d1:
            missing.append(row)
    return {
        "period": {"start": d0.isoformat() if d0 else None, "end": d1.isoformat() if d1 else None},
        "matched": matched,
        "missing": missing,
        "checked": checked,
        "note": "Pointage par recherche dans le texte du relevé.",
    }
