"""Vérification hors ligne d'un export d'audit : python tools/verify_audit_export.py documind_audit_export.json
Comparez toujours la clé publique affichée avec celle que l'administrateur vous a communiquée par un autre canal.

Format 2 : les entrées des autres organisations ne contiennent que leur empreinte ({"id", "leaf"}) ;
elles comptent dans la racine de Merkle mais leur contenu n'est pas divulgué."""

import hashlib
import json
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def leaf(d):
    if set(d) == {"id", "leaf"}:  # entrée d'une autre organisation : empreinte seule
        return bytes.fromhex(d["leaf"])
    blob = json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()
    return hashlib.sha256(b"\x00" + blob).digest()


def root(leaves):
    if not leaves:
        return hashlib.sha256(b"").hexdigest()
    level = list(leaves)
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [hashlib.sha256(b"\x01" + level[i] + level[i + 1]).digest() for i in range(0, len(level), 2)]
    return level[0].hex()


def main(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    trusted = {data["public_key"], *data.get("retired_keys", [])}
    entries, seals = data["entries"], data["seals"]
    problems, prev = [], "0" * 64
    for s in seals:
        payload = json.dumps(
            {
                "v": 1,
                "created_at": s["created_at"],
                "last_entry_id": s["last_entry_id"],
                "entry_count": s["entry_count"],
                "merkle_root": s["merkle_root"],
                "prev_seal_hash": s["prev_seal_hash"],
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        key = s.get("public_key") if s.get("public_key") in trusted else data["public_key"]
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(bytes.fromhex(s["signature"]), payload)
        except InvalidSignature:
            problems.append(f"scellé {s['id']} : signature invalide ou clé non reconnue")
        if hashlib.sha256(payload).hexdigest() != s["seal_hash"] or s["prev_seal_hash"] != prev:
            problems.append(f"scellé {s['id']} : contenu ou chaînage incohérent")
        prev = s["seal_hash"]
    if not seals:
        problems.append("aucun scellé dans l'export")
    else:
        last = seals[-1]
        covered = [e for e in entries if e["id"] <= last["last_entry_id"]]
        if len(covered) != last["entry_count"] or root([leaf(e) for e in covered]) != last["merkle_root"]:
            problems.append("la racine de Merkle ne correspond pas aux entrées : journal modifié ou incomplet")
    own = sum(1 for e in entries if set(e) != {"id", "leaf"})
    print("Clé publique :", data["public_key"])
    for k in data.get("retired_keys", []):
        print("Ancienne clé déclarée :", k)
    print(f"{len(entries)} entrées ({own} de votre organisation), {len(seals)} scellés")
    print("INTÈGRE" if not problems else "ALTÉRÉ :\n - " + "\n - ".join(problems))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main(sys.argv[1])
