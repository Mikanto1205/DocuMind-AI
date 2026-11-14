import datetime as dt
import hashlib
import hmac
import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.tenant_context import get_tenant, require_tenant
from app.features.audit.models import AuditLog

GENESIS = "GENESIS"


def pseudonym(value: str) -> str:
    """Pseudonyme stable (HMAC) pour le journal d'audit, qui ne peut pas être effacé : permet de corréler
    des événements (ex. tentatives depuis une même IP) sans conserver la donnée personnelle (RGPD)."""
    from app.core.config import settings

    return hmac.new(settings.SECRET_KEY.encode(), str(value).encode(), hashlib.sha256).hexdigest()[:16]


def normalize(details) -> dict:
    """Ramène les détails à ce que PostgreSQL stockera réellement."""
    return json.loads(json.dumps(details or {}, default=str, ensure_ascii=False))


def _digest(prev, ts, user_id, action, entity, entity_id, details) -> str:
    payload = json.dumps(
        {"ts": ts, "user_id": user_id, "action": action, "entity": entity, "entity_id": entity_id, "details": details},
        sort_keys=True,
        default=str,
        ensure_ascii=False,
    )
    return hashlib.sha256(f"{prev}|{payload}".encode()).hexdigest()


def log_action(
    db: Session, user_id, action: str, entity: str, entity_id=None, details=None, tenant_id: int | None = None
) -> AuditLog:
    """Ajoute une entrée chaînée par hachage, cloisonnée par tenant.
    Le tenant vient du paramètre ou du contexte : jamais deviné (sinon l'entrée part dans la mauvaise chaîne)."""
    tid = tenant_id if tenant_id is not None else get_tenant()
    if tid is None:
        raise RuntimeError(f"Journal d'audit : tenant inconnu pour l'action « {action} »")
    db.execute(text("SELECT pg_advisory_xact_lock(424242, :tid)"), {"tid": tid})
    last = db.query(AuditLog).filter(AuditLog.tenant_id == tid).order_by(AuditLog.id.desc()).first()
    prev = last.hash if last else GENESIS
    ts = dt.datetime.now(dt.UTC).isoformat()
    details = normalize(details)
    entry = AuditLog(
        tenant_id=tid,
        user_id=user_id,
        action=action,
        entity=entity,
        entity_id=entity_id,
        details=details,
        ts=ts,
        prev_hash=prev,
        hash=_digest(prev, ts, user_id, action, entity, entity_id, details),
    )
    db.add(entry)
    db.flush()
    return entry


def verify_chain(db: Session) -> dict:
    """Recalcule la chaîne de hachages pour le tenant courant."""
    tid = require_tenant()
    prev, count = GENESIS, 0
    for e in db.query(AuditLog).filter(AuditLog.tenant_id == tid).order_by(AuditLog.id).yield_per(500):
        if e.prev_hash != prev:
            return {
                "valid": False,
                "count": count,
                "broken_at": e.id,
                "reason": "Le lien avec l'entrée précédente est rompu.",
            }
        if e.hash != _digest(prev, e.ts, e.user_id, e.action, e.entity, e.entity_id, e.details or {}):
            return {
                "valid": False,
                "count": count,
                "broken_at": e.id,
                "reason": "Le contenu de l'entrée ne correspond plus à son empreinte.",
            }
        prev, count = e.hash, count + 1
    return {"valid": True, "count": count, "broken_at": None, "reason": None}


def verify_all(db: Session) -> dict:
    """Chaîne de hachages + scellés Merkle signés."""
    from app.features.audit import seal as audit_seal

    chain = verify_chain(db)
    seals = audit_seal.verify(db, require_tenant())
    return {**chain, "valid": chain["valid"] and seals["ok"], "seals": seals}
