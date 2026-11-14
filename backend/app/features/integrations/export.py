import logging

import httpx

from app.core.database import SessionLocal
from app.core.outbound import UnsafeUrl, post_json
from app.core.tenant_context import tenant_scope
from app.features.audit import service as audit_service
from app.features.documents.models import Document, ValidationEvent
from app.features.integrations import errors as transmission_errors
from app.features.integrations.models import Integration, IntegrationDelivery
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
    """Webhook automatique à la validation (intégrations du MÊME tenant, avec « envoi automatique »)."""
    db = SessionLocal()
    try:
        doc = db.get(Document, doc_id)
        if not doc or doc.status not in ("valide", "integre"):
            return
        tid = doc.tenant_id
        with tenant_scope(tid):
            sent: list[str] = []
            targets = (
                db.query(Integration)
                .filter(Integration.tenant_id == tid, Integration.enabled.is_(True), Integration.auto_send.is_(True))
                .all()
            )
            for integ in targets:
                if not integ.url:
                    continue
                error = None
                try:
                    post_json(integ.url, build_payload(doc, integ.mapping))
                    sent.append(integ.name)
                except (httpx.HTTPError, UnsafeUrl) as exc:
                    error = transmission_errors.technical(exc)  # sans secret ; traduit à l'affichage
                db.add(
                    IntegrationDelivery(
                        tenant_id=tid,
                        integration_id=integ.id,
                        document_id=doc.id,
                        auto=True,
                        ok=error is None,
                        error=error,
                    )
                )
                if error:
                    log.warning("Envoi automatique vers %s échoué : %s", integ.name, error)
                    audit_service.log_action(
                        db,
                        None,
                        "integration.error",
                        "document",
                        doc.id,
                        {"cible": integ.name, "erreur": error[:200]},
                        tenant_id=tid,
                    )
            if sent:
                doc.status = "integre"
                db.add(
                    ValidationEvent(
                        tenant_id=tid,
                        document_id=doc.id,
                        user_id=None,
                        action="integration",
                        details={"cible": ", ".join(sent), "auto": True},
                    )
                )
                audit_service.log_action(
                    db,
                    None,
                    "document.integrate",
                    "document",
                    doc.id,
                    {"cible": ", ".join(sent), "auto": True},
                    tenant_id=tid,
                )
            db.commit()
    except Exception:
        log.exception("Envoi automatique du document %s en échec", doc_id)
        db.rollback()
    finally:
        db.close()
