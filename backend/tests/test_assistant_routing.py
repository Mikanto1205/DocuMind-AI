"""Assistant : analyse des questions, périodes, références, filtres de paiement, fusion hybride, citations."""

import datetime as dt
from types import SimpleNamespace

import pytest

from app.features.assistant import filters as flt
from app.features.assistant import hybrid
from app.features.assistant.intent import classify, parse_period
from app.features.assistant.service import cite_only_sources

TODAY = dt.date(2026, 11, 19)


@pytest.mark.parametrize(
    ("question", "intent"),
    [
        ("Quelles sont les conditions de paiement prévues dans ce contrat ?", "information"),
        ("Que prévoit le contrat concernant les pénalités de retard ?", "information"),
        ("Quel est le délai accordé au client pour payer ?", "information"),
        ("Combien de temps les dossiers sont-ils conservés ?", "information"),
        ("Trouve la facture FAC-2026-001.", "recherche"),
        ("Affiche les bons de commande contenant la référence CMD-125", "recherche"),
        ("Trouve les contrats signés en octobre 2026", "recherche"),
        ("Quels documents mentionnent une échéance de paiement ?", "recherche"),
        ("Quel est le montant TTC de cette facture ?", "extraction"),
        ("Quelle est sa date d'échéance ?", "extraction"),
        ("Quel est le numéro de compte indiqué sur ce relevé bancaire ?", "extraction"),
        ("Quel est le montant total des factures traitées cette semaine ?", "calcul"),
        ("Combien de factures avons-nous reçues ce mois-ci ?", "calcul"),
        ("Quel est le montant total des factures impayées ?", "calcul"),
        ("Quelle est la moyenne des montants des factures ?", "calcul"),
        ("Compare les montants de ces trois factures", "comparaison"),
        ("Quels fournisseurs proposent les délais de paiement les plus longs ?", "comparaison"),
        ("Résume ce contrat", "resume"),
        ("Quels sont les points importants de ce relevé bancaire ?", "resume"),
    ],
)
def test_questions_are_routed_to_the_right_method(question, intent):
    assert classify(question, [], TODAY).intent == intent


def test_filters_are_extracted():
    p = classify("Quel est le montant total HT des factures impayées du fournisseur ABC SARL en octobre 2026 ?",
                 ["ABC SARL", "Autre"], TODAY)  # fmt: skip
    assert (p.intent, p.metric, p.amount_field, p.payment, p.supplier) == (
        "calcul",
        "sum",
        "montant_ht",
        "impaye",
        "ABC SARL",
    )
    assert (p.period.start, p.period.end) == (dt.date(2026, 10, 1), dt.date(2026, 10, 31))
    assert p.date_basis == "emission"  # facture + période : date d'émission par défaut, annoncée dans la réponse
    assert classify("Combien de factures avons-nous reçues ce mois-ci ?", [], TODAY).date_basis == "traitement"
    assert classify("Quelles factures arrivent à échéance ce mois ?", [], TODAY).date_basis == "echeance"


@pytest.mark.parametrize(
    ("text", "start", "end"),
    [
        ("cette semaine", dt.date(2026, 11, 16), TODAY),
        ("la semaine derniere", dt.date(2026, 11, 9), dt.date(2026, 11, 15)),
        ("le mois dernier", dt.date(2026, 10, 1), dt.date(2026, 10, 31)),
        ("ce trimestre", dt.date(2026, 10, 1), TODAY),
        ("l'annee derniere", dt.date(2025, 1, 1), dt.date(2025, 12, 31)),
        ("du 01/02/2026 au 15/03/2026", dt.date(2026, 2, 1), dt.date(2026, 3, 15)),
        ("en 2025", dt.date(2025, 1, 1), dt.date(2025, 12, 31)),
    ],
)
def test_periods(text, start, end):
    p = parse_period(text, TODAY)
    assert (p.start, p.end) == (start, end)


def test_references_and_quoted_expressions():
    p = classify("Trouve la facture FAC-2026-001 et le bon CMD-125 du 12/03/2026", [], TODAY)
    assert p.references == ["FAC-2026-001", "CMD-125"]  # la date n'est pas une référence
    assert classify("contrats contenant « pénalités de retard »", [], TODAY).phrases == ["pénalités de retard"]
    assert flt.alnum("fac 2026-001") == flt.alnum("FAC-2026-001") == "FAC2026001"


@pytest.mark.parametrize(
    ("values", "status"),
    [
        ({"montant_ttc": "100", "date_paiement": "2026-10-02"}, "paye"),
        ({"montant_ttc": "100", "montant_paye": "40"}, "partiel"),
        ({"montant_ttc": "100", "reste_a_payer": "0"}, "paye"),
        ({"montant_ttc": "100", "echeance": "2026-11-01"}, "en_retard"),
        ({"montant_ttc": "100", "echeance": "2026-12-31"}, "impaye"),
        ({"statut_paiement": "Payée"}, "paye"),
    ],
)
def test_payment_status_is_derived_from_real_data(values, status):
    assert flt.payment_status(values, TODAY) == status


def test_hybrid_fusion_merges_overlapping_passages_and_ranks_double_matches_first():
    doc = SimpleNamespace(id=1)
    other = SimpleNamespace(id=2)
    lexical = [{"doc": other, "score": 2, "matched": [], "excerpt": "B", "page": 1, "start": 10},
               {"doc": doc, "score": 1, "matched": [], "excerpt": "A", "page": 2, "start": 500}]  # fmt: skip
    vector = [{"doc_id": 1, "page": 2, "start": 450, "text": "A'", "score": 0.8},
              {"doc_id": 3, "page": None, "start": 0, "text": "C", "score": 0.5}]  # fmt: skip
    out = hybrid.fuse(lexical, vector)
    assert [p["doc_id"] for p in out] == [1, 2, 3]
    assert out[0]["methods"] == ["lexicale", "vectorielle"] and out[0]["page"] == 2


def test_invented_citations_are_removed():
    assert cite_only_sources("Selon [#1] et [#4, p. 2].", 2) == "Selon [#1] et."
