"""Envoi d'un document validé vers une intégration — chemin unique (envoi manuel et envoi automatique).

1. données extraites du document ; 2. mapping actif de l'intégration ; 3. transformation (types, formats) ;
4. contrôle des champs obligatoires : en cas d'erreur, AUCUN appel à l'ERP, l'échec est enregistré ;
5. appel réel du système cible (Odoo XML-RPC, Dolibarr REST, ou POST JSON) ; 6. résultat enregistré dans
l'historique des envois (réussi ou non) et, en cas de succès, document marqué « intégré ».

Protection contre les doublons : un document déjà transmis avec succès à une intégration ne l'est plus, sauf
renvoi volontaire confirmé (force=True), historisé comme tel. Les envois d'un même document vers une même
intégration sont sérialisés (verrou du processus + verrou de transaction PostgreSQL), pour que deux demandes
simultanées ne puissent pas transmettre deux fois."""

import logging
import threading
from contextlib import contextmanager

import httpx
from sqlalchemy import text

from app.core.outbound import UnsafeUrl, post_json
from app.features.audit.service import log_action
from app.features.documents.models import Document, ValidationEvent
from app.features.integrations import connection, erp_schemas
from app.features.integrations import errors as transmission_errors
from app.features.integrations import transform as tf
from app.features.integrations.dolibarr import DolibarrError
from app.features.integrations.dolibarr import send_invoice as dolibarr_send
from app.features.integrations.models import Integration, IntegrationDelivery
from app.features.integrations.odoo import OdooError
from app.features.integrations.odoo import send_invoice as odoo_send

log = logging.getLogger("documind")


ALREADY_SENT = "Ce document a déjà été transmis à cette intégration."
NOT_ALLOWED = "Ce type de document n'est pas autorisé pour cette intégration."
# Données sensibles : jamais transmises sans autorisation explicite d'un administrateur, type par type
SENSITIVE_TYPES = {"cv", "releve_bancaire", "bulletin_de_paie", "attestation_de_travail",
                   "autorisation_d_ordre_de_virement", "note_de_frais"}  # fmt: skip
