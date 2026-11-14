"""Horodatage RFC 3161 : envoie la racine Merkle à une Autorité d'Horodatage (TSA).
Utilise le protocole HTTP POST (application/timestamp-query).
Configuration : TSA_ENABLED, TSA_URL et TSA_TIMEOUT dans .env. Sans URL ou désactivé, le service est inactif."""

import base64
import logging
from datetime import UTC, datetime

from app.core.config import settings

log = logging.getLogger("documind.tsa")


class TSAError(Exception):
    pass


def timestamp_root(root_hex: str) -> dict:
    """Envoie la racine Merkle à la TSA et retourne le jeton d'horodatage."""
    if not settings.TSA_ENABLED:
        return {"ok": False, "reason": "Horodatage TSA désactivé (TSA_ENABLED=false)"}
    if not settings.TSA_URL:
        return {"ok": False, "reason": "TSA_URL non configurée"}
    try:
        from rfc3161ng import RemoteTimestamper

        root_bytes = bytes.fromhex(root_hex)
        stamper = RemoteTimestamper(settings.TSA_URL, hashname="sha256", timeout=settings.TSA_TIMEOUT)
        token = stamper(data=root_bytes)
        return {
            "ok": True,
            "tsa_url": settings.TSA_URL,
            "timestamp": datetime.now(UTC).isoformat(),
            "token_b64": base64.b64encode(token).decode(),
            "root_hex": root_hex,
        }
    except Exception as exc:
        log.warning("Échec de l'horodatage TSA : %s", exc)
        return {"ok": False, "reason": str(exc)[:200]}


def verify_token(token_b64: str) -> dict:
    """Vérifie un jeton TSA hors ligne."""
    try:
        from rfc3161ng import TimeStampResponse

        token = base64.b64decode(token_b64)
        resp = TimeStampResponse(token)
        return {"ok": True, "serial": resp.serial, "gen_time": str(resp.gen_time)}
    except Exception as exc:
        return {"ok": False, "reason": str(exc)[:200]}
