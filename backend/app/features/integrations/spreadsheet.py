"""Exports CSV et Excel destinés à être lus par une personne : colonnes en français, valeurs typées, aucune perte.

Les colonnes de synthèse regroupent les champs équivalents selon le type de document (facture, reçu, virement…).
Tout autre champ reste disponible : colonne « Autres informations » en CSV, feuille « Détail des champs » en Excel.
L'export JSON garde le format technique (`export.build_payload`).
"""

import csv
import datetime as dt
import io
import re
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.features.documents.models import Document
from app.features.integrations.export import spreadsheet_safe
from app.features.rules.service import to_number

STATUS_LABELS = {
    "a_valider": "À valider",
    "valide": "Validé",
    "integre": "Intégré",
    "rejete": "Rejeté",
    "erreur": "Erreur",
}
TYPE_LABELS = {
    "facture": "Facture",
    "contrat": "Contrat",
    "cv": "CV",
    "bon_commande": "Bon de commande",
    "bon_livraison": "Bon de livraison",
    "recu": "Reçu",
    "releve_bancaire": "Relevé bancaire",
    "formulaire": "Formulaire",
    "autre": "Autre",
    "inconnu": "Inconnu",
}
FIELD_LABELS = {
    "fournisseur": "Fournisseur",
    "emis_par": "Émis par",
    "donneur_d_ordre": "Donneur d'ordre",
    "beneficiaire": "Bénéficiaire",
    "numero_facture": "N° de facture",
    "numero_commande": "N° de commande",
    "numero_livraison": "N° de livraison",
    "numero_recu": "N° de reçu",
    "reference": "Référence",
    "date_emission": "Date d'émission",
    "date_d_emission": "Date d'émission",
    "date_d_execution": "Date d'exécution",
    "date_d_echeance": "Date d'échéance",
    "echeance": "Échéance",
    "date_fin": "Date de fin",
    "montant_ht": "Montant HT",
    "tva": "TVA",
    "montant_ttc": "Montant TTC",
    "montant_recu": "Montant reçu",
    "montant_en_lettres": "Montant en lettres",
    "iban": "IBAN",
    "iban_beneficiaire": "IBAN du bénéficiaire",
    "bic": "BIC",
    "telephone": "Téléphone",
    "tel": "Téléphone",
    "quantite": "Quantité",
    "resume": "Résumé",
    "recu_de": "Reçu de",
    "compte_a_debiter": "Compte à débiter",
    "banque_du_beneficiaire": "Banque du bénéficiaire",
    "conditions_de_reglement": "Conditions de règlement",
    "signature_authorisee": "Signature autorisée",
    "nombre_exercices": "Nombre d'exercices",
    "solde_initial": "Solde initial",
    "solde_final": "Solde final",
    "total_debits": "Total des débits",
    "total_credits": "Total des crédits",
}

# Colonne de synthèse → champs équivalents, du plus précis au plus général
GROUPED_FIELDS = {
    "Fournisseur / émetteur": ("fournisseur", "emis_par", "donneur_d_ordre"),
    "N° de document": ("numero_facture", "numero_livraison", "numero_recu", "numero_commande", "reference"),
    "Date du document": ("date_emission", "date_d_emission", "date", "date_d_execution"),
    "Échéance": ("echeance", "date_d_echeance"),
    "Montant HT": ("montant_ht",),
    "TVA": ("tva",),
    "Montant TTC / total": ("montant_ttc", "montant", "montant_recu"),
    "Devise": ("devise",),
}
AMOUNT_COLUMNS = {"Montant HT", "TVA", "Montant TTC / total"}
DATE_COLUMNS = {"Date du document", "Échéance"}
OTHER_INFO = "Autres informations"
CSV_COLUMNS = [
    "Fichier",
    "Type",
    "Statut",
    *GROUPED_FIELDS,
    "Confiance",
    "Score de risque",
    "Validé le",
    OTHER_INFO,
    "Identifiant",
]
SUMMARY_COLUMNS = [c for c in CSV_COLUMNS if c != OTHER_INFO]
DETAIL_COLUMNS = ["Fichier", "Type", "Champ", "Valeur", "Identifiant"]

NUMBER_FORMATS = {
    **dict.fromkeys(AMOUNT_COLUMNS, "#,##0.00"),
    **dict.fromkeys(DATE_COLUMNS, "DD/MM/YYYY"),
    "Confiance": "0%",
    "Validé le": "DD/MM/YYYY HH:MM",
}
HEADER_FILL = PatternFill("solid", fgColor="1E40AF")
HEADER_FONT = Font(bold=True, color="FFFFFF")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MIN_WIDTH, MAX_WIDTH = 10, 45


def field_label(name: str) -> str:
    return FIELD_LABELS.get(name) or name.replace("_", " ").capitalize()


