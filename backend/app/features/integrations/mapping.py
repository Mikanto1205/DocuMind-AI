import difflib
import re

SOURCES = [
    "fournisseur",
    "numero_facture",
    "date_emission",
    "echeance",
    "montant_ht",
    "tva",
    "montant_ttc",
    "devise",
    "numero_commande",
    "numero_livraison",
    "iban",
    "date",
    "parties",
    "objet",
    "date_debut",
    "date_fin",
    "montant",
    "nom",
    "email",
    "telephone",
    "competences",
    "commercant",
    "quantite",
    "prix_unitaire",
    "banque",
    "titulaire",
    "solde_initial",
    "solde_final",
    "total_debits",
    "total_credits",
    "intitule",
    "numero_dossier",
]
PRESETS = {
    "erp": [
        "supplier_name",
        "invoice_number",
        "invoice_date",
        "due_date",
        "amount_excl_tax",
        "vat_amount",
        "total_amount",
        "currency",
        "po_number",
        "iban",
    ],
    "crm": ["company", "reference", "date", "amount", "contact_email", "phone"],
    "webhook": [],
}
# Modèles indicatifs de factures fournisseur : {champ cible de l'ERP: champ extrait}.
# À vérifier avec la documentation de VOTRE version de l'ERP avant mise en production.
TEMPLATES = {
    "odoo": {
        "label": "Odoo : facture fournisseur (account.move)",
        "note": "partner_id attend un identifiant Odoo : le fournisseur est envoyé sous forme de nom, "
        "à résoudre côté Odoo (script ou règle d'automatisation).",
        "mapping": {
            "partner_id": "fournisseur",
            "ref": "numero_facture",
            "invoice_date": "date_emission",
            "invoice_date_due": "echeance",
            "amount_untaxed": "montant_ht",
            "amount_tax": "tva",
            "amount_total": "montant_ttc",
            "invoice_origin": "numero_commande",
        },
    },
    "dolibarr": {
        "label": "Dolibarr : facture fournisseur",
        "note": "socid attend l'identifiant du tiers : le nom du fournisseur est envoyé dans « fournisseur_nom » "
        "et doit être résolu côté Dolibarr.",
        "mapping": {
            "fournisseur_nom": "fournisseur",
            "ref_supplier": "numero_facture",
            "date": "date_emission",
            "date_echeance": "echeance",
            "total_ht": "montant_ht",
            "total_tva": "tva",
            "total_ttc": "montant_ttc",
            "multicurrency_code": "devise",
        },
    },
}
ALIASES = {
    "supplier_name": "fournisseur",
    "supplier": "fournisseur",
    "vendor": "fournisseur",
    "company": "fournisseur",
    "invoice_number": "numero_facture",
    "reference": "numero_facture",
    "invoice_date": "date_emission",
    "due_date": "echeance",
    "amount_excl_tax": "montant_ht",
    "vat_amount": "tva",
    "total_amount": "montant_ttc",
    "amount": "montant_ttc",
    "currency": "devise",
    "po_number": "numero_commande",
    "date": "date_emission",
    "contact_email": "email",
    "phone": "telephone",
    "bank_name": "banque",
    "account_holder": "titulaire",
    "opening_balance": "solde_initial",
    "closing_balance": "solde_final",
    "file_number": "numero_dossier",
    "title": "intitule",
}
EN_FR = {
    "supplier": "fournisseur",
    "vendor": "fournisseur",
    "company": "fournisseur",
    "invoice": "facture",
    "number": "numero",
    "no": "numero",
    "due": "echeance",
    "amount": "montant",
    "excl": "ht",
    "tax": "",
    "vat": "tva",
    "total": "ttc",
    "currency": "devise",
    "po": "commande",
    "order": "commande",
    "purchase": "commande",
    "phone": "telephone",
    "name": "nom",
    "delivery": "livraison",
    "start": "debut",
    "end": "fin",
    "quantity": "quantite",
    "unit": "unitaire",
    "price": "prix",
    "bank": "banque",
    "holder": "titulaire",
    "opening": "initial",
    "closing": "final",
    "balance": "solde",
    "title": "intitule",
    "file": "dossier",
}


def _tokens(name: str) -> set[str]:
    parts = re.split(r"[^a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1_\2", name).lower())
    return {t for p in parts if p for t in [EN_FR.get(p, p)] if t}


def suggest(targets: list[str]) -> dict:
    """Correspondance heuristique champ cible → champ extrait (alias connus, puis similarité)."""
    out: dict = {}
    for t in targets:
        if not isinstance(t, str) or not t.strip():
            continue
        key = re.sub(r"[^a-z0-9]+", "_", t.strip().lower())
        if key in SOURCES:
            out[t] = {"source": key, "score": 1.0}
            continue
        if key in ALIASES:
            out[t] = {"source": ALIASES[key], "score": 0.95}
            continue
        tt, best = _tokens(t), ("", 0.0)
        for s in SOURCES:
            st = _tokens(s)
            jac = len(tt & st) / len(tt | st) if tt | st else 0.0
            ratio = difflib.SequenceMatcher(None, "_".join(sorted(tt)), "_".join(sorted(st))).ratio()
            score = 0.7 * jac + 0.3 * ratio
            if score > best[1]:
                best = (s, score)
        out[t] = {"source": best[0] if best[1] >= 0.35 else None, "score": round(best[1], 2)}
    return out
