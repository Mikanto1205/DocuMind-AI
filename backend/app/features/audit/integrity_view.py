"""Tableau de bord d'intégrité : santé, clés, lots de scellement, preuve vérifiée, journal consultable.

Aucun mécanisme cryptographique nouveau : tout repose sur audit/seal (Merkle, Ed25519, verify, proof,
verify_proof) et audit/service (chaîne prev_hash recalculée). Ce module assemble et présente.
Cloisonnement : les scellés sont globaux (ils couvrent tous les tenants) mais seuls leurs éléments publics
sont montrés ; les entrées et leurs détails ne concernent que le tenant courant.
"""

import datetime as dt
import hashlib
from bisect import bisect_right

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import HTTPException
from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.tenant_context import require_tenant
from app.features.audit import seal as audit_seal
from app.features.audit.models import AuditLog, AuditSeal
from app.features.audit.service import verify_chain
from app.features.users.models import User

# Familles d'événements (préfixe de l'action) en libellés métier
FAMILIES = {
    "document": "Documents",
    "field": "Champs",
    "anomaly": "Anomalies",
    "rule": "Règles métier",
    "user": "Utilisateurs",
    "auth": "Connexions",
    "integration": "Intégrations",
    "integrity": "Intégrité",
    "audit": "Journal d'audit",
    "quality": "Qualité",
    "learning": "Apprentissage",
    "llm": "IA (Groq)",
    "assistant": "Assistant",
    "exception": "Exceptions",
    "bank": "Banque",
    "rgpd": "RGPD",
}


def _ts(value: str | None) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(value) if value else None
    except ValueError:
        return None


def _signature_ok(s: AuditSeal, trusted: set[str]) -> bool:
    key = s.public_key if s.public_key in trusted else audit_seal.public_hex()
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(
            bytes.fromhex(s.signature), audit_seal.seal_payload(s)
        )
        return True
    except (InvalidSignature, ValueError):
        return False


# ------------------------------------------------------------------ santé et indicateurs


def overview(db: Session) -> dict:
    """Vérification complète (scellés + chaîne du tenant), indicateurs, santé, clés, dernier lot."""
    tid = require_tenant()
    seals_report = audit_seal.verify(db, tid)
    chain = verify_chain(db)
    problems = list(seals_report["problems"])
    if not chain["valid"]:
        problems.append(f"Entrée n°{chain['broken_at']} : {chain['reason']}")
    warnings: list[str] = []
    last = seals_report["last_seal"]
    if seals_report["unsealed"]:
        first_unsealed = (
            db.query(func.min(AuditLog.ts))
            .filter(AuditLog.tenant_id == tid, AuditLog.id > (last["last_entry_id"] if last else 0))
            .scalar()
        )
        age = (dt.datetime.now(dt.UTC) - _ts(first_unsealed)).total_seconds() if _ts(first_unsealed) else 0
        if age > 2 * settings.AUDIT_SEAL_INTERVAL:
            warnings.append(
                f"{seals_report['unsealed']} entrée(s) attendent un scellement depuis plus de "
                f"{round(age / 60)} min : le scellement automatique semble arrêté."
            )
    if not last and seals_report["entries"]:
        warnings.append("Aucun scellé n'a encore été créé.")
    health = "erreur" if problems else "avertissement" if warnings else "sain"
    return {
        "health": health,
        "checked_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "problems": problems,
        "warnings": warnings,
        "altered": seals_report["altered"],
        "chain": chain,
        "kpis": {
            "entries": seals_report["entries"],
            "sealed": seals_report["entries"] - seals_report["unsealed"],
            "unsealed": seals_report["unsealed"],
            "seals": seals_report["seals"],
        },
        "seal_interval_minutes": round(settings.AUDIT_SEAL_INTERVAL / 60),
        "keys": keys(db),
        "last_seal": last,
    }


