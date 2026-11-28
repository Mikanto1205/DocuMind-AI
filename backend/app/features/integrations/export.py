import logging

from app.core.database import SessionLocal
from app.core.tenant_context import tenant_scope
from app.features.documents.models import Document
from app.features.integrations.models import Integration
from app.features.rules.service import to_number

log = logging.getLogger("documind")
NUMERIC = {"montant_ht", "tva", "montant_ttc", "montant"}
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def build_payload(doc: Document, mapping: dict | None = None) -> dict:
    data: dict = {}
    for f in doc.fields:
        v = f.value
        if f.name in NUMERIC and v:
            n = to_number(v)
            v = int(n) if n is not None and n.is_integer() else n
        data[f.name] = v
    if mapping:  # schéma cible du système (ERP/CRM) : {champ_cible: champ_source}
        return {"id": str(doc.uuid), "type": doc.doc_type, **{t: data.get(s) for t, s in mapping.items() if s}}
    payload = {
        "id": str(doc.uuid),  # identifiant public : stable pour l'ERP, sans révéler le volume de documents
        "type": doc.doc_type,
        "fichier": doc.filename,
        "statut": doc.status,
        "confiance": doc.global_confidence,
        "risque": doc.fraud_score,
        "valide_le": doc.validated_at.isoformat() if doc.validated_at else None,
        **data,
    }
    if doc.structured:  # ajout : les anciens consommateurs ignorent cette clé ; telle qu'extraite, avant correction
        payload["donnees_structurees"] = doc.structured
    return payload


def spreadsheet_safe(value):
    """Neutralise l'injection de formules CSV/Excel (OWASP) : une valeur extraite d'un document
    commençant par = + - @ serait exécutée comme formule à l'ouverture du fichier."""
    if isinstance(value, str) and value.startswith(FORMULA_START):
        return "'" + value
    return value


def push_to_integrations(doc_id: int) -> None:
    """Envoi automatique à la validation : intégrations du MÊME tenant, actives, avec « envoi automatique ».
    Même chemin que l'envoi manuel (mapping, contrôles, historique) : delivery.deliver."""
    from app.features.integrations.delivery import (
        DeliveryFailed,
        deliver,
        direction_block,
        is_allowed,
        sensitive_block,
    )

    db = SessionLocal()
    try:
        doc = db.get(Document, doc_id)
        if not doc or doc.status not in ("valide", "integre"):
            return
        tid = doc.tenant_id
        with tenant_scope(tid):
            targets = (
                db.query(Integration)
                .filter(Integration.tenant_id == tid, Integration.enabled.is_(True), Integration.auto_send.is_(True))
                .all()
            )
            for integ in targets:
                if not is_allowed(integ, doc):  # type non autorisé : jamais transmis automatiquement
                    log.info("Envoi automatique vers %s ignoré : type %s non autorisé", integ.name, doc.doc_type)
                    continue
                if block := sensitive_block(integ, doc):  # données sensibles non autorisées : jamais transmises
                    log.info("Envoi automatique vers %s ignoré : %s", integ.name, block["code"])
                    continue
                if block := direction_block(integ, doc):  # facture client ou sens incertain : jamais transmise
                    log.info("Envoi automatique vers %s ignoré : %s", integ.name, block["code"])
                    continue
                try:
                    deliver(db, integ, doc, None, auto=True)
                except DeliveryFailed as exc:
                    log.warning("Envoi automatique vers %s échoué : %s", integ.name, exc)
    except Exception:
        log.exception("Envoi automatique du document %s en échec", doc_id)
        db.rollback()
    finally:
        db.close()
