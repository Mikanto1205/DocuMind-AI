from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_roles
from app.core.tenant_context import require_tenant
from app.features.audit import integrity_view
from app.features.audit import seal as audit_seal
from app.features.audit import tsa as audit_tsa
from app.features.audit.models import AuditLog, AuditSeal
from app.features.audit.service import log_action
from app.features.users.models import User

router = APIRouter(prefix="/integrity", tags=["integrity"])
READ = ("admin", "superviseur", "auditeur")
JOURNAL = ("admin", "auditeur")  # contenu du journal : comme /audit


@router.get("/verify")
def verify(db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    return audit_seal.verify(db, require_tenant())


@router.post("/seal")
def seal(db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    s = audit_seal.create_seal(db)
    if s is None:
        raise HTTPException(status_code=409, detail="Journal d'audit vide")
    log_action(db, user.id, "integrity.seal", "audit", s.id, {"racine": s.merkle_root[:16]})
    db.commit()
    return audit_seal.seal_out(s)


@router.post("/seal-and-timestamp")
def seal_and_timestamp(db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    """Crée un scellé ET l'horodate auprès d'une TSA (RFC 3161)."""
    s = audit_seal.create_seal(db)
    if s is None:
        raise HTTPException(status_code=409, detail="Journal d'audit vide")
    tsa = audit_tsa.timestamp_root(s.merkle_root)
    log_action(
        db, user.id, "integrity.seal_tsa", "audit", s.id, {"racine": s.merkle_root[:16], "tsa_ok": tsa.get("ok")}
    )
    db.commit()
    return {"seal": audit_seal.seal_out(s), "tsa": tsa}


@router.get("/proof/{entry_id}")
def entry_proof(
    entry_id: int,
    auto_seal: bool = True,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    """Preuve d'inclusion d'une entrée, vérifiée (chemin de Merkle → racine signée). `auto_seal=false` : une entrée
    pas encore scellée renvoie 409 au lieu de déclencher un scellement."""
    if entry_id < 1:
        raise HTTPException(status_code=422, detail="Numéro d'entrée invalide")
    return integrity_view.proof_result(db, entry_id, auto_seal)


@router.get("/overview")
def overview(db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    """Vérification complète (scellés + chaîne), santé, indicateurs, clés, dernier lot."""
    return integrity_view.overview(db)


@router.get("/seals")
def seals(
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    return integrity_view.seals_page(db, page, size)


@router.get("/seals/{seal_id}")
def seal_detail(seal_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    return integrity_view.seal_detail(db, seal_id)


@router.get("/events")
def events(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    days: int | None = Query(None, ge=1, le=3650),
    family: str | None = Query(None, max_length=40, pattern=r"^[a-z_]+$"),
    search: str | None = Query(None, max_length=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*JOURNAL)),
):
    """Journal des événements du tenant (mêmes droits que le journal d'audit : administrateur et auditeur)."""
    return integrity_view.events(db, page, size, days, family, search)


@router.get("/export")
def export(db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    tid = require_tenant()
    seal = audit_seal.create_seal(db)
    if seal is None:
        raise HTTPException(status_code=409, detail="Journal d'audit vide")
    entries = db.query(AuditLog).filter(AuditLog.id <= seal.last_entry_id).order_by(AuditLog.id).all()
    seals = db.query(AuditSeal).order_by(AuditSeal.id).all()
    data = {
        "format": "documind-audit-export/2",
        "public_key": audit_seal.public_hex(),
        "retired_keys": audit_seal.retired_keys(),
        "seals": [audit_seal.seal_out(s) for s in seals],
        "entries": audit_seal.export_entries(entries, tid),
    }
    log_action(
        db, user.id, "integrity.export", "audit", None, {"entrees": sum(1 for e in entries if e.tenant_id == tid)}
    )
    db.commit()
    return JSONResponse(data, headers={"Content-Disposition": "attachment; filename=documind_audit_export.json"})
