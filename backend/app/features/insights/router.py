from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_roles
from app.core.tenant_context import require_tenant
from app.features.insights import activity as activity_service
from app.features.insights import learning as learning_service
from app.features.insights import report as report_service
from app.features.rules.models import RuleSuggestion

router = APIRouter(prefix="/insights", tags=["insights"])


# ============================================================
# 1. ACTIVITÉ DOCUMENTAIRE
# ============================================================
@router.get(
    "/activity",
    dependencies=[Depends(require_roles("admin", "superviseur", "auditeur"))],
)
def activity(
    days: int = 30,
    start_date: str | None = None,
    end_date: str | None = None,
    page: int = 1,
    db: Session = Depends(get_db),
):
    return activity_service.activity(db, days=days, start_date=start_date, end_date=end_date, page=page)


# ============================================================
# 2. APPRENTISSAGE (Onglet principal)
# ============================================================
@router.get(
    "/learning",
    dependencies=[Depends(require_roles("admin", "superviseur"))],
)
def learning(db: Session = Depends(get_db)):
    return {
        "stats": learning_service.correction_stats(db)[:20],
        "suggestions_pending": db.query(RuleSuggestion)
        .filter(RuleSuggestion.tenant_id == require_tenant(), RuleSuggestion.status == "en_attente")
        .count(),
        "drift": learning_service.drift(db),
        "loop": learning_service.loop_status(db),
    }


# ============================================================
# 3. PAGE APPRENTISSAGE : indicateurs, progression, connaissances, journal, décisions sur les suggestions
# ============================================================
Days = Annotated[int, Query(ge=1, le=365)]


@router.get("/learning/stats", dependencies=[Depends(require_roles("admin", "superviseur"))])
def learning_stats(days: Days = 30, db: Session = Depends(get_db)):
    return learning_service.learning_kpis(db, days=days)


@router.get("/learning/quality-progression", dependencies=[Depends(require_roles("admin", "superviseur"))])
def learning_quality_progression(days: Days = 30, db: Session = Depends(get_db)):
    return learning_service.learning_quality_progression(db, days=days)


@router.get("/learning/knowledge-by-type", dependencies=[Depends(require_roles("admin", "superviseur"))])
def learning_knowledge_by_type(db: Session = Depends(get_db)):
    return learning_service.learning_knowledge_by_type(db)


@router.get("/learning/improvements", dependencies=[Depends(require_roles("admin", "superviseur"))])
def learning_improvements(limit: Annotated[int, Query(ge=1, le=200)] = 30, db: Session = Depends(get_db)):
    return learning_service.improvements(db, limit=limit)


# Les suggestions de règles se décident dans Paramètres › Règles métier (rules/router.py) : une seule
# procédure, avec aperçu, choix ponctuel ou permanent et règle créée inactive par défaut.


# ============================================================
# 6. RAPPORT D'ÉVALUATION
# ============================================================
@router.get(
    "/evaluation",
    dependencies=[Depends(require_roles("admin", "superviseur", "auditeur"))],
)
def evaluation(db: Session = Depends(get_db)):
    return learning_service.evaluation(db)


class ReportFilters(BaseModel):
    """Filtres du rapport : période (jours glissants ou dates) et type de document. Les résultats agrègent tous
    les moteurs d'extraction : le rapport, destiné aux utilisateurs métier, ne les distingue pas."""

    days: int = Field(default=30, ge=1, le=report_service.MAX_DAYS)
    start_date: str | None = Field(default=None, max_length=10)
    end_date: str | None = Field(default=None, max_length=10)
    doc_type: str | None = Field(default=None, max_length=60)


@router.get("/evaluation/report", dependencies=[Depends(require_roles("admin", "superviseur", "auditeur"))])
def evaluation_report(filters: Annotated[ReportFilters, Query()], db: Session = Depends(get_db)):
    try:
        return report_service.report(db, **filters.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/evaluation/field", dependencies=[Depends(require_roles("admin", "superviseur", "auditeur"))])
def evaluation_field(
    filters: Annotated[ReportFilters, Query()],
    name: Annotated[str, Query(min_length=1, max_length=60)],
    db: Session = Depends(get_db),
):
    try:
        return report_service.field_detail(db, name, **filters.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
