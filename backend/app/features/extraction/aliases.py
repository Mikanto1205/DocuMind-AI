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


_cache: dict[int, tuple[float, dict[str, tuple[str, int]]]] = {}  # tenant → (horodatage, alias → (champ, règle))

# Champs standards regroupés pour la saisie (un champ n'appartient qu'à un groupe ; le reste : « Autres champs »)
CATEGORIES = [
    ("Champs communs", ["date_emission", "date", "fournisseur", "commercant", "devise", "objet", "intitule"]),
    ("Champs financiers", ["montant_ht", "tva", "montant_ttc", "montant", "echeance", "quantite", "prix_unitaire"]),
    ("Facturation et commandes", ["numero_facture", "numero_commande", "numero_livraison", "iban"]),
    ("Banque", ["banque", "titulaire", "solde_initial", "solde_final", "total_debits", "total_credits"]),
    ("Contrats et périodes", ["parties", "date_debut", "date_fin"]),
    ("Personnes (CV, formulaires)", ["nom", "email", "telephone", "competences", "numero_dossier"]),
]
# Notions opposées : un nom contenant l'une ne peut pas désigner un champ contenant l'autre (montant HT ≠ TTC)
OPPOSITES = [
    ({"ht", "hors"}, {"ttc", "toutes"}),
    ({"debut", "start", "ouverture", "initial", "precedent", "ancien"}, {"fin", "end", "cloture", "final", "nouveau"}),
    ({"debit", "debits"}, {"credit", "credits"}),
    ({"emission"}, {"echeance", "due", "limite"}),
    ({"commande", "po", "order"}, {"livraison", "delivery", "facture", "invoice"}),
    ({"livraison", "delivery"}, {"facture", "invoice"}),
    ({"unitaire", "unit"}, {"total", "ttc", "global"}),
    ({"tva", "vat"}, {"ttc", "ht", "total", "global"}),  # « taxe » seul est ambigu (« hors taxe »)
]
_AMOUNT = {"montant_ht", "tva", "montant_ttc", "montant", "prix_unitaire", "solde_initial", "solde_final",
           "total_debits", "total_credits"}  # fmt: skip
_DATE = {"date_emission", "date", "echeance", "date_debut", "date_fin"}


