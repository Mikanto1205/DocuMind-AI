"""Analyse financière : classification, verdicts, doublons, montants par devise et prévisions (sans base)."""

import datetime as dt
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.features.finance import classify as fc
from app.features.finance import detail, forecast, results
from app.features.finance.router import period_bounds

TODAY = dt.date(2026, 11, 26)
_ids = iter(range(1, 10_000))


def anomaly(kind: str, message: str = "", related: int | None = None):
    return SimpleNamespace(kind=kind, message=message, related_document_id=related, resolved=False)


def doc(doc_type: str, status: str = "valide", anomalies=(), id_: int | None = None, **values):
    d = SimpleNamespace(
        id=id_ or next(_ids),
        uuid=f"u{id_}",
        filename=f"{doc_type}.pdf",
        doc_type=doc_type,
        doc_type_label=None,
        status=status,
        escalated=False,
        created_at=dt.datetime(2026, 11, 1, tzinfo=dt.UTC),
        fields=[SimpleNamespace(name=k, value=v) for k, v in values.items()],
        anomalies=list(anomalies),
        ocr_text="",
    )
    return d


def fin(d):
    f = fc.read(d)
    fc.judge(f, [a for a in d.anomalies if not a.resolved])
    return f


# --- Classification -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("doc_type", "expected"),
    [
        ("facture", "facture"),
        ("avoir", "avoir"),
        ("recu", "paiement"),
        ("note_de_frais", "depense"),
        ("releve_bancaire", "releve"),
        ("autorisation_d_ordre_de_virement", "paiement"),
        ("contrat", None),
        ("cv", None),
        ("bon_commande", None),
    ],
)
def test_only_financial_types_are_analysed(doc_type, expected):
    assert fc.category(doc_type) == expected


def test_currency_comes_from_the_field_or_the_amount_itself():
    assert fin(doc("facture", montant_ttc="120 000", devise="EUR")).currency == "EUR"
    order = fin(doc("autorisation_d_ordre_de_virement", montant="2 500 000 MGA"))
    assert (order.amount, order.currency) == (Decimal("2500000"), "MGA")
    assert fin(doc("recu", montant_ttc="1 200,00")).currency == fc.NO_CURRENCY


def test_verdicts_follow_open_anomalies_and_human_validation():
    assert fin(doc("facture", montant_ttc="100", devise="EUR")).verdict == "conforme"
    pending = fin(doc("facture", status="a_valider", montant_ttc="100"))
    assert pending.verdict == "a_verifier" and "pas encore validées" in pending.reasons[0]
    assert fin(doc("facture", montant_ttc="")).verdict == "a_verifier"  # montant illisible
    assert fin(doc("facture", anomalies=[anomaly("fraude")], montant_ttc="100")).verdict == "anomalie"


def test_invoice_direction_uses_the_organisation_name(monkeypatch):
    monkeypatch.setattr(settings, "FINANCE_OWN_NAMES", "Ravinala SARL, 3007654321")
    issued = fin(doc("facture", fournisseur="RAVINALA sarl", client="Client A", montant_ttc="10"))
    assert (issued.direction, issued.party) == ("client", "Client A")
    received = fin(doc("facture", fournisseur="Fournisseur B", montant_ttc="10"))
    assert received.direction == "fournisseur"
    monkeypatch.setattr(settings, "FINANCE_OWN_NAMES", "")
    assert fin(doc("facture", fournisseur="RAVINALA sarl", montant_ttc="10")).direction == "fournisseur"


