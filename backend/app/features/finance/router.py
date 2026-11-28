"""API de l'Analyse financière (lecture seule) : résultats, prévisions, détail d'un document, exports CSV.

Accès : administrateur, superviseur, auditeur (mêmes rôles que l'Analytique). Les exports sont journalisés."""

import csv
import datetime as dt
import io
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_owned, require_roles
from app.core.tenant_context import require_tenant
from app.features.audit.service import log_action
from app.features.documents.models import Document
from app.features.finance import classify as fc
from app.features.finance import detail as detail_service
from app.features.finance import forecast as forecast_service
from app.features.finance import results as results_service
from app.features.integrations.export import spreadsheet_safe
from app.features.users.models import User

router = APIRouter(prefix="/finance", tags=["finance"])
READ = ("admin", "superviseur", "auditeur")
Period = Literal["7", "30", "90", "365", "all", "custom"]
Basis = Literal["document", "import"]
VERDICTS = {"conforme": "Conforme", "a_verifier": "À vérifier", "anomalie": "Anomalie"}


def period_bounds(
    period: Period, date_from: dt.date | None, date_to: dt.date | None
) -> tuple[dt.date | None, dt.date | None]:
    today = dt.date.today()
    if period == "all":
        return None, None
    if period == "custom":
        if not date_from or not date_to:
            raise HTTPException(status_code=422, detail="Indiquez la date de début et la date de fin.")
        if date_from > date_to:
            raise HTTPException(status_code=422, detail="La date de début doit précéder la date de fin.")
        return date_from, date_to
    return today - dt.timedelta(days=int(period) - 1), today


def _horizon(months: int) -> None:
    if months not in forecast_service.HORIZONS:
        raise HTTPException(status_code=422, detail="Horizon de prévision : 1, 3, 6 ou 12 mois.")


def _csv(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(header)
    for r in rows:
        w.writerow([spreadsheet_safe(x) if x is not None else "" for x in r])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def _download(body: bytes, name: str) -> Response:
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
    )


@router.get("/results")
def results(
    period: Period = "all",
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    basis: Basis = "document",
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    start, end = period_bounds(period, date_from, date_to)
    return results_service.compute(db, require_tenant(), start, end, basis)


@router.get("/results/export")
def export_results(
    period: Period = "all",
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    basis: Basis = "document",
    verdict: Literal["conforme", "a_verifier", "anomalie"] | None = None,
    category: Literal["facture", "avoir", "paiement", "depense", "releve"] | None = None,
    search: str | None = Query(None, max_length=80),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    """Tableau des documents financiers en CSV (séparateur « ; », UTF-8 avec BOM), filtres de l'écran appliqués."""
    start, end = period_bounds(period, date_from, date_to)
    docs = results_service.in_period(results_service.load(db, require_tenant()), start, end, basis)
    needle = (search or "").strip().lower()
    rows = []
    for f in docs:
        if verdict and f.verdict != verdict or category and f.category != category:
            continue
        if needle and not any(needle in (x or "").lower() for x in (f.doc.filename, f.party, f.type_label)):
            continue
        rows.append(
            [
                f.doc.filename,
                f.type_label,
                f.party_role,
                f.party,
                f.amount if f.amount is not None else None,
                f.currency if f.amount is not None else None,
                f.ht,
                f.tva,
                f.date.strftime("%d/%m/%Y") if f.date else None,
                "date d'import" if f.date_source == "import" else "date du document",
                f.due.strftime("%d/%m/%Y") if f.due else None,
                VERDICTS[f.verdict],
                "; ".join(f.reasons),
                len(f.open_anomalies),
                "oui" if f.duplicate else "non",
            ]
        )
    body = _csv(
        [
            "Document",
            "Type",
            "Rôle du tiers",
            "Tiers",
            "Montant",
            "Devise",
            "Montant HT",
            "TVA",
            "Date",
            "Base de date",
            "Échéance",
            "Résultat",
            "Motifs",
            "Anomalies ouvertes",
            "Doublon (écarté des totaux)",
        ],
        rows,
    )
    log_action(db, user.id, "finance.results_export", "document", None, {"lignes": len(rows), "periode": period})
    db.commit()
    return _download(body, "analyse_financiere.csv")


@router.get("/forecast")
def forecast(
    months: int = Query(3, description="Horizon en mois : 1, 3, 6 ou 12"),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    _horizon(months)
    return forecast_service.compute(results_service.load(db, require_tenant()), months)


@router.get("/forecast/export")
def export_forecast(
    months: int = Query(3, description="Horizon en mois : 1, 3, 6 ou 12"),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    """Prévisions en CSV : calendrier par devise (confirmé / estimé), puis le détail des flux."""
    _horizon(months)
    data = forecast_service.compute(results_service.load(db, require_tenant()), months)
    rows: list[list] = []
    for c in data["currencies"]:
        for t in c["timeline"]:
            rows.append(
                [
                    "Calendrier",
                    c["currency"],
                    t["start"],
                    t["end"],
                    None,
                    None,
                    t["inflow_confirmed"],
                    t["inflow_estimated"],
                    t["outflow_confirmed"],
                    t["outflow_estimated"],
                    t["balance"] if t["balance"] is not None else None,
                    t["cumulative"],
                    c["reliability"]["label"],
                ]
            )
    for x in data["flows"] + data["undated"]:
        confirmed = x["nature"] == "confirme"
        sign_in = x["kind"] == "encaissement"
        rows.append(
            [
                x["source"],
                x["currency"],
                x["date"],
                x["due"],
                x["party"],
                x["document"]["filename"] if x["document"] else x.get("basis"),
                x["amount"] if sign_in and confirmed else None,
                x["amount"] if sign_in and not confirmed else None,
                x["amount"] if not sign_in and confirmed else None,
                x["amount"] if not sign_in and not confirmed else None,
                None,
                None,
                "Confirmé" if confirmed else "Estimé",
            ]
        )
    body = _csv(
        [
            "Ligne",
            "Devise",
            "Début / date",
            "Fin / échéance",
            "Tiers",
            "Document ou base de l'estimation",
            "Encaissement confirmé",
            "Encaissement estimé",
            "Décaissement confirmé",
            "Décaissement estimé",
            "Solde prévisionnel",
            "Variation cumulée",
            "Nature / fiabilité",
        ],
        rows,
    )
    log_action(db, user.id, "finance.forecast_export", "document", None, {"lignes": len(rows), "mois": months})
    db.commit()
    return _download(body, f"previsions_tresorerie_{months}_mois.csv")


@router.get("/documents/{doc_id}")
def document_detail(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    doc = get_owned(db, Document, doc_id, "Document introuvable")
    if not fc.category(doc.doc_type):
        raise HTTPException(status_code=409, detail="Ce document n'est pas un document financier.")
    return detail_service.build(db, doc)