def keys(db: Session) -> dict:
    """Clé publique active et anciennes clés, avec les dates réelles d'utilisation (premier et dernier scellé
    signé). Il n'existe pas de date de génération : la clé vient de la configuration du serveur."""
    current = audit_seal.public_hex()
    usage = {
        k: (first, last, n)
        for k, first, last, n in db.query(
            AuditSeal.public_key,
            func.min(AuditSeal.created_at),
            func.max(AuditSeal.created_at),
            func.count(AuditSeal.id),
        ).group_by(AuditSeal.public_key)
    }

    def info(k: str, active: bool) -> dict:
        first, last, n = usage.get(k, (None, None, 0))
        return {"public_key": k, "active": active, "first_used": first, "last_used": last, "seals": n}

    retired = audit_seal.retired_keys()
    unknown = [k for k in usage if k != current and k not in retired]
    return {
        "current": info(current, True),
        # Date de rotation : premier scellé de la clé actuelle, s'il en existe d'autres avant elle
        "rotated_at": usage[current][0] if current in usage and (retired or unknown) else None,
        "retired": [info(k, False) for k in retired],
        "unknown": [info(k, False) for k in unknown],
    }


# ------------------------------------------------------------------ lots de scellement


def seals_page(db: Session, page: int, size: int) -> dict:
    tid = require_tenant()
    total = db.query(func.count(AuditSeal.id)).scalar() or 0
    rows = db.query(AuditSeal).order_by(AuditSeal.id.desc()).offset((page - 1) * size).limit(size).all()
    altered = audit_seal.verify(db, tid)["altered"]
    trusted = {audit_seal.public_hex(), *audit_seal.retired_keys()}
    prev_last = dict(
        db.query(AuditSeal.id, AuditSeal.last_entry_id).filter(AuditSeal.id.in_([r.id - 1 for r in rows])).all()
    )
    mine = [i for (i,) in db.query(AuditLog.id).filter(AuditLog.tenant_id == tid).order_by(AuditLog.id)]
    items = []
    for s in rows:
        start = prev_last.get(s.id - 1, 0)
        status, reason = "valide", None
        if not _signature_ok(s, trusted):
            status, reason = "invalide", "Signature non vérifiable"
        elif altered and s.id >= altered["seal_id"]:
            status, reason = "invalide", "La racine ne correspond plus aux entrées couvertes"
        items.append(
            {
                **audit_seal.seal_out(s),
                "status": status,
                "reason": reason,
                "key_active": s.public_key == audit_seal.public_hex(),
                # Entrées de l'organisation ajoutées par ce lot (le lot couvre tout le journal jusqu'à last_entry_id)
                "new_entries": bisect_right(mine, s.last_entry_id) - bisect_right(mine, start),
            }
        )
    return {"total": total, "page": page, "size": size, "items": items}


