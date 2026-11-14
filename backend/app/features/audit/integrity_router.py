from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_roles
from app.core.tenant_context import require_tenant
from app.features.audit import seal as audit_seal
from app.features.audit import tsa as audit_tsa
from app.features.audit.models import AuditLog, AuditSeal
from app.features.audit.service import log_action
from app.features.users.models import User

router = APIRouter(prefix="/integrity", tags=["integrity"])
READ = ("admin", "superviseur", "auditeur")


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
def entry_proof(entry_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    tid = require_tenant()
    target = db.get(AuditLog, entry_id)
    if target is None or target.tenant_id != tid:  # cloisonnement : pas de preuve sur l'entrée d'un autre tenant
        raise HTTPException(status_code=404, detail="Entrée introuvable")
    seal = audit_seal.latest_seal(db)
    if seal is None or entry_id > seal.last_entry_id:
        seal = audit_seal.create_seal(db)
    if seal is None or entry_id > seal.last_entry_id:
        raise HTTPException(status_code=404, detail="Entrée introuvable")
    entries = db.query(AuditLog).filter(AuditLog.id <= seal.last_entry_id).order_by(AuditLog.id).all()
    idx = next((i for i, e in enumerate(entries) if e.id == entry_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Entrée introuvable")
    leaves = [audit_seal.leaf(audit_seal.entry_dict(e)) for e in entries]
    return {
        "seal": audit_seal.seal_out(seal),
        "entry": audit_seal.entry_dict(entries[idx]),
        "leaf": leaves[idx].hex(),
        "index": idx,
        "path": audit_seal.proof(leaves, idx),
    }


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
