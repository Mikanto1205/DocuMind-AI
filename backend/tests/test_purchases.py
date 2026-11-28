"""Analyse des achats : lecture des tableaux, rapprochement, contrôles, décisions manuelles, permissions."""

import datetime as dt
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.features.purchases import controls, matching
from app.features.purchases import documents as pd
from app.features.purchases.documents import Line, PurchaseDoc

TODAY = dt.date(2026, 11, 26)
_n = iter(range(1, 100_000))


def doc(kind, supplier="Fournisseur A", refs=None, lines=(), amount=None, date=dt.date(2026, 11, 1), nif=None,
        text="", anomalies=()):  # fmt: skip
    i = next(_n)
    return PurchaseDoc(id=i, uuid=f"u{i}", filename=f"{kind}{i}.pdf", kind=kind, status="valide", supplier=supplier,
                       supplier_nif=nif, client=None, refs=dict.fromkeys(("invoice", "order", "delivery", "quote", "credit", "origin_invoice", "quote_cited", "reference")) | (refs or {}), date=date,
                       amount=amount, currency="MGA" if amount else None, lines=list(lines), category="Autres",
                       created_at=dt.datetime(2026, 11, 2, tzinfo=dt.UTC), text=text,
                       system_anomalies=list(anomalies))  # fmt: skip


def types_of(anomalies):
    return [a["type"] for a in anomalies]


# --- Lecture -------------------------------------------------------------------------------------------------------


def test_ocr_table_is_read_with_ordered_and_delivered_quantities():
    text = """DÉTAIL DES ARTICLES LIVRÉS
Réf.
Désignation
Qté commandée
Qté livrée
Unité
Observation
PAP-A4-80
Ramettes papier A4 80 g
10
10
Ramette
Conforme
TON-HP-12
Cartouche toner compatible HP
3
2
Unité
1 manquante
État de la livraison : partielle"""
    lines = pd.table_lines(text)
    assert [(ln.ref, ln.quantity, ln.delivered) for ln in lines] == [("PAP-A4-80", 10, 10), ("TON-HP-12", 3, 2)]


def test_merged_columns_are_repaired_only_when_quantity_times_price_matches():
    raw = [SimpleNamespace(description="Souris sans fil", quantity=2.0, unit_price=85000170000.0, total=0.0),
           # « 3 200 000 | 6 400 000 » fusionnés avec perte de chiffres : aucun découpage fiable, ligne écartée
           SimpleNamespace(description="Ordinateur portable", quantity=2.0, unit_price=32000006400.0, total=0.0),
           SimpleNamespace(description="NIF :", quantity=200.0, unit_price=456789.0, total=12.0),
           SimpleNamespace(description="Article illisible", quantity=3.0, unit_price=123457.0, total=0.0)]  # fmt: skip
    assert [(ln.description, ln.unit_price, ln.total) for ln in pd.repaired_lines(raw)] == [
        ("Souris sans fil", 85000.0, 170000.0)
    ]


def test_kinds_and_sales_invoices(monkeypatch):
    assert pd.kind_of("autre", None, "DEMANDE D'ACHAT N° DA-12", None) == "demande_achat"
    assert pd.kind_of("autre", None, "RAPPORT DE RÉCEPTION DES MARCHANDISES", None) == "reception"
    assert pd.kind_of("autre", None, "GRILLE TARIFAIRE 2026", None) == "catalogue"
    assert pd.kind_of("contrat", None, "CONTRAT DE FOURNITURE", "achat") == "contrat"
    assert pd.kind_of("contrat", None, "CONTRAT DE TRAVAIL", "travail") is None
    assert pd.kind_of("cv", None, "CURRICULUM VITAE", None) is None
    monkeypatch.setattr(settings, "FINANCE_OWN_NAMES", "Ma Société")
    sale = SimpleNamespace(id=1, uuid="x", filename="f.pdf", doc_type="facture", doc_type_label=None, status="valide",
                           ocr_text="FACTURE", created_at=None, anomalies=[],
                           fields=[SimpleNamespace(name="fournisseur", value="MA SOCIETE")])  # fmt: skip
    assert pd.read(sale, []) is None  # facture émise par l'organisation : une vente


# --- Rapprochement -------------------------------------------------------------------------------------------------


def three_way(delivered=90, invoiced=100, invoice_price=10000):
    po = doc("bon_commande", refs={"order": "BC-100"}, lines=[Line("A1", "Article test", 100, 10000, 1000000)])
    bl = doc("bon_livraison", refs={"order": "BC-100", "delivery": "BL-1"},
             lines=[Line("A1", "Article test", 100, None, None, delivered)])  # fmt: skip
    inv = doc("facture", refs={"order": "BC-100", "invoice": "FA-1"}, amount=1200000,
              lines=[Line("A1", "Article test", invoiced, invoice_price, invoiced * invoice_price)])  # fmt: skip
    return [po, bl, inv]


