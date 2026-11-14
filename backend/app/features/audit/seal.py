"""Intégrité du journal d'audit : arbre de Merkle + scellés signés (Ed25519).

Chaque ligne d'audit devient une feuille (hachage de tous ses champs). Un scellé signe la racine, le nombre
d'entrées et le scellé précédent. Toute modification ou suppression d'une entrée scellée change la racine
et est détectée par verify(). Les entrées postérieures au dernier scellé sont couvertes par la chaîne
prev_hash seulement, jusqu'au scellé suivant (automatique)."""

import base64
import datetime as dt
import hashlib
import json
import logging
import threading
from bisect import bisect_right

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.features.audit.models import AuditLog, AuditSeal

log = logging.getLogger("documind.audit")
_lock = threading.Lock()
_stop = threading.Event()
GENESIS = "0" * 64


def _key() -> Ed25519PrivateKey:
    raw = settings.AUDIT_SIGNING_KEY.strip()
    seed = base64.b64decode(raw) if raw else hashlib.sha256(("audit:" + settings.SECRET_KEY).encode()).digest()
    return Ed25519PrivateKey.from_private_bytes(seed)


def public_hex() -> str:
    return _key().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def retired_keys() -> list[str]:
    """Anciennes clés publiques déclarées (AUDIT_RETIRED_KEYS) : les scellés qu'elles ont signés restent valides."""
    return [k.strip().lower() for k in settings.AUDIT_RETIRED_KEYS.split(",") if k.strip()]


def entry_dict(e: AuditLog) -> dict:
    return {
        "id": e.id,
        "user_id": e.user_id,
        "action": e.action,
        "entity": e.entity,
        "entity_id": e.entity_id,
        "details": e.details,
        "ts": e.ts,
        "prev_hash": e.prev_hash,
        "hash": e.hash,
    }


def leaf(d: dict) -> bytes:
    blob = json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()
    return hashlib.sha256(b"\x00" + blob).digest()