@pytest.mark.parametrize(
    ("kind", "message", "family"),
    [
        ("doublon", "Fichier identique", "doublon"),
        ("incoherence", "Incohérence : HT (100) + TVA (20) ≠ TTC (130)", "calcul"),
        ("incoherence", "L'échéance est antérieure à la date d'émission", "date"),
        ("incoherence", "La date « date » est dans le futur : 2030-01-01", "date"),
        ("montant_anormal", "Le montant TTC est inhabituel", "montant"),
        ("fraude", "Même montant (500) que la facture X", "montant"),
        ("fraude", "Anomalie détectée par le modèle ML", "fraude"),
        ("champ_manquant", "Champ obligatoire manquant : tva", "manquant"),
        ("incoherence", "IBAN invalide (clé de contrôle incorrecte)", "autre"),
        ("reconciliation", "Aucun bon de commande", "rapprochement"),
    ],
)
def test_anomaly_families(kind, message, family):
    assert fc.classify_anomaly(kind, message) == family


# --- Résultats -----------------------------------------------------------------------------------------------


def test_duplicates_are_counted_once_and_currencies_never_mixed():
    original = doc("facture", id_=900, montant_ttc="100", devise="EUR", date_emission="2026-10-01")
    copy = doc("facture", id_=901, anomalies=[anomaly("doublon", related=900)], montant_ttc="100", devise="EUR")
    mga = doc("recu", id_=902, montant_ttc="2000000", devise="MGA", date="2026-10-02")
    docs = [fin(d) for d in (original, copy, mga)]
    results._dedupe(docs)
    assert [f.duplicate for f in docs] == [False, True, False]
    totals = {x["currency"]: x for x in results.amounts(docs)}
    assert totals["EUR"]["facture"] == 100.0 and totals["MGA"]["paiement"] == 2_000_000.0
    assert totals["EUR"]["paiement"] == 0.0


def test_copies_of_an_uncounted_original_keep_one_amount():
    # Deux reçus identiques pointant vers un original reclassé (facture sans montant) : un seul est compté
    original = doc("facture", id_=910, fournisseur="ABC")
    a = doc("recu", id_=911, anomalies=[anomaly("doublon", related=910)], montant_ttc="1200")
    b = doc("recu", id_=912, anomalies=[anomaly("doublon", related=910)], montant_ttc="1200")
    docs = [fin(d) for d in (original, a, b)]
    results._dedupe(docs)
    assert [f.duplicate for f in docs] == [False, False, True]


def test_period_filter_and_evolution_buckets():
    docs = [
        fin(doc("facture", montant_ttc="10", devise="EUR", date_emission="2026-11-02")),
        fin(doc("facture", montant_ttc="5", devise="EUR", date_emission="2026-11-20")),
        fin(doc("recu", montant_ttc="7", devise="EUR", date="2026-09-01")),
    ]
    start, end = dt.date(2026, 11, 1), dt.date(2026, 11, 26)
    kept = results.in_period(docs, start, end, "document")
    assert len(kept) == 2
    evo = results.evolution(kept, start, end, "document")
    assert evo["unit"] == "day" and len(evo["series"]) == 1
    assert sum(p["facture"] for p in evo["series"][0]["points"]) == 15.0


def test_period_bounds():
    assert period_bounds("all", None, None) == (None, None)
    start, end = period_bounds("7", None, None)
    assert (end - start).days == 6
    with pytest.raises(HTTPException):
        period_bounds("custom", dt.date(2026, 2, 1), dt.date(2026, 1, 1))
    with pytest.raises(HTTPException):
        period_bounds("custom", None, dt.date(2026, 1, 1))


# --- Contrôles du détail -------------------------------------------------------------------------------------


def test_checks_never_report_success_without_data():
    f = fin(doc("facture", montant_ttc="120", devise="EUR"))
    by = {c["label"]: c["result"] for c in detail.checks(f)}
    assert by["HT + TVA = TTC"] == "non_verifiable"
    assert by["Échéance postérieure à l'émission"] == "non_verifiable"
    g = fin(doc("facture", montant_ht="100", tva="20", montant_ttc="130", devise="EUR"))
    assert {c["label"]: c["result"] for c in detail.checks(g)}["HT + TVA = TTC"] == "echec"


# --- Prévisions ----------------------------------------------------------------------------------------------