def test_example_100_ordered_90_delivered_100_invoiced():
    docs = three_way()
    [d] = matching.build(docs, {})
    assert d.status == "ecart" and len(d.members) == 3
    gap = next(g for g in d.gaps if g["title"] == "Quantité facturée supérieure à la quantité livrée")
    assert gap["gap"] == "10 unité(s) facturée(s) en trop"
    row = d.items[0]
    assert (row["ordered"], row["q_delivered"], row["q_invoice"]) == (100, 90, 100)


def test_correct_three_way_match_is_conforme():
    [d] = matching.build(three_way(delivered=100), {})
    assert d.status == "conforme" and not d.gaps


def test_price_gap_between_order_and_invoice():
    [d] = matching.build(three_way(delivered=100, invoice_price=11000), {})
    assert any(g["type"] == "ecart_prix" and g["gap"] == "1 000 par unité" for g in d.gaps)


def test_never_linked_on_amount_alone_but_suggested():
    po = doc("bon_commande", refs={"order": "BC-1"}, amount=500000)
    inv = doc("facture", refs={"invoice": "FA-9"}, amount=500000, date=dt.date(2026, 11, 10))
    assert matching.build([po, inv], {}) == []
    [s] = matching.suggestions([po, inv], [], {})
    assert "à confirmer" in s["reason"]


def test_manual_link_and_refusal():
    po = doc("bon_commande", refs={"order": "BC-1"})
    inv = doc("facture", refs={"invoice": "FA-9"})
    [d] = matching.build([po, inv], {(po.id, inv.id): "associe"})
    assert d.reasons == ["Associé à la main"]
    linked = three_way(delivered=100)
    pair = tuple(sorted((linked[0].id, linked[2].id)))
    dossiers = matching.build(linked, {pair: "refuse"})
    assert all(len(k.members) < 3 for k in dossiers)  # l'association refusée n'est plus faite automatiquement


def test_credit_note_and_quote_links():
    inv = doc("facture", refs={"invoice": "FV-2026-00852"})
    credit = doc("avoir", refs={"origin_invoice": "FV-2026-00852"})
    quote = doc("devis", refs={"quote": "DV-2026-00318"})
    contract = doc("contrat", text="conformément au devis DV-2026-00318 accepté")
    groups = sorted(len(k.members) for k in matching.build([inv, credit, quote, contract], {}))
    assert groups == [2, 2]


# --- Contrôles -----------------------------------------------------------------------------------------------------


def test_invoice_without_order_and_order_without_invoice():
    old_po = doc("bon_commande", refs={"order": "BC-OLD"}, date=dt.date(2026, 9, 1))
    inv = doc("facture", refs={"invoice": "FA-77"})
    found = types_of(controls.detect([old_po, inv], matching.build([old_po, inv], {}), TODAY))
    assert "facture_sans_commande" in found and "commande_sans_facture" in found


def test_no_order_controls_when_no_purchase_orders_exist():
    inv = doc("facture", refs={"invoice": "FA-77"})
    assert "facture_sans_commande" not in types_of(controls.detect([inv], [], TODAY))


def test_duplicate_invoice_and_unknown_supplier():
    a = doc("facture", refs={"invoice": "FA-1"}, amount=100)
    b = doc("facture", refs={"invoice": "FA 1"}, amount=100)
    nameless = doc("facture", supplier=None, refs={"invoice": "FA-2"})
    address = doc("bon_livraison", supplier="12 rue des Entrepreneurs")
    found = types_of(controls.detect([a, b, nameless, address], [], TODAY))
    assert found.count("doublon") == 1 and found.count("fournisseur_inconnu") == 2


def test_delivery_referencing_missing_order_and_shared_nif():
    bl = doc("bon_livraison", refs={"order": "BC-2026-00231"}, lines=[Line(None, "Toner", 3, None, None, 2)])
    x = doc("facture", supplier="Bureau Mada", nif="200456789012")
    y = doc("facture", supplier="Transport Tana", nif="200456789012")
    found = types_of(controls.detect([bl, x, y], matching.build([bl, x, y], {}), TODAY))
    assert {"livraison_sans_commande", "livraison_partielle", "nif_partage"} <= set(found)


def test_anomaly_keys_are_stable():
    docs = three_way()
    k1 = [a["key"] for a in controls.detect(docs, matching.build(docs, {}), TODAY)]
    k2 = [a["key"] for a in controls.detect(docs, matching.build(docs, {}), TODAY)]
    assert k1 == k2 and len(set(k1)) == len(k1)


def test_incomplete_documents_do_not_crash():
    inv = doc("facture", supplier=None, refs={}, amount=None)
    bl = doc("bon_livraison", supplier=None, refs={"order": "BC-X"})
    dossiers = matching.build([inv, bl], {})
    assert controls.detect([inv, bl], dossiers, TODAY)


# --- Permissions ---------------------------------------------------------------------------------------------------


def test_permissions():
    from app.core.deps import require_roles
    from app.features.purchases.router import READ, WRITE

    assert require_roles(*READ)(SimpleNamespace(role="auditeur")).role == "auditeur"
    for check, role in ((require_roles(*WRITE), "auditeur"), (require_roles(*READ), "operateur")):
        with pytest.raises(HTTPException):
            check(SimpleNamespace(role=role))