SENSITIVE_BLOCK = (
    "Transmission bloquée pour des raisons de sécurité : ce document contient des données personnelles ou "
    "financières sensibles. Un administrateur doit autoriser explicitement ce type de document pour cette intégration."
)
NO_FIELDS = (
    "Transmission bloquée pour des raisons de sécurité : aucun champ autorisé n'est configuré pour cette "
    "intégration. Le document complet n'est jamais transmis ; choisissez les champs à envoyer "
    "(Configurer › Correspondances)."
)
_LOCKS: dict[tuple[int, int], threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()
_PG_NAMESPACE = 7_310_000_000_000_000  # espace des clés de verrou (distinct de celui du journal d'audit)


@contextmanager
def _exclusive(db, integ_id: int, doc_id: int):
    """Un seul envoi à la fois pour un couple (intégration, document).

    Verrou du processus (requêtes parallèles d'un même serveur) puis verrou de transaction PostgreSQL (plusieurs
    processus ou serveurs) : libéré à la fin de la transaction, c'est-à-dire une fois l'envoi enregistré."""
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault((integ_id, doc_id), threading.Lock())
    with lock:
        if db.get_bind().dialect.name == "postgresql":
            key = _PG_NAMESPACE + integ_id * 1_000_000_000 + doc_id
            db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": key})
        yield


def allowed_types(integ: Integration) -> set[str]:
    """Types acceptés : ceux choisis par l'administrateur, plus le type du modèle associé s'il existe."""
    types = {t for t in (integ.doc_types or []) if t}
    if integ.template is not None and integ.template.doc_type:
        types.add(integ.template.doc_type)
    return types


def is_allowed(integ: Integration, doc: Document) -> bool:
    return doc.doc_type in allowed_types(integ)


def is_sensitive(doc: Document) -> bool:
    """Catégorie sensible : type listé, ou document reconnu comme RH par la taxonomie RH existante."""
    if doc.doc_type in SENSITIVE_TYPES:
        return True
    from app.features.hr import taxonomy

    values = {f.name: f.value for f in doc.fields}
    return taxonomy.classify(doc.doc_type, doc.doc_type_label, doc.filename, doc.ocr_text or "", values) is not None


def sensitive_block(integ: Integration, doc: Document) -> dict | None:
    if is_sensitive(doc) and doc.doc_type not in (integ.sensitive_types or []):
        return {"message": SENSITIVE_BLOCK, "code": "donnees_sensibles"}
    return None


# ─── Sens d'une facture : client (émise par l'organisation) ou fournisseur (reçue) ───
# Connecteurs qui ne créent QUE des factures fournisseurs (Odoo in_invoice, Dolibarr /supplierinvoices).
SUPPLIER_ONLY = ("odoo", "dolibarr")
ISSUER_FIELDS = ("fournisseur", "emetteur", "societe", "raison_sociale", "nif_fournisseur")
CUSTOMER_FIELDS = ("client", "nom_client", "nif_client")
CLIENT_INVOICE = (
    "Facture client : elle est émise par votre organisation. Ce connecteur crée uniquement des factures "
    "fournisseurs ; l'envoi est bloqué pour éviter une écriture comptable incorrecte."
)
UNCERTAIN = "Sens de la facture incertain (client ou fournisseur) : envoi bloqué pour vérification."


def invoice_direction(doc: Document) -> tuple[str, str | None]:
    """(« client » | « fournisseur » | « incertain », motif). Jamais « fournisseur » par défaut : l'organisation
    (FINANCE_OWN_NAMES : noms ou NIF) doit apparaître comme cliente, et pas comme émettrice."""
    from app.features.finance import classify as fc

    if not fc.own_names():
        return "incertain", "votre organisation n'est pas configurée (réglage FINANCE_OWN_NAMES : nom ou NIF)."
    values = {f.name: f.value for f in doc.fields if (f.value or "").strip()}
    issuer = fc.is_own(*(values.get(k) for k in ISSUER_FIELDS))
    customer = fc.is_own(*(values.get(k) for k in CUSTOMER_FIELDS))
    if issuer and not customer:
        return "client", None
    if customer and not issuer:
        return "fournisseur", None
    if issuer and customer:
        return "incertain", "votre organisation apparaît à la fois comme émetteur et comme client."
    return "incertain", "votre organisation n'apparaît ni comme émetteur ni comme client de cette facture."


def direction_block(integ: Integration, doc: Document) -> dict | None:
    """Motif de blocage d'une facture vers un connecteur « factures fournisseurs », sinon None. Les autres
    connecteurs et les autres types de documents ne sont pas concernés."""
    if integ.kind not in SUPPLIER_ONLY or doc.doc_type != "facture":
        return None
    direction, why = invoice_direction(doc)
    if direction == "fournisseur":
        return None
    if direction == "client":
        return {"message": CLIENT_INVOICE, "code": "facture_client"}
    return {"message": f"{UNCERTAIN} Motif : {why}", "code": "sens_incertain"}


def last_success(db, integ: Integration, doc: Document) -> IntegrationDelivery | None:
    return (
        db.query(IntegrationDelivery)
        .filter(
            IntegrationDelivery.integration_id == integ.id,
            IntegrationDelivery.document_id == doc.id,
            IntegrationDelivery.ok.is_(True),
        )
        .order_by(IntegrationDelivery.id.desc())
        .first()
    )


class DeliveryFailed(Exception):
    def __init__(self, status: int, detail: dict):
        super().__init__(detail.get("message"))
        self.status, self.detail = status, detail


def erp_of(integ: Integration) -> str:
    return erp_schemas.KIND_ERP.get(integ.kind, "generique")


def rows_of(integ: Integration) -> list[dict]:
    return tf.normalize_rows(erp_of(integ), integ.mapping_rows or [])


# ─── Contenu exploitable : jamais de transmission « réussie » d'un document sans donnée métier ───
EMPTY_CONTENT = "Le document ne contient pas assez d'informations à transmettre (aucune donnée métier renseignée)."
# Clés techniques : identifient ou décrivent l'envoi, ne constituent pas à elles seules une donnée métier
TECHNICAL_KEYS = {"id", "uuid", "document_id", "type", "doc_type", "fichier", "filename", "statut", "status",
                  "confiance", "risque", "valide_le", "created_at", "move_type"}  # fmt: skip


def _useful(value) -> bool:
    """Valeur exploitable : texte non vide, nombre, ou structure contenant au moins une valeur exploitable."""
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, dict):
        return any(_useful(v) for v in value.values())
    if isinstance(value, list | tuple | set):
        return any(_useful(v) for v in value)
    return True  # nombres et booléens : valeurs réelles


def business_data(content) -> dict:
    """Données métier exploitables d'un contenu à transmettre (clés techniques et valeurs vides exclues)."""
    if not isinstance(content, dict):
        return {}  # [], None ou autre : rien d'exploitable
    return {k: v for k, v in content.items() if str(k).lower() not in TECHNICAL_KEYS and _useful(v)}


