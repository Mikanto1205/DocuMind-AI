"""API des notifications : consultation filtrée, compteur, lu / archivé par utilisateur, préférences d'affichage.

Chaque utilisateur ne voit que les notifications de son espace, destinées à son rôle (audience) ou à lui-même."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.tenant_context import require_tenant
from app.features.notifications import service
from app.features.users.models import User

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    status: Literal["unread", "all", "archived"] = "all",
    category: str | None = None,
    priority: Literal["info", "faible", "moyenne", "elevee", "critique"] | None = None,
    type: Literal["alerte", "evenement"] | None = None,
    days: int | None = Query(None, ge=1, le=366),
    limit: int = Query(20, ge=1, le=100),
    skip: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Notifications visibles, les plus récentes d'abord ; préférences d'affichage appliquées."""
    tid = require_tenant()
    service.trigger(tid)
    return service.listing(db, user, tid, status=status, category=category, priority=priority, days=days,
                           type=type, limit=limit, skip=skip)  # fmt: skip


@router.get("/unread_count")
def unread_count(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tid = require_tenant()
    service.trigger(tid)  # relevé des alertes en arrière-plan (au plus toutes les 5 minutes)
    return {"unread": service.unread(db, user, tid)}


def _owned(db: Session, user: User, notif_id: UUID):
    n = service.visible(db, user, require_tenant(), notif_id)
    if n is None:
        raise HTTPException(status_code=404, detail="Notification introuvable")
    return n


@router.post("/{notif_id}/read")
def mark_read(notif_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service.mark(db, _owned(db, user, notif_id), user, read=True)
    db.commit()
    return {"ok": True}


@router.post("/{notif_id}/unread")
def mark_unread(notif_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service.mark(db, _owned(db, user, notif_id), user, read=False)
    db.commit()
    return {"ok": True}


@router.post("/{notif_id}/archive")
def archive(notif_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service.mark(db, _owned(db, user, notif_id), user, archived=True)
    db.commit()
    return {"ok": True}


@router.post("/{notif_id}/unarchive")
def unarchive(notif_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service.mark(db, _owned(db, user, notif_id), user, archived=False)
    db.commit()
    return {"ok": True}


@router.post("/read_all")
def mark_all_read(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = service.mark_all_read(db, user, require_tenant())
    db.commit()
    return {"ok": True, "count": n}


class PrefsIn(BaseModel):
    events: dict[str, bool]
    categories: dict[str, bool]
    min_priority: Literal["info", "faible", "moyenne", "elevee", "critique"] = "info"
    toast_duration: Literal[3, 5, 8] = 5

    @field_validator("events")
    @classmethod
    def _events(cls, v: dict[str, bool]) -> dict[str, bool]:
        return {k: b for k, b in v.items() if k in service.EVENTS}

    @field_validator("categories")
    @classmethod
    def _categories(cls, v: dict[str, bool]) -> dict[str, bool]:
        return {k: b for k, b in v.items() if k in service.CATEGORIES}


@router.get("/preferences")
def get_preferences(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Préférences de l'utilisateur et catégories auxquelles son rôle donne accès."""
    return {**service.preferences(db, user), "available_categories": service.categories_for(user.role)}


@router.put("/preferences")
def put_preferences(body: PrefsIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    prefs = service.save_preferences(db, user, require_tenant(), body.model_dump())
    db.commit()
    return {**prefs, "available_categories": service.categories_for(user.role)}