def type_label(doc: Document) -> str:
    return TYPE_LABELS.get(doc.doc_type) or doc.doc_type_label or (doc.doc_type or "").replace("_", " ").capitalize()


def _filled_fields(doc: Document) -> dict[str, str]:
    """Champs renseignés du document, dans leur ordre d'extraction."""
    return {f.name: f.value.strip() for f in doc.fields if f.value and f.value.strip()}


def _typed(column: str, value: str | None) -> Any:
    """Montant en nombre et date en vraie date ; une valeur illisible reste en texte pour ne rien perdre."""
    if value is None:
        return None
    if column in AMOUNT_COLUMNS:
        number = to_number(value)
        return value if number is None else number
    if column in DATE_COLUMNS and ISO_DATE.match(value):
        try:
            return dt.date.fromisoformat(value)
        except ValueError:
            return value
    return value


def summary_row(doc: Document) -> dict[str, Any]:
    fields = _filled_fields(doc)
    remaining = dict(fields)
    row: dict[str, Any] = {
        "Fichier": doc.filename,
        "Type": type_label(doc),
        "Statut": STATUS_LABELS.get(doc.status, doc.status),
        "Confiance": doc.global_confidence,
        "Score de risque": doc.fraud_score,
        "Validé le": doc.validated_at.replace(tzinfo=None) if doc.validated_at else None,
        "Identifiant": str(doc.uuid),
    }
    for column, names in GROUPED_FIELDS.items():
        value = next((fields[n] for n in names if n in fields), None)
        row[column] = _typed(column, value)
        for name in names:  # un champ équivalent de même valeur est un doublon ; une valeur différente reste visible
            if remaining.get(name) == value:
                remaining.pop(name, None)
    row[OTHER_INFO] = " | ".join(f"{field_label(name)} : {value}" for name, value in remaining.items())
    return row


def _csv_value(value: Any) -> Any:
    """Format lu nativement par Excel en français : virgule décimale et dates JJ/MM/AAAA."""
    if isinstance(value, str):
        return spreadsheet_safe(value)
    if isinstance(value, float):
        return f"{value:.2f}".replace(".", ",")
    if isinstance(value, dt.datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    if isinstance(value, dt.date):
        return value.strftime("%d/%m/%Y")
    return value


def to_csv(docs: list[Document]) -> str:
    """Séparateur « ; » et BOM UTF-8 : Excel en français ouvre directement le fichier en colonnes, accents compris."""
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(CSV_COLUMNS)
    for doc in docs:
        row = summary_row(doc)
        if row["Confiance"] is not None:
            row["Confiance"] = f"{round(row['Confiance'] * 100)} %"
        writer.writerow([_csv_value(row[c]) for c in CSV_COLUMNS])
    return "﻿" + buf.getvalue()


def _xlsx_value(value: Any) -> Any:
    if isinstance(value, str):
        return ILLEGAL_CHARACTERS_RE.sub("", spreadsheet_safe(value))
    return value


def _fill_sheet(ws: Worksheet, columns: list[str], rows: list[dict[str, Any]]) -> None:
    ws.append(columns)
    for row in rows:
        ws.append([_xlsx_value(row[c]) for c in columns])
    for index, column in enumerate(columns, start=1):
        header = ws.cell(row=1, column=index)
        header.fill, header.font = HEADER_FILL, HEADER_FONT
        header.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        number_format = NUMBER_FORMATS.get(column)
        longest = len(column)
        for cell in ws[get_column_letter(index)][1:]:
            if number_format and not isinstance(cell.value, str):
                cell.number_format = number_format
            cell.alignment = Alignment(vertical="top")
            longest = max(longest, len(str(cell.value)) if isinstance(cell.value, str) else 14)
        ws.column_dimensions[get_column_letter(index)].width = min(MAX_WIDTH, max(MIN_WIDTH, longest + 2))
    ws.freeze_panes = "B2"  # l'en-tête et le nom du fichier restent visibles au défilement
    ws.auto_filter.ref = ws.dimensions


def to_xlsx(docs: list[Document]) -> bytes:
    """Feuille de synthèse (une ligne par document) et détail de tous les champs extraits (une ligne par champ)."""
    wb = Workbook()
    summary = wb.active
    summary.title = "Documents"
    _fill_sheet(summary, SUMMARY_COLUMNS, [summary_row(d) for d in docs])
    details = [
        {
            "Fichier": doc.filename,
            "Type": type_label(doc),
            "Champ": field_label(name),
            "Valeur": value,
            "Identifiant": str(doc.uuid),
        }
        for doc in docs
        for name, value in _filled_fields(doc).items()
    ]
    _fill_sheet(wb.create_sheet("Détail des champs"), DETAIL_COLUMNS, details)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