def _require_content(result: dict, content) -> dict:
    """Marque l'aperçu « non prêt » si le contenu ne porte aucune donnée métier."""
    if result["ready"] and not business_data(content):
        result["ready"] = False
        result["errors"] = [*result["errors"], {"target": None, "source": None, "message": EMPTY_CONTENT,
                                                 "code": "contenu_vide"}]  # fmt: skip
    return result


def preview(doc: Document, integ: Integration) -> dict:
    """Transformation sans envoi : valeurs converties, erreurs par champ, et données qui seraient envoyées."""
    erp, rows = erp_of(integ), rows_of(integ)
    if not rows:  # sans liste de champs autorisés, rien n'est transmis (jamais le document complet)
        generic = erp == "generique"
        none = {"target": None, "source": None, "code": "champs_non_configures" if generic else "mapping_absent",
                "message": NO_FIELDS if generic else "Aucun mapping configuré pour cette intégration."}  # fmt: skip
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
    out = {"erp": erp, "mapped": True, **result, "ready": not result["errors"], "payload": payload}
    return _require_content(out, v)  # avec mapping : les valeurs issues du document, hors constantes du connecteur


def deliver(
    db, integ: Integration, doc: Document, user_id: int | None, auto: bool = False, force: bool = False
) -> dict:
    """Envoie le document ; lève DeliveryFailed en cas d'échec (enregistré dans l'historique) ou de doublon
    (409, rien n'est envoyé ni enregistré). force=True : renvoi volontaire, jamais utilisé par l'envoi automatique."""
    if not is_allowed(integ, doc):  # avant tout : ni transmission, ni ligne d'historique
        raise DeliveryFailed(422, {"message": NOT_ALLOWED, "code": "type_non_autorise", "doc_type": doc.doc_type})
    if block := sensitive_block(integ, doc):  # données sensibles non autorisées explicitement
        raise DeliveryFailed(422, block)
    if block := direction_block(integ, doc):  # facture client ou sens incertain : rien n'est transmis
        raise DeliveryFailed(422, block)
    with _exclusive(db, integ.id, doc.id):
        prior = last_success(db, integ, doc)
        if prior is not None and not force:
            raise DeliveryFailed(
                409,
                {
                    "message": ALREADY_SENT,
                    "code": "deja_transmis",
                    "derniere_transmission": prior.created_at.isoformat() if prior.created_at else None,
                    "erp_id": prior.erp_id,
                },
            )
        return _deliver(db, integ, doc, user_id, auto, resend=prior is not None)


def _deliver(db, integ: Integration, doc: Document, user_id: int | None, auto: bool, resend: bool) -> dict:
    tid = doc.tenant_id
    error: str | None = None
    result: dict | None = None
    status, detail = 502, {}
    p = preview(doc, integ)
    if not p["ready"]:
        coded = next((e for e in p["errors"] if e.get("code") in ("contenu_vide", "champs_non_configures")), None)
        fields = sorted({e["target"] for e in p["errors"] if e.get("target")})  # noms de champs, jamais de valeurs
        error = (coded["message"] if coded else f"Données invalides : {', '.join(fields) or 'voir le mapping'}")[:500]
        status = 422
        detail = {"message": coded["message"] if coded else
                  "Envoi bloqué : le document ne respecte pas le mapping de l'intégration.",
                  "code": coded["code"] if coded else "mapping_invalide", "errors": p["errors"]}  # fmt: skip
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
    erp_id = result.get("erp_id") if result else None
    db.add(IntegrationDelivery(tenant_id=tid, integration_id=integ.id, document_id=doc.id, user_id=user_id,
                               auto=auto, ok=error is None, error=error, resend=resend,
                               erp_id=str(erp_id)[:100] if erp_id not in (None, "") else None))  # fmt: skip
    if error:
        log_action(db, user_id, "integration.error", "document", doc.id,
                   {"cible": integ.name, "erreur": error[:200], "auto": auto, "renvoi": resend},
                   tenant_id=tid)  # fmt: skip
        db.commit()
        raise DeliveryFailed(status, detail)
    doc.status = "integre"
    details = {
        "cible": integ.name,
        "auto": auto,
        "erp_id": result.get("erp_id"),
        "avertissements": result.get("warnings"),
        "renvoi": resend,
    }
    db.add(ValidationEvent(tenant_id=tid, document_id=doc.id, user_id=user_id, action="integration", details=details))
    log_action(
        db,
        user_id,
        "document.integrate",
        "document",
        doc.id,
        {"cible": integ.name, "auto": auto, "renvoi": resend},
        tenant_id=tid,
    )
    db.commit()
    return {**result, "integration": integ.name}
