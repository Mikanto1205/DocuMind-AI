"""Rapport d'évaluation : mesures, statuts des champs, fenêtres de temps (sans base de données)."""

import datetime as dt
from types import SimpleNamespace

import pytest

from app.features.insights.report import field_status, measure, window


def _doc(fields, had_corrections=False):
    return SimpleNamespace(
        had_corrections=had_corrections,
        fields=[SimpleNamespace(name=n, value=v, status=s) for n, v, s in fields],
    )


def test_measure_precision_and_correct_documents():
    docs = [
        _doc([("montant_ttc", "100", "ok"), ("date", "01/01/2026", "ok")]),
        _doc([("montant_ttc", "90", "corrige"), ("echeance", "02/02/2026", "ok")], had_corrections=True),
        _doc([("note", "", "ok")]),  # aucun champ évalué : document non évaluable
    ]
    m = measure(docs)
    assert m["documents"] == 2
    assert m["valeurs"] == 4 and m["erreurs"] == 1
    assert m["precision"] == 75.0 and m["taux_erreur"] == 25.0
    assert m["taux_corrects"] == 50.0
    assert m["precision_dates"] == 100.0 and m["precision_montants"] == 50.0


def test_measure_empty_is_none_not_zero():
    m = measure([])
    assert m["precision"] is None and m["taux_corrects"] is None and m["precision_dates"] is None


def test_document_with_history_of_corrections_is_not_correct():
    assert measure([_doc([("tva", "20", "ok")], had_corrections=True)])["taux_corrects"] == 0.0


@pytest.mark.parametrize(
    ("precision", "evolution", "expected"),
    [
        (70.0, 10.0, "critique"),
        (85.0, 2.0, "amelioration"),
        (85.0, None, "surveiller"),
        (98.0, -1.5, "surveiller"),
        (98.0, 0.0, "stable"),
        (None, None, "stable"),
    ],
)
def test_field_status(precision, evolution, expected):
    assert field_status(precision, evolution) == expected


def test_window_previous_period_has_same_length():
    prev_start, start, end = window(30, "2026-10-01", "2026-10-10")
    assert end - start == start - prev_start == dt.timedelta(days=10)
    with pytest.raises(ValueError):
        window(30, "2026-10-10", "2026-10-01")
    with pytest.raises(ValueError):
        window(30, "10/01/2026", "2026-10-10")
