"""Connecteur Dolibarr via API REST."""

import logging
import re

import httpx

from app.core.config import settings

log = logging.getLogger("documind.dolibarr")


class DolibarrError(Exception):
    pass


def _headers() -> dict:
    if not settings.DOLIBARR_URL or not settings.DOLIBARR_API_KEY:
        raise DolibarrError("Configuration Dolibarr incomplète.")
    return {"DOLAPIKEY": settings.DOLIBARR_API_KEY, "Content-Type": "application/json"}


def _filter_value(value) -> str:
    """Le nom du fournisseur vient du document (OCR) : on retire tout caractère de syntaxe
    du filtre Dolibarr (quotes, parenthèses, antislash) pour empêcher l'injection (OWASP A03)."""
    return re.sub(r"['\"()\\\\%:]", " ", str(value or "")).strip()[:120]


def send_invoice(payload: dict) -> dict:
    headers = _headers()
    base = settings.DOLIBARR_URL.rstrip("/")
    supplier = _filter_value(payload.get("fournisseur"))
    if not supplier:
        raise DolibarrError("Fournisseur absent du document")
    with httpx.Client(timeout=20, follow_redirects=False) as c:
        r = c.get(
            f"{base}/api/index.php/thirdparties", params={"sqlfilters": f"(t.nom:=:'{supplier}')"}, headers=headers
        )
        r.raise_for_status()
        tiers = r.json()
        if not tiers:
            raise DolibarrError(f"Fournisseur introuvable : {payload.get('fournisseur')}")
        r = c.post(
            f"{base}/api/index.php/supplierinvoices",
            headers=headers,
            json={
                "socid": tiers[0]["id"],
                "ref_supplier": payload.get("numero_facture"),
                "date": payload.get("date_emission"),
                "date_echeance": payload.get("echeance"),
                "total_ht": payload.get("montant_ht"),
                "total_tva": payload.get("tva"),
                "total_ttc": payload.get("montant_ttc"),
            },
        )
        r.raise_for_status()
        return {"ok": True, "dolibarr_id": r.json().get("id")}
