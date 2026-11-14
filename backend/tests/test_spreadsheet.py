import csv
import datetime as dt
import io
from types import SimpleNamespace
from uuid import uuid4

from openpyxl import load_workbook

from app.features.integrations.spreadsheet import summary_row, to_csv, to_xlsx


def _doc(fields: dict[str, str], **attrs):
    defaults = {
        "uuid": uuid4(),
        "filename": "facture.pdf",
        "doc_type": "facture",
        "doc_type_label": None,
        "status": "valide",
        "global_confidence": 0.82,
        "fraud_score": 15,
        "validated_at": dt.datetime(2026, 10, 30, 10, 16, tzinfo=dt.timezone(dt.timedelta(hours=3))),
        "fields": [SimpleNamespace(name=k, value=v) for k, v in fields.items()],
    }
    return SimpleNamespace(**{**defaults, **attrs})


def _csv_rows(docs):
    return list(csv.DictReader(io.StringIO(to_csv(docs).lstrip("﻿")), delimiter=";"))


def test_colonnes_regroupent_les_champs_equivalents():
    row = summary_row(
        _doc({"emis_par": "ACME", "numero_recu": "R-1", "date_d_execution": "2025-04-16", "montant": "1 200"})
    )
    assert row["Fournisseur / émetteur"] == "ACME"
    assert row["N° de document"] == "R-1"
    assert row["Date du document"] == dt.date(2025, 4, 16)
    assert row["Montant TTC / total"] == 1200


def test_aucune_information_perdue():
    fields = {
        "date_emission": "2025-04-12",
        "date_d_emission": "2025-04-12",  # doublon : même valeur
        "numero_facture": "FA-1",
        "numero_commande": "BC-9",  # équivalent, mais valeur différente
        "motif": "Loyer",  # hors synthèse
        "tva": "",  # vide : ignoré
    }
    other = summary_row(_doc(fields))["Autres informations"]
    assert other == "N° de commande : BC-9 | Motif : Loyer"


def test_valeur_illisible_gardee_en_texte():
    row = summary_row(_doc({"montant_ttc": "non précisé", "echeance": "fin mai"}))
    assert row["Montant TTC / total"] == "non précisé"
    assert row["Échéance"] == "fin mai"


def test_csv_lisible_par_excel_francais():
    content = to_csv([_doc({"montant_ttc": "1 200,50", "date_emission": "2025-04-12"})])
    assert content.startswith("﻿")
    row = _csv_rows([_doc({"montant_ttc": "1 200,50", "date_emission": "2025-04-12"})])[0]
    assert row["Statut"] == "Validé"
    assert row["Montant TTC / total"] == "1200,50"
    assert row["Date du document"] == "12/04/2025"
    assert row["Confiance"] == "82 %"
    assert row["Validé le"] == "30/10/2026 10:16"


def test_formules_neutralisees_dans_les_deux_formats():
    doc = _doc({"fournisseur": '=HYPERLINK("http://x")', "note": "=1+1"})
    assert _csv_rows([doc])[0]["Fournisseur / émetteur"].startswith("'=")
    wb = load_workbook(io.BytesIO(to_xlsx([doc])))
    values = [c.value for sheet in wb for row in sheet.iter_rows() for c in row]
    assert "'=1+1" in values
    assert not [v for v in values if isinstance(v, str) and v.startswith("=")]


def test_excel_types_et_detail():
    doc = _doc({"fournisseur": "ACME", "montant_ttc": "1 200", "date_emission": "2025-04-12", "motif": "Loyer\x07"})
    wb = load_workbook(io.BytesIO(to_xlsx([doc])))
    assert wb.sheetnames == ["Documents", "Détail des champs"]
    ws = wb["Documents"]
    headers = [c.value for c in ws[1]]
    assert ws.cell(2, headers.index("Montant TTC / total") + 1).value == 1200
    assert ws.cell(2, headers.index("Date du document") + 1).value == dt.datetime(2025, 4, 12)
    assert ws.cell(2, headers.index("Validé le") + 1).value == dt.datetime(2026, 10, 30, 10, 16)
    assert ws.freeze_panes == "B2" and ws.auto_filter.ref
    detail = {r[2]: r[3] for r in wb["Détail des champs"].iter_rows(min_row=2, values_only=True)}
    assert detail["Fournisseur"] == "ACME" and detail["Motif"] == "Loyer"  # caractère de contrôle retiré


def test_export_vide_garde_les_entetes():
    assert _csv_rows([]) == []
    assert load_workbook(io.BytesIO(to_xlsx([])))["Documents"]["A1"].value == "Fichier"