def test_unpaid_invoices_are_confirmed_outflows_and_paid_ones_are_skipped():
    docs = [
        fin(doc("facture", fournisseur="A", numero_facture="F-1", montant_ttc="100", devise="EUR",
                date_emission="2026-11-01", echeance="2026-12-15")),
        fin(doc("facture", fournisseur="B", numero_facture="F-2", montant_ttc="50", devise="EUR",
                date_emission="2026-10-01", echeance="2026-10-31")),  # échue : à régler tout de suite
        fin(doc("facture", fournisseur="C", numero_facture="F-3", montant_ttc="70", devise="EUR",
                date_emission="2026-11-01", echeance="2026-12-01", date_paiement="2026-11-10")),  # réglée
        fin(doc("facture", fournisseur="D", numero_facture="F 4", montant_ttc="30", devise="EUR",
                date_emission="2026-11-01", echeance="2026-12-01")),
        fin(doc("recu", numero_facture="f-4", montant_ttc="30", devise="EUR", date="2026-11-05")),  # règle F-4
        fin(doc("autorisation_d_ordre_de_virement", montant="2 500 000 MGA", date_d_execution="2026-12-05")),
    ]  # fmt: skip
    out = forecast.compute(docs, 3, TODAY)
    flows = {(x["party"], x["currency"]): x for x in out["flows"]}
    assert set(flows) == {("A", "EUR"), ("B", "EUR"), (None, "MGA")}
    assert flows[("B", "EUR")]["date"] == TODAY.isoformat() and flows[("B", "EUR")]["late_days"] == 26
    assert all(x["nature"] == "confirme" for x in out["flows"])
    eur = next(c for c in out["currencies"] if c["currency"] == "EUR")
    assert eur["kpis"]["outflow_confirmed"] == 150.0
    assert eur["kpis"]["due_soon"] == {"count": 2, "amount": 150.0}  # échue + échéance sous 30 jours
    assert eur["balance_known"] is False  # aucun relevé : seule la variation est projetée


def test_treasury_is_only_combined_with_flows_in_the_same_currency():
    docs = [
        fin(doc("releve_bancaire", solde_final="10 000", devise="EUR", date_fin="2026-11-20")),
        fin(doc("facture", fournisseur="A", montant_ttc="1000", devise="EUR", echeance="2026-12-10",
                date_emission="2026-11-10")),
        fin(doc("facture", fournisseur="B", montant_ttc="500", devise="MGA", echeance="2026-12-10",
                date_emission="2026-11-10")),
    ]  # fmt: skip
    out = forecast.compute(docs, 3, TODAY)
    by = {c["currency"]: c for c in out["currencies"]}
    assert by["EUR"]["treasury"] == 10_000 and by["EUR"]["end_balance"] == 9_000
    assert by["MGA"]["balance_known"] is False and by["MGA"]["timeline"][-1]["cumulative"] == -500


def test_no_estimate_without_enough_history():
    docs = [fin(doc("facture", fournisseur="A", montant_ttc="100", devise="EUR", date_emission="2026-10-03"))]
    out = forecast.compute(docs, 6, TODAY)
    eur = out["currencies"][0]
    assert eur["reliability"]["level"] == "insuffisante"
    assert eur["kpis"]["outflow_estimated"] == 0


def test_monthly_rhythm_and_recurring_supplier_are_estimates():
    months = ["2026-05-05", "2026-06-05", "2026-07-05", "2026-08-05", "2026-09-05", "2026-10-05"]
    docs = [
        fin(doc("facture", fournisseur="Loyer SA", montant_ttc="1000", devise="EUR", date_emission=m,
                date_paiement=m)) for m in months
    ]  # fmt: skip
    out = forecast.compute(docs, 3, TODAY)
    eur = out["currencies"][0]
    assert eur["reliability"]["level"] == "elevee"
    recurring = [x for x in out["flows"] if x["nature"] == "estime"]
    assert recurring and all(x["source"].startswith("Dépense récurrente (mensuelle)") for x in recurring)
    assert recurring[0]["date"] == "2026-12-05"
    # Rythme moyen sur 12 mois complets à partir du premier mois actif (mai → octobre, novembre non complet)
    assert all(t["outflow_estimated"] >= 1000 for t in eur["timeline"][1:])
    assert eur["kpis"]["outflow_confirmed"] == 0


