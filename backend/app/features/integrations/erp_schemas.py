"""Schémas cibles des ERP et modèles de correspondance fournis avec DocuMind.

Un schéma décrit ce que le connecteur sait réellement écrire dans l'ERP (et non une liste théorique) :
- Odoo (XML-RPC, modèle account.move, move_type « in_invoice ») : les totaux amount_untaxed / amount_tax /
  amount_total sont CALCULÉS par Odoo à partir des lignes : on crée donc une ligne de facture (invoice_line_ids)
  avec le montant HT et la taxe d'achat correspondant à la TVA ; le TTC sert de contrôle après création.
- Dolibarr (API REST /supplierinvoices) : en-tête (socid, ref_supplier, dates en horodatage Unix), puis une
  ligne via /supplierinvoices/{id}/lines (pu_ht, tva_tx, qty).
- Générique (JSON) : envoi HTTP POST d'un objet JSON ; noms de champs libres, définis par votre système.

Champs « line.* » : ligne de facture ; « control.* » : valeur comparée après création, jamais écrite."""

TYPES = {
    "texte": "Texte",
    "nombre": "Nombre",
    "date": "Date (AAAA-MM-JJ)",
    "devise": "Devise (code ISO 4217)",
    "tiers": "Tiers (recherché par son nom dans l'ERP)",
}

ERPS = {
    "odoo": {
        "label": "Odoo",
        "object": "account.move (facture fournisseur)",
        "fields": [
            ("partner_id", "tiers", True, "Fournisseur : recherché par nom dans res.partner"),
            ("ref", "texte", True, "Référence fournisseur (numéro de la facture reçue)"),
            ("invoice_date", "date", True, "Date de facturation"),
            ("invoice_date_due", "date", False, "Date d'échéance"),
            ("currency_id", "devise", False, "Devise : recherchée par code ISO dans res.currency"),
            ("invoice_origin", "texte", False, "Document d'origine (numéro de commande)"),
            ("payment_reference", "texte", False, "Référence de paiement"),
            ("line.name", "texte", False, "Libellé de la ligne de facture"),
            ("line.price_unit", "nombre", True, "Montant HT de la ligne (invoice_line_ids)"),
            ("line.tax_amount", "nombre", False, "Montant de TVA : sert à choisir la taxe d'achat (account.tax)"),
            ("control.amount_total", "nombre", False, "Total TTC attendu : comparé au total calculé par Odoo"),
        ],
    },
    "dolibarr": {
        "label": "Dolibarr",
        "object": "Facture fournisseur (/supplierinvoices)",
        "fields": [
            ("socid", "tiers", True, "Fournisseur : recherché par nom dans les tiers"),
            ("ref_supplier", "texte", True, "Référence fournisseur (numéro de la facture reçue)"),
            ("date", "date", True, "Date de facturation (envoyée en horodatage)"),
            ("date_echeance", "date", False, "Date d'échéance (envoyée en horodatage)"),
            ("multicurrency_code", "devise", False, "Devise (code ISO)"),
            ("note_public", "texte", False, "Note publique"),
            ("line.desc", "texte", False, "Libellé de la ligne de facture"),
            ("line.pu_ht", "nombre", True, "Montant HT de la ligne"),
            ("line.tva_amount", "nombre", False, "Montant de TVA : converti en taux (tva_tx)"),
            ("control.total_ttc", "nombre", False, "Total TTC attendu : comparé au total calculé par Dolibarr"),
        ],
    },
    "generique": {"label": "Format JSON (personnalisé)", "object": "Objet JSON envoyé par HTTP POST", "fields": []},
}

# Type d'intégration (Integration.kind) → ERP des modèles compatibles
KIND_ERP = {"odoo": "odoo", "dolibarr": "dolibarr", "erp": "generique", "crm": "generique", "webhook": "generique"}
KIND_LABELS = {
    "odoo": "Odoo (XML-RPC)",
    "dolibarr": "Dolibarr (API REST)",
    "erp": "ERP (JSON)",
    "crm": "CRM (JSON)",
    "webhook": "Webhook (JSON)",
}


def schema(erp: str) -> dict[str, dict]:
    return {
        t: {"target": t, "type": ty, "required": req, "label": label}
        for t, ty, req, label in ERPS.get(erp, {}).get("fields", [])
    }


def _rows(erp: str, sources: dict[str, str]) -> list[dict]:
    sch = schema(erp)
    return [{**sch[t], "source": sources.get(t)} for t in sch]


BUILTIN = {
    "odoo_facture": {
        "name": "Odoo : facture fournisseur",
        "erp": "odoo",
        "doc_type": "facture",
        "description": "Facture fournisseur Odoo (account.move, in_invoice) : en-tête et une ligne au montant HT. "
        "Le fournisseur et la devise doivent exister dans Odoo.",
        "rows": lambda: _rows(
            "odoo",
            {
                "partner_id": "fournisseur",
                "ref": "numero_facture",
                "invoice_date": "date_emission",
                "invoice_date_due": "echeance",
                "currency_id": "devise",
                "invoice_origin": "numero_commande",
                "line.name": "numero_facture",
                "line.price_unit": "montant_ht",
                "line.tax_amount": "tva",
                "control.amount_total": "montant_ttc",
            },
        ),
    },
    "dolibarr_facture": {
        "name": "Dolibarr : facture fournisseur",
        "erp": "dolibarr",
        "doc_type": "facture",
        "description": "Facture fournisseur Dolibarr : en-tête puis une ligne au montant HT avec le taux de TVA "
        "déduit des montants. Le tiers doit exister dans Dolibarr.",
        "rows": lambda: _rows(
            "dolibarr",
            {
                "socid": "fournisseur",
                "ref_supplier": "numero_facture",
                "date": "date_emission",
                "date_echeance": "echeance",
                "multicurrency_code": "devise",
                "line.desc": "numero_facture",
                "line.pu_ht": "montant_ht",
                "line.tva_amount": "tva",
                "control.total_ttc": "montant_ttc",
            },
        ),
    },
    "generique_facture": {
        "name": "JSON générique : facture",
        "erp": "generique",
        "doc_type": "facture",
        "description": "Objet JSON aux noms anglais courants, à adapter au schéma de votre système.",
        "rows": lambda: [
            {"target": t, "source": s, "type": ty, "required": req, "label": ""}
            for t, s, ty, req in [
                ("supplier_name", "fournisseur", "texte", True),
                ("invoice_number", "numero_facture", "texte", True),
                ("invoice_date", "date_emission", "date", True),
                ("due_date", "echeance", "date", False),
                ("amount_excl_tax", "montant_ht", "nombre", False),
                ("vat_amount", "tva", "nombre", False),
                ("total_amount", "montant_ttc", "nombre", True),
                ("currency", "devise", "devise", False),
                ("po_number", "numero_commande", "texte", False),
                ("iban", "iban", "texte", False),
            ]
        ],
    },
}
