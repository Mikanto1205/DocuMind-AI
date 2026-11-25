"""Connecteur Dolibarr via l'API REST (module API activé, clé DOLAPIKEY).

Crée une facture fournisseur à partir des valeurs transformées selon le mapping (clés = champs Dolibarr, voir
erp_schemas.ERPS["dolibarr"]) : tiers recherché par nom, en-tête (dates en horodatage Unix), puis une ligne
(POST /supplierinvoices/{id}/lines : pu_ht, qty, tva_tx déduit de la TVA). Le TTC attendu est comparé au total
renvoyé par Dolibarr."""

import datetime as dt
import logging
import re

import httpx

log = logging.getLogger("documind.dolibarr")


class DolibarrError(Exception):
    pass


def _headers(p: dict) -> dict:
    if not p.get("url") or not p.get("secret"):
        raise DolibarrError("Configuration Dolibarr incomplète.")
    return {"DOLAPIKEY": p["secret"], "Content-Type": "application/json", "Accept": "application/json"}


def _filter_value(value) -> str:
    """Le nom du fournisseur vient du document (OCR) : on retire tout caractère de syntaxe
    du filtre Dolibarr (quotes, parenthèses, antislash) pour empêcher l'injection (OWASP A03)."""
    return re.sub(r"['\"()\\\\%:]", " ", str(value or "")).strip()[:120]


def _ts(iso: str | None) -> int | None:
    if not iso:
        return None
    d = dt.date.fromisoformat(iso)
    return int(dt.datetime(d.year, d.month, d.day, 12, tzinfo=dt.UTC).timestamp())


def _base(p: dict) -> str:
    return p["url"].rstrip("/") + "/api/index.php"


def check(p: dict) -> str | None:
    headers = _headers(p)
    try:
        r = httpx.get(f"{_base(p)}/status", headers=headers, timeout=20, follow_redirects=False)
    except httpx.HTTPError as exc:
        raise DolibarrError(f"Dolibarr injoignable : {exc}") from exc
    if r.status_code in (401, 403):
        raise DolibarrError("Authentification Dolibarr échouée : clé API refusée.")
    if r.status_code >= 400:
        raise DolibarrError(f"Dolibarr a répondu HTTP {r.status_code}.")
    try:
        return str(r.json().get("success", {}).get("dolibarr_version") or "") or None
    except ValueError:
        return None


def send_invoice(v: dict, p: dict) -> dict:
    headers = _headers(p)
    base = _base(p)
    supplier = _filter_value(v.get("socid"))
    if not supplier:
        raise DolibarrError("Fournisseur absent du document")
    warnings: list[str] = []
    with httpx.Client(timeout=20, follow_redirects=False, headers=headers) as c:
        r = c.get(f"{base}/thirdparties", params={"sqlfilters": f"(t.nom:=:'{supplier}')", "limit": 1})
        if r.status_code == 404:  # Dolibarr renvoie 404 quand la recherche est vide
            raise DolibarrError(f"Fournisseur introuvable dans Dolibarr : « {v.get('socid')} »")
        r.raise_for_status()
        tiers = r.json()
        if not tiers:
            raise DolibarrError(f"Fournisseur introuvable dans Dolibarr : « {v.get('socid')} »")
        header = {"socid": tiers[0]["id"], "ref_supplier": v.get("ref_supplier"), "date": _ts(v.get("date"))}
        if v.get("date_echeance"):
            header["date_echeance"] = _ts(v["date_echeance"])
        for key in ("multicurrency_code", "note_public"):
            if v.get(key):
                header[key] = v[key]
        r = c.post(f"{base}/supplierinvoices", json=header)
        r.raise_for_status()
        invoice_id = r.json()
        invoice_id = invoice_id.get("id") if isinstance(invoice_id, dict) else invoice_id
        pu = v.get("line.pu_ht")
        tva = v.get("line.tva_amount")
        rate = round(100 * float(tva) / float(pu), 2) if tva not in (None, 0) and pu else 0
        line = {"description": str(v.get("line.desc") or v.get("ref_supplier") or "Facture"), "pu_ht": pu,
                "qty": 1, "tva_tx": rate, "product_type": 1}  # fmt: skip
        r = c.post(f"{base}/supplierinvoices/{invoice_id}/lines", json=line)
        r.raise_for_status()
        total = None
        r = c.get(f"{base}/supplierinvoices/{invoice_id}")
        if r.status_code == 200:
            total = r.json().get("total_ttc")
    expected = v.get("control.total_ttc")
    if expected is not None and total not in (None, "") and abs(float(total) - float(expected)) > 0.01:
        warnings.append(f"Total calculé par Dolibarr ({total}) différent du TTC du document ({expected}) : à vérifier.")
    return {"ok": True, "erp": "dolibarr", "erp_id": invoice_id, "amount_total": total, "warnings": warnings}
