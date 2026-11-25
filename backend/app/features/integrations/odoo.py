"""Connecteur Odoo via l'API externe XML-RPC (/xmlrpc/2/common et /xmlrpc/2/object).

Crée une facture fournisseur (account.move, move_type « in_invoice ») à partir des valeurs déjà transformées
selon le mapping de l'intégration (clés = champs Odoo, voir erp_schemas.ERPS["odoo"]) :
- partner_id : recherché par nom (res.partner) ; currency_id : par code ISO (res.currency) ;
- une ligne (invoice_line_ids) au montant HT ; la taxe d'achat (account.tax) est choisie d'après le taux déduit
  de la TVA ; sans taxe correspondante, la ligne est créée sans taxe et un avertissement est renvoyé ;
- les totaux sont calculés par Odoo ; le TTC attendu (control.amount_total) est comparé au total obtenu."""

import logging
import xmlrpc.client

log = logging.getLogger("documind.odoo")
TIMEOUT = 20


class OdooError(Exception):
    pass


class _TimeoutTransport(xmlrpc.client.SafeTransport):
    """Sans délai d'attente, un Odoo injoignable bloquerait la requête HTTP indéfiniment."""

    def make_connection(self, host):
        conn = super().make_connection(host)
        conn.timeout = TIMEOUT
        return conn


class _PlainTimeoutTransport(xmlrpc.client.Transport):
    def make_connection(self, host):
        conn = super().make_connection(host)
        conn.timeout = TIMEOUT
        return conn


def _proxy(base: str, path: str) -> xmlrpc.client.ServerProxy:
    url = f"{base.rstrip('/')}{path}"
    transport = _TimeoutTransport() if url.startswith("https://") else _PlainTimeoutTransport()
    return xmlrpc.client.ServerProxy(url, transport=transport, allow_none=True)


def _short(exc: Exception) -> str:
    if isinstance(exc, xmlrpc.client.Fault):
        return str(exc.faultString).strip().splitlines()[-1][:300]
    return str(exc)[:300]


def _client(p: dict):
    if not all(p.get(k) for k in ("url", "database", "login", "secret")):
        raise OdooError("Configuration Odoo incomplète.")
    try:
        uid = _proxy(p["url"], "/xmlrpc/2/common").authenticate(p["database"], p["login"], p["secret"], {})
    except (OSError, xmlrpc.client.Error) as exc:
        raise OdooError(f"Odoo injoignable : {_short(exc)}") from exc
    if not uid:
        raise OdooError("Authentification Odoo échouée (base, identifiant ou mot de passe).")
    models = _proxy(p["url"], "/xmlrpc/2/object")

    def call(model: str, method: str, args: list, kw: dict | None = None):
        return models.execute_kw(p["database"], uid, p["secret"], model, method, args, kw or {})

    return call


def check(p: dict) -> str | None:
    """Teste la connexion et l'authentification ; renvoie la version du serveur Odoo si disponible."""
    _client(p)
    try:
        return str(_proxy(p["url"], "/xmlrpc/2/common").version().get("server_version") or "") or None
    except (OSError, xmlrpc.client.Error):
        return None


def send_invoice(values: dict, p: dict) -> dict:
    call = _client(p)
    try:
        return _create_invoice(call, values)
    except (OSError, xmlrpc.client.Error) as exc:
        raise OdooError(f"Erreur Odoo : {_short(exc)}") from exc


def _create_invoice(call, v: dict) -> dict:
    warnings: list[str] = []
    name = str(v.get("partner_id") or "").strip()
    if not name:
        raise OdooError("Fournisseur absent du document")
    partners = call("res.partner", "search", [[["name", "=ilike", name]]], {"limit": 1})
    if not partners:
        raise OdooError(f"Fournisseur introuvable dans Odoo : « {name} »")
    header = {"move_type": "in_invoice", "partner_id": partners[0]}
    for key in ("ref", "invoice_date", "invoice_date_due", "invoice_origin", "payment_reference"):
        if v.get(key) not in (None, ""):
            header[key] = v[key]
    if v.get("currency_id"):
        cur = call(
            "res.currency",
            "search",
            [[["name", "=", v["currency_id"]]]],
            {"limit": 1, "context": {"active_test": False}},
        )
        if not cur:
            raise OdooError(f"Devise introuvable dans Odoo : {v['currency_id']}")
        header["currency_id"] = cur[0]
    price = v.get("line.price_unit")
    line = {
        "name": str(v.get("line.name") or v.get("ref") or "Facture fournisseur"),
        "quantity": 1,
        "price_unit": price,
    }
    tax = v.get("line.tax_amount")
    if tax not in (None, 0) and price:
        rate = round(100 * float(tax) / float(price), 2)
        taxes = call(
            "account.tax", "search",
            [[["type_tax_use", "=", "purchase"], ["amount_type", "=", "percent"], ["amount", "=", rate]]], {"limit": 1},
        )  # fmt: skip
        if taxes:
            line["tax_ids"] = [(6, 0, [taxes[0]])]
        else:
            warnings.append(f"Aucune taxe d'achat à {rate} % dans Odoo : ligne créée sans taxe.")
    header["invoice_line_ids"] = [(0, 0, line)]
    move_id = call("account.move", "create", [header])
    move_id = move_id[0] if isinstance(move_id, list) else move_id
    read = call("account.move", "read", [[move_id]], {"fields": ["name", "amount_total"]})
    total = read[0].get("amount_total") if read else None
    expected = v.get("control.amount_total")
    if expected is not None and total is not None and abs(float(total) - float(expected)) > 0.01:
        warnings.append(f"Total calculé par Odoo ({total}) différent du TTC du document ({expected}) : à vérifier.")
    return {"ok": True, "erp": "odoo", "erp_id": move_id, "amount_total": total, "warnings": warnings}
