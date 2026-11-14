"""Connecteur Odoo via XML-RPC."""

import logging
import xmlrpc.client

from app.core.config import settings

log = logging.getLogger("documind.odoo")


class OdooError(Exception):
    pass


class _TimeoutTransport(xmlrpc.client.SafeTransport):
    """Sans délai d'attente, un Odoo injoignable bloquerait la requête HTTP indéfiniment."""

    def make_connection(self, host):
        conn = super().make_connection(host)
        conn.timeout = 20
        return conn


class _PlainTimeoutTransport(xmlrpc.client.Transport):
    def make_connection(self, host):
        conn = super().make_connection(host)
        conn.timeout = 20
        return conn


def _proxy(path: str) -> xmlrpc.client.ServerProxy:
    url = f"{settings.ODOO_URL.rstrip('/')}{path}"
    transport = _TimeoutTransport() if url.startswith("https://") else _PlainTimeoutTransport()
    return xmlrpc.client.ServerProxy(url, transport=transport)


def _client():
    if not all([settings.ODOO_URL, settings.ODOO_DB, settings.ODOO_USER, settings.ODOO_PASSWORD]):
        raise OdooError("Configuration Odoo incomplète.")
    try:
        uid = _proxy("/xmlrpc/2/common").authenticate(settings.ODOO_DB, settings.ODOO_USER, settings.ODOO_PASSWORD, {})
    except (OSError, xmlrpc.client.Error) as exc:
        raise OdooError(f"Odoo injoignable : {exc}") from exc
    if not uid:
        raise OdooError("Authentification Odoo échouée.")
    return uid, _proxy("/xmlrpc/2/object")


def send_invoice(payload: dict) -> dict:
    uid, models = _client()
    try:
        return _create_invoice(uid, models, payload)
    except (OSError, xmlrpc.client.Error) as exc:
        raise OdooError(f"Erreur Odoo : {exc}") from exc


def _create_invoice(uid, models, payload: dict) -> dict:
    partners = models.execute_kw(
        settings.ODOO_DB,
        uid,
        settings.ODOO_PASSWORD,
        "res.partner",
        "search",
        [[["name", "=", payload.get("fournisseur", "")]]],
        {"limit": 1},
    )
    if not partners:
        raise OdooError(f"Fournisseur introuvable : {payload.get('fournisseur')}")
    invoice_id = models.execute_kw(
        settings.ODOO_DB,
        uid,
        settings.ODOO_PASSWORD,
        "account.move",
        "create",
        [
            {
                "move_type": "in_invoice",
                "partner_id": partners[0],
                "ref": payload.get("numero_facture"),
                "invoice_date": payload.get("date_emission"),
                "invoice_date_due": payload.get("echeance"),
                "amount_untaxed": payload.get("montant_ht"),
                "amount_tax": payload.get("tva"),
                "amount_total": payload.get("montant_ttc"),
            }
        ],
    )
    return {"ok": True, "odoo_id": invoice_id}
