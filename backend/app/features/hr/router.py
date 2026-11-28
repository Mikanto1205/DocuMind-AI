"""API de l'Analyse RH (lecture seule). Accès : administrateur, superviseur, auditeur ; noms, matricules et montants
individuels masqués pour l'auditeur."""

import datetime as dt
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_roles
from app.core.tenant_context import require_tenant
from app.features.hr import service
from app.features.users.models import User

router = APIRouter(prefix="/hr", tags=["hr"])
READ = ("admin", "superviseur", "auditeur")


def bounds(period: str, date_from: dt.date | None, date_to: dt.date | None):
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


@router.get("/overview")
def overview(
    period: Literal["7", "30", "60", "all", "custom"] = "all",
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    start, end = bounds(period, date_from, date_to)
    return service.overview(db, require_tenant(), start, end, user.role)
