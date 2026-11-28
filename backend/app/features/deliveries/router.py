"""API de l'Analyse des livraisons (lecture seule) : mêmes rôles que les autres analyses spécialisées."""

import datetime as dt
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_roles
from app.core.tenant_context import require_tenant
from app.features.deliveries import service
from app.features.finance.router import period_bounds
from app.features.users.models import User

router = APIRouter(prefix="/deliveries", tags=["deliveries"])
READ = ("admin", "superviseur", "auditeur")


@router.get("/overview")
def overview(
    period: Literal["1", "7", "30", "90", "all", "custom"] = "all",
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    flow: Literal["toutes", "entrantes", "sortantes"] = "toutes",
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    """Indicateurs, évolution, statuts, délais, anomalies, rapprochement et liste des livraisons, mêmes filtres."""
    start, end = period_bounds(period, date_from, date_to)  # « 1 » = aujourd'hui
    return service.overview(db, require_tenant(), start, end, flow)