def _node(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def root(leaves: list[bytes]) -> str:
    if not leaves:
        return hashlib.sha256(b"").hexdigest()
    level = list(leaves)
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [_node(level[i], level[i + 1]) for i in range(0, len(level), 2)]
    return level[0].hex()


def proof(leaves: list[bytes], index: int) -> list[dict]:
    path, level = [], list(leaves)
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        path.append({"side": "right" if index % 2 == 0 else "left", "hash": level[index ^ 1].hex()})
        level = [_node(level[i], level[i + 1]) for i in range(0, len(level), 2)]
        index //= 2
    return path


def verify_proof(leaf_bytes: bytes, path: list[dict], root_hex: str) -> bool:
    h = leaf_bytes
    for p in path:
        sib = bytes.fromhex(p["hash"])
        h = _node(h, sib) if p["side"] == "right" else _node(sib, h)
    return h.hex() == root_hex


def _payload(created_at: str, last_id: int, count: int, root_hex: str, prev: str) -> bytes:
    return json.dumps(
        {
            "v": 1,
            "created_at": created_at,
            "last_entry_id": last_id,
            "entry_count": count,
            "merkle_root": root_hex,
            "prev_seal_hash": prev,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def seal_payload(s: AuditSeal) -> bytes:
    return _payload(s.created_at, s.last_entry_id, s.entry_count, s.merkle_root, s.prev_seal_hash)


def seal_out(s: AuditSeal) -> dict:
    return {
        "id": s.id,
        "created_at": s.created_at,
        "last_entry_id": s.last_entry_id,
        "entry_count": s.entry_count,
        "merkle_root": s.merkle_root,
        "prev_seal_hash": s.prev_seal_hash,
        "seal_hash": s.seal_hash,
        "signature": s.signature,
        "public_key": s.public_key,
    }


def latest_seal(db: Session) -> AuditSeal | None:
    return db.query(AuditSeal).order_by(AuditSeal.id.desc()).first()


def create_seal(db: Session) -> AuditSeal | None:
    """Scelle le journal s'il a de nouvelles entrées ; sinon renvoie le dernier scellé."""
    with _lock:
        entries = db.query(AuditLog).order_by(AuditLog.id).all()
        if not entries:
            return None
        last = latest_seal(db)
        if last and last.last_entry_id == entries[-1].id and last.entry_count == len(entries):
            return last
        r = root([leaf(entry_dict(e)) for e in entries])
        ts = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
        prev = last.seal_hash if last else GENESIS
        payload = _payload(ts, entries[-1].id, len(entries), r, prev)
        seal = AuditSeal(
            created_at=ts,
            last_entry_id=entries[-1].id,
            entry_count=len(entries),
            merkle_root=r,
            prev_seal_hash=prev,
            seal_hash=hashlib.sha256(payload).hexdigest(),
            signature=_key().sign(payload).hex(),
            public_key=public_hex(),
        )
        db.add(seal)
        db.commit()
        db.refresh(seal)
        return seal


def chain_breaks(entries: list[AuditLog]) -> list[int]:
    """Chaque tenant a sa propre chaîne prev_hash : on compare chaque entrée à la précédente du MÊME tenant."""
    last: dict[int | None, str] = {}
    out = []
    for e in entries:
        prev = last.get(e.tenant_id)
        if prev is not None and e.prev_hash != prev:
            out.append(e.id)
        last[e.tenant_id] = e.hash
    return out


def export_entries(entries: list[AuditLog], tenant_id: int) -> list[dict]:
    """Entrées du tenant en clair ; celles des autres tenants réduites à leur empreinte (feuille de Merkle) :
    la racine reste vérifiable hors ligne sans divulguer le journal d'un autre client."""
    return [
        entry_dict(e) if e.tenant_id == tenant_id else {"id": e.id, "leaf": leaf(entry_dict(e)).hex()} for e in entries
    ]


def verify(db: Session, tenant_id: int) -> dict:
    """Vérifie scellés (globaux) et chaîne du tenant ; ne renvoie que des informations sur ce tenant."""
    entries = db.query(AuditLog).order_by(AuditLog.id).all()
    seals = db.query(AuditSeal).order_by(AuditSeal.id).all()
    ids = [e.id for e in entries]
    leaves = [leaf(entry_dict(e)) for e in entries]
    tenant_of = {e.id: e.tenant_id for e in entries}
    breaks = [i for i in chain_breaks(entries) if tenant_of[i] == tenant_id][:50]
    problems: list[str] = []
    current = public_hex()
    trusted = {current, *retired_keys()}
    prev_hash, prev_count, prev_last = GENESIS, 0, 0
    for s in seals:
        payload = seal_payload(s)
        if hashlib.sha256(payload).hexdigest() != s.seal_hash:
            problems.append(f"Scellé n°{s.id} : contenu modifié")
        # Chaque scellé est vérifié avec la clé qui l'a signé, si c'est la clé actuelle ou une ancienne clé déclarée
        key = s.public_key if s.public_key in trusted else current
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(bytes.fromhex(s.signature), payload)
        except (InvalidSignature, ValueError):
            if s.public_key not in trusted:
                problems.append(
                    f"Scellé n°{s.id} : signé par une clé non reconnue ({s.public_key[:16]}…) : "
                    "si c'est une ancienne clé légitime, déclarez-la dans AUDIT_RETIRED_KEYS"
                )
            else:
                problems.append(f"Scellé n°{s.id} : signature invalide")
        if s.prev_seal_hash != prev_hash:
            problems.append(f"Scellé n°{s.id} : chaînage rompu avec le scellé précédent")
        if s.entry_count < prev_count or s.last_entry_id < prev_last:
            problems.append(f"Scellé n°{s.id} : le journal a régressé (entrées supprimées)")
        prev_hash, prev_count, prev_last = s.seal_hash, s.entry_count, s.last_entry_id

    def ok_at(s: AuditSeal) -> bool:
        k = bisect_right(ids, s.last_entry_id)
        return k == s.entry_count and root(leaves[:k]) == s.merkle_root

    altered = None
    if seals and not ok_at(seals[-1]):
        lo, hi = 0, len(seals) - 1  # les scellés qui échouent forment une suite continue jusqu'au dernier
        while lo < hi:
            mid = (lo + hi) // 2
            lo, hi = (mid + 1, hi) if ok_at(seals[mid]) else (lo, mid)
        first = seals[lo]
        altered = {
            "seal_id": first.id,
            "after_entry_id": seals[lo - 1].last_entry_id if lo else 0,
            "up_to_entry_id": first.last_entry_id,
        }
        problems.append(
            f"Entrées modifiées ou supprimées entre les n°{altered['after_entry_id'] + 1} "
            f"et n°{first.last_entry_id} (détecté par le scellé n°{first.id})"
        )
    if breaks:
        problems.append(f"Chaîne de hachages rompue aux entrées : {', '.join(map(str, breaks[:10]))}")
    last = seals[-1] if seals else None
    mine = [e.id for e in entries if e.tenant_id == tenant_id]
    return {
        "ok": not problems,
        "entries": len(mine),
        "seals": len(seals),
        "unsealed": len(mine) - (bisect_right(mine, last.last_entry_id) if last else 0),
        "chain_breaks": breaks,
        "problems": problems,
        "altered": altered,
        "public_key": current,
        "retired_keys": retired_keys(),
        "last_seal": seal_out(last) if last else None,
    }


def _loop() -> None:
    while not _stop.wait(settings.AUDIT_SEAL_INTERVAL):
        try:
            with SessionLocal() as db:
                create_seal(db)
        except Exception:
            log.exception("Échec du scellement automatique")


def start() -> None:
    threading.Thread(target=_loop, daemon=True, name="audit-seal").start()


def stop() -> None:
    _stop.set()