def key(name: str) -> str:
    # Accents retirés avant le filtrage : « bénéficiaire » → beneficiaire (et non b_n_ficiaire)
    s = unicodedata.normalize("NFKD", str(name).strip().lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def _type_key(doc_type) -> str:
    s = unicodedata.normalize("NFKD", str(doc_type or "")).encode("ascii", "ignore").decode()
    return key(s)


def categories() -> list[dict]:
    """Champs standards groupés pour la saisie, uniquement ceux réellement connus."""
    used, out = set(), []
    for label, names in CATEGORIES:
        fields = [n for n in names if n in ALL and n not in used]
        used.update(fields)
        if fields:
            out.append({"label": label, "fields": fields})
    rest = sorted(ALL - used)
    if rest:
        out.append({"label": "Autres champs", "fields": rest})
    return out


def applies_to(canonical: str) -> list[str]:
    """Types de documents dont ce champ standard fait partie : la correspondance ne s'applique qu'à eux."""
    return sorted(t for t, names in CANON.items() if canonical in names)


def _words(name: str) -> set[str]:
    return set(key(name).split("_")) - {""}


def conflict_reason(alias: str, canonical: str) -> str | None:
    """Motif de refus d'une correspondance sémantiquement incorrecte ; None si elle est acceptable."""
    alias, canonical = key(alias), key(canonical)
    if len(alias) < 2:
        return "Le nom alternatif doit contenir au moins deux caractères (lettres ou chiffres)."
    if canonical not in ALL:
        return f"« {canonical} » n'est pas un champ standard."
    if alias == canonical:
        return "Le nom alternatif est déjà le nom du champ standard."
    if alias in ALL:
        return f"« {alias} » est lui-même un champ standard distinct : il ne peut pas être ramené à « {canonical} »."
    if alias in BUILTIN and BUILTIN[alias] != canonical:
        return f"« {alias} » est déjà associé à « {BUILTIN[alias]} » par une correspondance intégrée."
    a, c = _words(alias), _words(canonical)
    for left, right in OPPOSITES:
        if (a & left and c & right) or (a & right and c & left):
            terms = ", ".join(sorted((a | c) & (left | right)))
            return f"« {alias} » et « {canonical} » désignent des notions différentes ({terms})."
    return None


def _value_fit(canonical: str, values: list) -> float | None:
    """Part des valeurs observées compatibles avec la nature du champ (date, montant, e-mail…) ; None : non jugé."""
    from app.features.rules.service import parse_date, to_number

    vals = [str(v) for v in values if v][:10]
    if not vals:
        return None
    if canonical in _DATE:
        ok = [parse_date(v) is not None for v in vals]
    elif canonical in _AMOUNT:
        ok = [to_number(v) is not None for v in vals]
    elif canonical == "email":
        ok = ["@" in v for v in vals]
    elif canonical == "iban":
        ok = [len(re.sub(r"\s", "", v)) >= 14 and v.strip()[:2].isalpha() for v in vals]
    elif canonical == "telephone":
        ok = [len(re.sub(r"\D", "", v)) >= 7 for v in vals]
    else:
        return None
    return sum(ok) / len(ok)


def _learned() -> dict[str, tuple[str, int]]:
    """Correspondances VALIDÉES du tenant courant (cache 60 s). Proposées, refusées, désactivées : jamais appliquées."""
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
            rows = db.query(FieldAlias).filter(FieldAlias.tenant_id == tid, FieldAlias.status == "validee")
            data = {a.alias: (a.canonical, a.id) for a in rows}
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
    """Ramène les noms variants aux champs standards du type de document.

    Un champ renommé garde sa trace : « source_name » (nom lu) et « alias_rule » (id de la règle, 0 = intégrée).
    La valeur n'est jamais modifiée. Seules les correspondances validées et prévues pour ce type s'appliquent."""
    if not isinstance(fields, dict):
        return fields
    learned = _learned()
    tk = _type_key(doc_type)
    # Type reconnu par l'IA (ordre de virement…) : noms gardés tels quels, les alias visent les types connus
    allowed = set(CANON.get(tk, ALL if tk in ("", "autre", "inconnu") else ()))
    out: dict = {}
    for name, item in fields.items():
        k = key(name)
        rule = None
        if k in allowed:
            target = k
        elif k in learned:
            target, rule = learned[k]
        elif k in BUILTIN:
            target, rule = BUILTIN[k], 0
        else:
            target = k
        if target not in allowed:
            target, rule = k, None
        if target in out and _filled(out[target]):
            continue
        if rule is not None and target != k:
            item = dict(item) if isinstance(item, dict) else {"value": item}
            item.setdefault("source_name", k)  # déjà harmonisé une première fois : nom d'origine conservé
            item.setdefault("alias_rule", rule)
        out[target] = item
    return out


def suggest(db: Session) -> list[dict]:
    """Correspondances candidates : noms non standards vus au moins deux fois, rapprochés d'un champ standard du
    même type par la similarité des noms et la nature des valeurs observées. Exclut les noms déjà décidés."""
    from app.features.documents.models import Document, ExtractionField
    from app.features.extraction.models import FieldAlias

    tid = require_tenant()
    decided = {
        a for (a,) in db.query(FieldAlias.alias).filter(FieldAlias.tenant_id == tid, FieldAlias.status != "proposee")
    }
    known = set(BUILTIN) | decided
    rows = (
        db.query(Document.doc_type, ExtractionField.name, func.count(ExtractionField.id))
        .select_from(ExtractionField)
        .join(Document, Document.id == ExtractionField.document_id)
        .filter(Document.tenant_id == tid, ExtractionField.tenant_id == tid)
        .group_by(Document.doc_type, ExtractionField.name)
        .all()
    )
    out: dict[str, dict] = {}
    for doc_type, name, count in rows:
        k = key(name)
        if doc_type not in CANON or k in ALL or count < 2 or k in known:
            continue
        tt, best = _tokens(name), ("", 0.0)
        for c in CANON[doc_type]:
            if conflict_reason(k, c):
                continue
            ct = _tokens(c)
            jac = len(tt & ct) / len(tt | ct) if tt | ct else 0.0
            ratio = difflib.SequenceMatcher(None, "_".join(sorted(tt)), "_".join(sorted(ct))).ratio()
            score = 0.7 * jac + 0.3 * ratio
            if score > best[1]:
                best = (c, score)
        if best[1] < 0.45:
            continue
        values = [
            v
            for (v,) in db.query(ExtractionField.value)
            .join(Document, Document.id == ExtractionField.document_id)
            .filter(ExtractionField.tenant_id == tid, ExtractionField.name == name, Document.doc_type == doc_type)
            .limit(10)
        ]
        fit = _value_fit(best[0], values)
        if fit is not None and fit < 0.5:
            continue  # nom proche mais valeurs d'une autre nature (texte pour une date…) : pas proposé
        confidence = best[1] if fit is None else 0.6 * best[1] + 0.4 * fit
        prev = out.get(k)
        if prev is None:
            out[k] = {"alias": k, "canonical": best[0], "doc_type": doc_type, "count": count,
                      "score": round(confidence, 2)}  # fmt: skip
        else:
            prev["count"] += count
    return sorted(out.values(), key=lambda r: (-r["count"], -r["score"]))


def refresh_proposals(db: Session) -> None:
    """Enregistre les correspondances candidates comme propositions (statut « proposee »), met à jour leurs
    occurrences et leur confiance, et retire celles qui ne sont plus observées. Aucune n'est validée ici."""
    from app.features.extraction.models import FieldAlias

    tid = require_tenant()
    found = {s["alias"]: s for s in suggest(db)}
    pending = {
        a.alias: a
        for a in db.query(FieldAlias).filter(FieldAlias.tenant_id == tid, FieldAlias.status == "proposee").all()
    }
    for alias, row in pending.items():
        if alias not in found:
            db.delete(row)
    for alias, s in found.items():
        row = pending.get(alias)
        if row is None:
            row = FieldAlias(tenant_id=tid, alias=alias, status="proposee", source="suggestion")
            db.add(row)
        row.canonical, row.doc_type = s["canonical"], s["doc_type"]
        row.occurrences, row.confidence = s["count"], s["score"]
    db.commit()