def seal_detail(db: Session, seal_id: int) -> dict:
    """Contrôles d'un lot : empreinte du contenu, signature, chaînage, racine de Merkle recalculée."""
    s = db.get(AuditSeal, seal_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Lot de scellement introuvable")
    tid = require_tenant()
    prev = db.query(AuditSeal).filter(AuditSeal.id < s.id).order_by(AuditSeal.id.desc()).first()
    entries = db.query(AuditLog).filter(AuditLog.id <= s.last_entry_id).order_by(AuditLog.id).all()
    leaves = [audit_seal.leaf(audit_seal.entry_dict(e)) for e in entries]
    trusted = {audit_seal.public_hex(), *audit_seal.retired_keys()}
    checks = [
        {"label": "Empreinte du lot (contenu non modifié)",
         "ok": hashlib.sha256(audit_seal.seal_payload(s)).hexdigest() == s.seal_hash},
        {"label": "Signature Ed25519", "ok": _signature_ok(s, trusted)},
        {"label": "Clé de signature reconnue (active ou ancienne déclarée)", "ok": s.public_key in trusted},
        {"label": "Chaînage avec le lot précédent",
         "ok": s.prev_seal_hash == (prev.seal_hash if prev else audit_seal.GENESIS)},
        {"label": "Nombre d'entrées couvertes", "ok": len(entries) == s.entry_count},
        {"label": "Racine de Merkle recalculée sur les entrées", "ok": audit_seal.root(leaves) == s.merkle_root},
    ]  # fmt: skip
    mine = [e.id for e in entries if e.tenant_id == tid]
    first_new = (prev.last_entry_id if prev else 0) + 1
    new_mine = [i for i in mine if i >= first_new]
    return {
        **audit_seal.seal_out(s),
        "status": "valide" if all(c["ok"] for c in checks) else "invalide",
        "checks": checks,
        "previous_seal_id": prev.id if prev else None,
        "tenant_entries_covered": len(mine),
        "tenant_new_entries": len(new_mine),
        "tenant_range": [new_mine[0], new_mine[-1]] if new_mine else None,
    }


# ------------------------------------------------------------------ preuve d'inclusion


def proof_result(db: Session, entry_id: int, auto_seal: bool) -> dict:
    """Preuve d'inclusion vérifiée : chemin de Merkle recalculé jusqu'à la racine signée du lot."""
    tid = require_tenant()
    target = db.get(AuditLog, entry_id)
    if target is None or target.tenant_id != tid:  # cloisonnement : pas de preuve sur l'entrée d'un autre tenant
        raise HTTPException(status_code=404, detail="Entrée introuvable dans le journal de votre organisation")
    seal = audit_seal.latest_seal(db)
    if seal is None or entry_id > seal.last_entry_id:
        if not auto_seal:
            raise HTTPException(
                status_code=409,
                detail=f"Entrée n°{entry_id} pas encore scellée : elle le sera au prochain scellement automatique "
                f"(toutes les {round(settings.AUDIT_SEAL_INTERVAL / 60)} min) ou avec « Sceller maintenant ».",
            )
        seal = audit_seal.create_seal(db)
    if seal is None or entry_id > seal.last_entry_id:
        raise HTTPException(status_code=404, detail="Entrée introuvable")
    entries = db.query(AuditLog).filter(AuditLog.id <= seal.last_entry_id).order_by(AuditLog.id).all()
    idx = next((i for i, e in enumerate(entries) if e.id == entry_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Entrée introuvable")
    leaves = [audit_seal.leaf(audit_seal.entry_dict(e)) for e in entries]
    path = audit_seal.proof(leaves, idx)
    trusted = {audit_seal.public_hex(), *audit_seal.retired_keys()}
    return {
        "seal": audit_seal.seal_out(seal),
        "entry": audit_seal.entry_dict(entries[idx]),
        "leaf": leaves[idx].hex(),
        "index": idx,
        "path": path,
        "verified": audit_seal.verify_proof(leaves[idx], path, seal.merkle_root),
        "signature_valid": _signature_ok(seal, trusted),
    }


# ------------------------------------------------------------------ journal des événements


def _filtered(db: Session, tid: int, days, family, search):
    q = (
        db.query(AuditLog, User.full_name)
        .outerjoin(User, AuditLog.user_id == User.id)
        .filter(AuditLog.tenant_id == tid)
    )
    if days:
        q = q.filter(AuditLog.ts >= (dt.datetime.now(dt.UTC) - dt.timedelta(days=days)).isoformat())
    if family:
        q = q.filter(AuditLog.action.like(f"{family}.%"))
    if search and search.strip():
        like = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        conds = [
            AuditLog.action.ilike(like, escape="\\"),
            AuditLog.entity.ilike(like, escape="\\"),
            cast(AuditLog.details, String).ilike(like, escape="\\"),
            User.full_name.ilike(like, escape="\\"),
        ]
        if search.strip().isdigit():
            conds.append(AuditLog.id == int(search.strip()))
        q = q.filter(or_(*conds))
    return q


def events(db: Session, page: int, size: int, days, family, search) -> dict:
    tid = require_tenant()
    q = _filtered(db, tid, days, family, search)
    total = q.count()
    rows = q.order_by(AuditLog.id.desc()).offset((page - 1) * size).limit(size).all()
    last = audit_seal.latest_seal(db)
    sealed_up_to = last.last_entry_id if last else 0
    families = sorted(
        {a.split(".")[0] for (a,) in db.query(AuditLog.action).filter(AuditLog.tenant_id == tid).distinct()}
    )
    return {
        "total": total,
        "page": page,
        "size": size,
        "families": [{"key": f, "label": FAMILIES.get(f, f.capitalize())} for f in families],
        "items": [
            {
                "id": e.id,
                "ts": e.ts,
                "user": name or ("Système" if e.user_id is None else "Utilisateur supprimé"),
                "action": e.action,
                "family": FAMILIES.get(e.action.split(".")[0], e.action.split(".")[0].capitalize()),
                "entity": e.entity,
                "entity_id": e.entity_id,
                "details": e.details or {},
                "hash": e.hash,
                "prev_hash": e.prev_hash,
                "sealed": e.id <= sealed_up_to,
            }
            for e, name in rows
        ],
    }
