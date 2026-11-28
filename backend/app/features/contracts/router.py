"""API de l'Analyse des contrats.

Lecture : administrateur, superviseur, auditeur (comme les autres analyses spécialisées). Lancer une analyse,
marquer une analyse vérifiée ou rattacher un avenant : administrateur et superviseur. Chaque action est journalisée."""

import csv
import datetime as dt
import io
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.deps import get_owned, require_roles
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.audit.service import log_action
from app.features.contracts import service
from app.features.contracts import taxonomy as tax
from app.features.contracts.models import ContractAnalysis
from app.features.documents.models import Document
from app.features.finance.router import Period, period_bounds
from app.features.integrations.export import spreadsheet_safe
from app.features.users.models import User

router = APIRouter(prefix="/contracts", tags=["contracts"])
READ = ("admin", "superviseur", "auditeur")
WRITE = ("admin", "superviseur")


class AnalyzeIn(BaseModel):
    use_ai: bool = False


class ReviewIn(BaseModel):
    status: Literal["verifie", "a_verifier"]
    note: str | None = Field(None, max_length=500)


class LinkIn(BaseModel):
    parent_id: UUID | None = None


def _analysis(db: Session, doc_id: UUID) -> ContractAnalysis:
    doc = get_owned(db, Document, doc_id, "Document introuvable")
    a = (
        db.query(ContractAnalysis)
        .options(selectinload(ContractAnalysis.document), selectinload(ContractAnalysis.parent))
        .filter(ContractAnalysis.document_id == doc.id)
        .one_or_none()
    )
    if a is None or a.kind == "non_contractuel":
        raise HTTPException(status_code=404, detail="Aucune analyse contractuelle pour ce document.")
    return a


@router.get("/overview")
def overview(
    period: Period = "all",
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    start, end = period_bounds(period, date_from, date_to)
    return service.overview(db, require_tenant(), start, end)


@router.get("/candidates")
def candidates(db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))):
    """Documents déjà traités qui peuvent être analysés (hors factures, reçus, bons… qui ont leur propre module)."""
    tid = require_tenant()
    analysed = {a.document_id: a.kind for a in db.query(ContractAnalysis).filter(ContractAnalysis.tenant_id == tid)}
    docs = (
        db.query(Document)
        .filter(
            Document.tenant_id == tid,
            Document.status.in_(service.PROCESSED),
            Document.doc_type.notin_(tax.EXCLUDED_TYPES),
        )
        .order_by(Document.created_at.desc())
        .limit(300)
        .all()
    )
    return [
        {
            "id": str(d.uuid),
            "filename": d.filename,
            "doc_type": d.doc_type,
            "doc_type_label": d.doc_type_label,
            "analysis": analysed.get(d.id),
        }
        for d in docs
    ]


@router.post("/{doc_id}/analyze")
def analyze(doc_id: UUID, body: AnalyzeIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))):
    """Analyse (ou réanalyse) d'un document déjà présent, sans réimport. `use_ai` : relecture IA si la politique
    d'envoi l'autorise (refus tracé sinon)."""
    doc = get_owned(db, Document, doc_id, "Document introuvable")
    if doc.status not in service.PROCESSED:
        raise HTTPException(status_code=409, detail="Le document n'est pas encore traité (lecture en cours ou erreur).")
    a = service.analyze(db, doc, user.id, service.active_rules(db, doc.tenant_id), use_ai=body.use_ai)
    service.link_complements(db, doc.tenant_id)
    db.commit()
    cls = (a.result or {}).get("classification") or {}
    return {
        "kind": a.kind,
        "label": cls.get("label"),
        "reason": cls.get("reason"),
        "risk_level": a.risk_level,
        "ai": (a.result or {}).get("ai"),
    }


@router.get("/export")
def export(
    period: Period = "all",
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    start, end = period_bounds(period, date_from, date_to)
    data = service.overview(db, require_tenant(), start, end)
    levels = {"faible": "Faible", "modere": "Modéré", "eleve": "Élevé"}
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(
        [
            "Référence",
            "Document",
            "Type",
            "Catégorie",
            "Parties",
            "Date de signature",
            "Fin",
            "Risque",
            "Signaux",
            "Échéances proches",
            "Cycle",
            "Statut de l'analyse",
            "Doublon",
        ]
    )
    for r in data["rows"]:
        w.writerow(
            [
                spreadsheet_safe(x)
                for x in (
                    r["reference"] or "",
                    r["filename"],
                    r["type_label"] or "",
                    r["category_label"],
                    " / ".join(r["parties"]),
                    r["date"] or "",
                    "indéterminée" if r["indefinite"] else (r["end_date"] or ""),
                    levels[r["risk_level"]],
                    r["risks"],
                    r["alerts"],
                    r["lifecycle"],
                    "vérifiée" if r["status"] == "verifie" else "à vérifier",
                    "oui" if r["duplicate"] else "non",
                )
            ]
        )
    log_action(db, user.id, "contract.export", "document", None, {"lignes": len(data["rows"])})
    db.commit()
    return Response(
        content=("﻿" + buf.getvalue()).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="contrats.csv"', "Cache-Control": "no-store"},
    )


@router.get("/{doc_id}")
def detail(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    return service.detail(db, _analysis(db, doc_id))


@router.get("/{doc_id}/report")
def report(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    a = _analysis(db, doc_id)
    body = service.report_markdown(db, a)
    log_action(db, user.id, "contract.report", "document", a.document_id, {"format": "markdown"})
    db.commit()
    return Response(
        content=body.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="synthese_contrat.md"', "Cache-Control": "no-store"},
    )


@router.post("/{doc_id}/review")
def review(doc_id: UUID, body: ReviewIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))):
    a = _analysis(db, doc_id)
    a.status, a.review_note = body.status, (body.note or "").strip() or None
    a.reviewed_by, a.reviewed_at = user.id, utcnow()
    log_action(db, user.id, "contract.review", "document", a.document_id, {"statut": body.status})
    db.commit()
    return {"status": a.status}


@router.post("/{doc_id}/link")
def link(doc_id: UUID, body: LinkIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))):
    """Rattachement manuel d'un document complémentaire à son contrat principal (ou retrait du rattachement)."""
    a = _analysis(db, doc_id)
    if a.kind != "complementaire":
        raise HTTPException(status_code=409, detail="Seul un document complémentaire (avenant, annexe…) se rattache.")
    if body.parent_id is None:
        a.parent_document_id, a.link_source, a.link_reason = None, "manuel", "Rattachement retiré à la main."
    else:
        parent = _analysis(db, body.parent_id)
        if parent.kind != "principal" or parent.document_id == a.document_id:
            raise HTTPException(status_code=409, detail="Le document choisi n'est pas un contrat principal.")
        a.parent_document_id, a.link_source = parent.document_id, "manuel"
        a.link_reason = "Rattaché à la main."
    log_action(db, user.id, "contract.link", "document", a.document_id, {"rattache": body.parent_id is not None})
    db.commit()
    return {"parent": str(body.parent_id) if body.parent_id else None}