def test_receivables_need_the_organisation_name(monkeypatch):
    monkeypatch.setattr(settings, "FINANCE_OWN_NAMES", "Ma Société")
    docs = [fin(doc("facture", fournisseur="MA SOCIETE", client="Client X", montant_ttc="800", devise="EUR",
                    date_emission="2026-11-01", echeance="2026-12-20"))]  # fmt: skip
    out = forecast.compute(docs, 1, TODAY)
    assert out["unit"] == "week"
    eur = out["currencies"][0]
    assert eur["kpis"]["inflow_confirmed"] == 800 and eur["kpis"]["receivables"]["count"] == 1
    monkeypatch.setattr(settings, "FINANCE_OWN_NAMES", "")
    assert any("FINANCE_OWN_NAMES" in n for n in forecast.compute(docs, 1, TODAY)["notes"])


def test_finance_api_is_limited_to_supervision_roles():
    from app.core.deps import require_roles
    from app.features.finance.router import READ

    check = require_roles(*READ)
    for role in ("admin", "superviseur", "auditeur"):
        assert check(SimpleNamespace(role=role)).role == role
    with pytest.raises(HTTPException) as exc:
        check(SimpleNamespace(role="operateur"))
    assert exc.value.status_code == 403


# --- Lecture des variantes réellement extraites ---------------------------------------------------------------


def test_expense_report_fields_and_period():
    f = fin(doc("note_de_frais", status="a_valider", salarie="Rakoto Andry", total_des_frais="585 000 MGA",
                periode="02/11/2026 au 08/11/2026"))  # fmt: skip
    assert (f.party, f.amount, f.currency) == ("Rakoto Andry", Decimal("585000"), "MGA")
    assert (f.date, f.date_source) == (dt.date(2026, 11, 8), "document")


def test_statement_balance_from_text_and_account_currency():
    d = doc("releve_bancaire", status="a_valider", banque="Banque Démo", devise_du_compte="MGA Ariary malgache",
            periode="01/11/2026 au 25/11/2026", solde_final="")  # fmt: skip
    d.ocr_text = "Total des débits : 14 975 000 MGA\nSolde final au 25/11/2026 : 17 525 000 MGA"
    f = fin(d)
    assert (f.amount, f.currency, f.amount_source) == (Decimal("17525000"), "MGA", "texte")
    assert f.date == dt.date(2026, 11, 25)
    assert "lu dans le texte" in " ".join(f.reasons)
    assert forecast.treasury([f])["amount"] == 17_525_000


def test_text_amount_needs_an_explicit_label():
    d = doc("avoir", status="a_valider", traitement="Le montant de 816 000 MGA sera déduit du solde dû")
    assert (fin(d).amount, fin(d).currency) == (Decimal("816000"), "MGA")
    loose = doc("facture", status="a_valider", fournisseur="X")
    loose.ocr_text = "Total TTC\n1 200,00\nRéf. 2025-078"  # libellé et nombre sur des lignes différentes
    assert fin(loose).amount is None


def test_party_found_by_identical_nif_only():
    credit = fin(doc("avoir", status="a_valider", nif="5002468135", montant_ttc="10"))
    unknown = fin(doc("avoir", status="a_valider", nif="999999999", montant_ttc="10"))
    fc.resolve_parties([credit, unknown], [{"commercant": "TECHNO MADA SARL", "nif_commercant": "5002468135"}])
    assert (credit.party, credit.party_source) == ("TECHNO MADA SARL", "nif")
    assert unknown.party is None
