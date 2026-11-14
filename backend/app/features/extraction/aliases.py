"""Règles de mapping de champs : ramène les noms variants aux noms standards."""

import difflib
import re
import time
import unicodedata

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.tenant_context import get_tenant, require_tenant
from app.features.extraction.doctypes import EXTRA_TYPES
from app.features.integrations.mapping import _tokens

CANON = {
    "facture": [
        "fournisseur",
        "numero_facture",
        "date_emission",
        "echeance",
        "montant_ht",
        "tva",
        "montant_ttc",
        "devise",
        "numero_commande",
        "iban",
        "quantite",
        "prix_unitaire",
    ],
    "bon_commande": ["fournisseur", "numero_commande", "date", "montant_ttc", "quantite", "prix_unitaire"],
    "bon_livraison": ["fournisseur", "numero_livraison", "numero_commande", "date", "montant_ttc", "quantite"],
    "contrat": ["parties", "objet", "date_debut", "date_fin", "montant"],
    "cv": ["nom", "email", "telephone", "competences"],
    "recu": ["commercant", "date", "montant_ttc"],
}
CANON.update(EXTRA_TYPES)
ALL = {n for names in CANON.values() for n in names}
BUILTIN = {
    "total_ttc": "montant_ttc",
    "montant_total": "montant_ttc",
    "total": "montant_ttc",
    "ttc": "montant_ttc",
    "total_amount": "montant_ttc",
    "montant_toutes_taxes": "montant_ttc",
    "total_ht": "montant_ht",
    "montant_hors_taxe": "montant_ht",
    "net_amount": "montant_ht",
    "montant_tva": "tva",
    "vat": "tva",
    "taxe": "tva",
    "supplier": "fournisseur",
    "supplier_name": "fournisseur",
    "vendor": "fournisseur",
    "emetteur": "fournisseur",
    "nom_fournisseur": "fournisseur",
    "societe": "fournisseur",
    "numero_de_facture": "numero_facture",
    "num_facture": "numero_facture",
    "n_facture": "numero_facture",
    "invoice_number": "numero_facture",
    "invoice_no": "numero_facture",
    "date_facture": "date_emission",
    "invoice_date": "date_emission",
    "date_d_emission": "date_emission",
    "date_echeance": "echeance",
    "due_date": "echeance",
    "date_d_echeance": "echeance",
    "bon_de_commande": "numero_commande",
    "numero_de_commande": "numero_commande",
    "po_number": "numero_commande",
    "num_commande": "numero_commande",
    "numero_bon_de_livraison": "numero_livraison",
    "numero_de_livraison": "numero_livraison",
    "currency": "devise",
    "monnaie": "devise",
    "qte": "quantite",
    "quantity": "quantite",
    "unit_price": "prix_unitaire",
    "pu": "prix_unitaire",
    "merchant": "commercant",
    "magasin": "commercant",
    "phone": "telephone",
    "tel": "telephone",
    "mail": "email",
    "e_mail": "email",
    "skills": "competences",
    "bank": "banque",
    "bank_name": "banque",
    "nom_de_la_banque": "banque",
    "etablissement": "banque",
    "account_holder": "titulaire",
    "titulaire_du_compte": "titulaire",
    "holder": "titulaire",
    "opening_balance": "solde_initial",
    "solde_precedent": "solde_initial",
    "ancien_solde": "solde_initial",
    "solde_d_ouverture": "solde_initial",
    "closing_balance": "solde_final",
    "nouveau_solde": "solde_final",
    "solde_de_cloture": "solde_final",
    "total_debit": "total_debits",
    "debits": "total_debits",
    "total_credit": "total_credits",
    "credits": "total_credits",
    "period_start": "date_debut",
    "period_end": "date_fin",
    "date_de_debut": "date_debut",
    "date_de_fin": "date_fin",
    "title": "intitule",
    "titre": "intitule",
    "objet_du_formulaire": "intitule",
    "reference": "numero_dossier",
    "numero_de_dossier": "numero_dossier",
    "dossier": "numero_dossier",
    "name": "nom",
    "full_name": "nom",
    "nom_complet": "nom",
}
_cache: dict[int, tuple[float, dict[str, str]]] = {}  # tenant_id → (horodatage, alias appris)


def key(name: str) -> str:
    # Accents retirés avant le filtrage : « bénéficiaire » → beneficiaire (et non b_n_ficiaire)
    s = unicodedata.normalize("NFKD", str(name).strip().lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def _type_key(doc_type) -> str:
    s = unicodedata.normalize("NFKD", str(doc_type or "")).encode("ascii", "ignore").decode()
    return key(s)


def _learned() -> dict[str, str]:
    """Alias appris du tenant courant (cache 60 s par tenant). Sans tenant : aucun alias appris."""
    tid = get_tenant()
    if tid is None:
        return {}
    cached = _cache.get(tid)
    if cached and time.time() - cached[0] < 60:
        return cached[1]
    data = cached[1] if cached else {}
    try:
        from app.core.database import SessionLocal
        from app.features.extraction.models import FieldAlias

        with SessionLocal() as db:
            data = {a.alias: a.canonical for a in db.query(FieldAlias).filter(FieldAlias.tenant_id == tid)}
    except Exception:
        pass
    _cache[tid] = (time.time(), data)
    return data


def invalidate() -> None:
    _cache.clear()
    try:
        from app.features.integrations import ml_mapping as ml_mapping_service

        ml_mapping_service.invalidate()
    except Exception:
        pass


def _filled(item) -> bool:
    v = item.get("value") if isinstance(item, dict) else item
    return v not in (None, "")


def apply(doc_type: str, fields):
    if not isinstance(fields, dict):
        return fields
    table = {**BUILTIN, **_learned()}
    tk = _type_key(doc_type)
    # Type reconnu par l'IA (ordre de virement…) : noms gardés tels quels, les alias visent les types connus
    allowed = set(CANON.get(tk, ALL if tk in ("", "autre", "inconnu") else ()))
    out: dict = {}
    for name, item in fields.items():
        k = key(name)
        target = k if k in allowed else table.get(k, k)
        if target not in allowed:
            target = k
        if target in out and _filled(out[target]):
            continue
        out[target] = item
    return out


def suggest(db: Session) -> list[dict]:
    from app.features.documents.models import Document, ExtractionField

    tid = require_tenant()
    known = set(BUILTIN) | set(_learned())
    rows = (
        db.query(Document.doc_type, ExtractionField.name, func.count(ExtractionField.id))
        .select_from(ExtractionField)
        .join(Document, Document.id == ExtractionField.document_id)
        .filter(Document.tenant_id == tid, ExtractionField.tenant_id == tid)
        .group_by(Document.doc_type, ExtractionField.name)
        .all()
    )
    out, seen = [], set()
    for doc_type, name, count in rows:
        if doc_type not in CANON or name in CANON[doc_type] or count < 2 or key(name) in known or name in seen:
            continue
        tt, best = _tokens(name), ("", 0.0)
        for c in CANON[doc_type]:
            ct = _tokens(c)
            jac = len(tt & ct) / len(tt | ct) if tt | ct else 0.0
            ratio = difflib.SequenceMatcher(None, "_".join(sorted(tt)), "_".join(sorted(ct))).ratio()
            score = 0.7 * jac + 0.3 * ratio
            if score > best[1]:
                best = (c, score)
        if best[1] >= 0.45:
            seen.add(name)
            out.append(
                {
                    "alias": key(name),
                    "canonical": best[0],
                    "doc_type": doc_type,
                    "count": count,
                    "score": round(best[1], 2),
                }
            )
    return sorted(out, key=lambda r: -r["count"])
