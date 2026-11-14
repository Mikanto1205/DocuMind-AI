"""Calculs de la page Apprentissage : rien n'est inventé quand la donnée manque."""

import datetime as dt
from types import SimpleNamespace

from app.features.insights.learning import _daily, _precision, _variation


def _field(value, status="ok"):
    return SimpleNamespace(value=value, status=status)


def test_evolution_non_calculable_sans_periode_precedente():
    assert _variation(5, 0) is None
    assert _variation(5, None) is None
    assert _variation(None, 4) is None


def test_evolution_calculee():
    assert _variation(12, 10) == 20.0
    assert _variation(5, 10) == -50.0


def test_precision_part_des_champs_non_corriges():
    fields = [_field("A"), _field("B"), _field("C", "corrige"), _field("D")]
    assert _precision(fields) == 75.0


def test_precision_ignore_les_champs_vides_jamais_corriges():
    assert _precision([_field("A"), _field(""), _field(None)]) == 100.0
    assert _precision([_field("", "corrige")]) == 0.0  # vidé par un opérateur : c'était une erreur


def test_precision_sans_champ():
    assert _precision([]) is None


def test_serie_quotidienne_complete():
    start = dt.datetime(2026, 11, 1, 10, tzinfo=dt.UTC)
    dates = [start + dt.timedelta(days=1), start + dt.timedelta(days=1, hours=3), start + dt.timedelta(days=3)]
    serie = _daily(dates, start, 3)
    assert [p["valeur"] for p in serie] == [0, 2, 0, 1]
    assert serie[0]["date"] == "2026-11-01"
