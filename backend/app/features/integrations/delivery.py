"""Envoi d'un document validé vers une intégration — chemin unique (envoi manuel et envoi automatique).

1. données extraites du document ; 2. mapping actif de l'intégration ; 3. transformation (types, formats) ;
4. contrôle des champs obligatoires : en cas d'erreur, AUCUN appel à l'ERP, l'échec est enregistré ;
5. appel réel du système cible (Odoo XML-RPC, Dolibarr REST, ou POST JSON) ; 6. résultat enregistré dans
l'historique des envois (réussi ou non) et, en cas de succès, document marqué « intégré »."""

import logging

import httpx

from app.core.outbound import UnsafeUrl, post_json
from app.features.audit.service import log_action
from app.features.documents.models import Document, ValidationEvent
from app.features.integrations import connection, erp_schemas
from app.features.integrations import errors as transmission_errors
from app.features.integrations import transform as tf
from app.features.integrations.dolibarr import DolibarrError
from app.features.integrations.dolibarr import send_invoice as dolibarr_send
from app.features.integrations.export import build_payload
from app.features.integrations.models import Integration, IntegrationDelivery
from app.features.integrations.odoo import OdooError
from app.features.integrations.odoo import send_invoice as odoo_send

log = logging.getLogger("documind")


class DeliveryFailed(Exception):
    def __init__(self, status: int, detail: dict):
        super().__init__(detail.get("message"))
        self.status, self.detail = status, detail


def erp_of(integ: Integration) -> str:
    return erp_schemas.KIND_ERP.get(integ.kind, "generique")


def rows_of(integ: Integration) -> list[dict]:
    return tf.normalize_rows(erp_of(integ), integ.mapping_rows or [])


def preview(doc: Document, integ: Integration) -> dict:
    """Transformation sans envoi : valeurs converties, erreurs par champ, et données qui seraient envoyées."""
    erp, rows = erp_of(integ), rows_of(integ)
    if not rows:
        if erp == "generique":  # sans mapping : format standard DocuMind (comportement historique)
            return {"erp": erp, "mapped": False, "values": {}, "errors": [], "missing": [], "ready": True,
                    "payload": build_payload(doc)}  # fmt: skip
        none = {"target": None, "source": None, "message": "Aucun mapping configuré pour cette intégration."}
        return {"erp": erp, "mapped": False, "values": {}, "missing": [], "ready": False, "payload": None,
                "errors": [none]}  # fmt: skip
    result = tf.transform(doc, rows)
    v = result["values"]
    if erp == "odoo":
        payload = {
            "model": "account.move",
            "values": {"move_type": "in_invoice", **{k: x for k, x in v.items() if "." not in k}},
            "invoice_line": {k.removeprefix("line."): x for k, x in v.items() if k.startswith("line.")},
            "controle": {k.removeprefix("control."): x for k, x in v.items() if k.startswith("control.")},
        }
    elif erp == "dolibarr":
        payload = {
            "supplierinvoice": {k: x for k, x in v.items() if "." not in k},
            "line": {k.removeprefix("line."): x for k, x in v.items() if k.startswith("line.")},
            "controle": {k.removeprefix("control."): x for k, x in v.items() if k.startswith("control.")},
        }
    else:
        payload = {"id": str(doc.uuid), "type": doc.doc_type, **v}
    return {"erp": erp, "mapped": True, **result, "ready": not result["errors"], "payload": payload}


def deliver(db, integ: Integration, doc: Document, user_id: int | None, auto: bool = False) -> dict:
    """Envoie le document ; lève DeliveryFailed (enregistré dans l'historique) en cas d'échec."""
    tid = doc.tenant_id
    error: str | None = None
    result: dict | None = None
    status, detail = 502, {}
    p = preview(doc, integ)
    if not p["ready"]:
        problems = "; ".join(f"{e['target']} : {e['message']}" if e["target"] else e["message"] for e in p["errors"])
        error = f"Données invalides : {problems}"[:500]
        status = 422
        detail = {"message": "Envoi bloqué : le document ne respecte pas le mapping de l'intégration.",
                  "errors": p["errors"]}  # fmt: skip
    else:
        try:
            if integ.kind == "odoo":
                result = odoo_send(p["values"], connection.params(integ))
            elif integ.kind == "dolibarr":
                result = dolibarr_send(p["values"], connection.params(integ))
            else:
                if not integ.url:
                    raise UnsafeUrl("Intégration non configurée : adresse de réception absente")
                post_json(integ.url, p["payload"])
                result = {"ok": True, "erp": "json", "warnings": []}
        except (OdooError, DolibarrError, UnsafeUrl, httpx.HTTPError, ValueError) as exc:
            error = transmission_errors.technical(exc)
            info = transmission_errors.describe(error)
            status = 400 if isinstance(exc, UnsafeUrl) else 502
            detail = {"message": f"{info['statut']} : {info['message']}", "statut": info["statut"]}
            log.warning("Envoi vers %s en échec : %s", integ.name, error)
    db.add(IntegrationDelivery(tenant_id=tid, integration_id=integ.id, document_id=doc.id, user_id=user_id,
                               auto=auto, ok=error is None, error=error))  # fmt: skip
    if error:
        log_action(db, user_id, "integration.error", "document", doc.id,
                   {"cible": integ.name, "erreur": error[:200], "auto": auto}, tenant_id=tid)  # fmt: skip
        db.commit()
        raise DeliveryFailed(status, detail)
    doc.status = "integre"
    details = {
        "cible": integ.name,
        "auto": auto,
        "erp_id": result.get("erp_id"),
        "avertissements": result.get("warnings"),
    }
    db.add(ValidationEvent(tenant_id=tid, document_id=doc.id, user_id=user_id, action="integration", details=details))
    log_action(
        db, user_id, "document.integrate", "document", doc.id, {"cible": integ.name, "auto": auto}, tenant_id=tid
    )
    db.commit()
    return {**result, "integration": integ.name}
