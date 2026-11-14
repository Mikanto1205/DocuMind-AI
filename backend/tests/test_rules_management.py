"""Règles métier : nouveaux opérateurs, simulation (check_rule) et diagnostic de configuration."""

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.features.rules.schemas import RuleIn
from app.features.rules.service import check_rule, diagnose, evaluate, field_kind


def rule(operator, value=None, field="montant_ttc", doc_type="facture", rid=1, active=True, name="R"):
    return SimpleNamespace(
        id=rid, name=name, doc_type=doc_type, field=field, operator=operator, value=value,
        severity="moyenne", active=active,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("op", "value", "found", "outcome"),
    [
        ("lte", "50000", "120 000", "non_respectee"),
        ("lte", "50000", "40 000", "respectee"),
        ("neq", "0", "0", "non_respectee"),
        ("eq", "ABC SARL", "abc  sarl", "respectee"),  # texte : casse et espaces ignorés
        ("contains", "abc", "Société ABC Solutions", "respectee"),
        ("contains", "xyz", "Société ABC", "non_respectee"),
        ("gt", "10", "non lisible", "donnees_insuffisantes"),
        ("required", None, "", "non_respectee"),
        ("empty", None, "", "respectee"),
        ("lte", "50000", "", "champ_absent"),
    ],
)
def test_check_rule_outcomes(op, value, found, outcome):
    result = check_rule(rule(op, value), "facture", {"montant_ttc": found})
    assert result["outcome"] == outcome
    assert (result["issue"] is not None) == (outcome == "non_respectee")
    assert result["explanation"]


def test_check_rule_other_doc_type_is_not_applicable():
    assert check_rule(rule("required"), "cv", {})["outcome"] == "non_applicable"


def test_evaluate_ignores_inactive_rules_and_uses_check_rule():
    values = {"montant_ttc": "120000"}
    assert any("non respectée" in i["message"] for i in evaluate("facture", values, [rule("lte", "50000")]))
    assert not [i for i in evaluate("facture", values, [rule("lte", "50000", active=False)]) if "Règle" in i["message"]]


def test_rule_in_validates_value_against_operator():
    base = {"name": "Seuil", "field": "montant_ttc", "doc_type": "facture"}
    with pytest.raises(ValidationError):
        RuleIn(**base, operator="lte", value="beaucoup")  # nombre attendu
    with pytest.raises(ValidationError):
        RuleIn(**base, operator="contains")  # valeur attendue manquante
    assert RuleIn(**base, operator="required", value="ignoré").value is None


def test_diagnose_conflicts_duplicates_and_errors():
    rules = [
        rule("gt", "1000", rid=1, name="Min"),
        rule("lt", "500", rid=2, name="Max"),  # incompatible avec « Min »
        rule("gt", "1000", rid=3, name="Min bis"),  # doublon de « Min »
        rule("lte", "abc", rid=4, name="Mal saisie"),  # erreur : pas un nombre
        rule("required", field="champ_inconnu", rid=5, name="Inconnu"),
        rule("gt", "1000", rid=6, name="Inactive", active=False),  # inactive : ni conflit ni doublon
    ]
    p = diagnose(rules, {"facture": {"montant_ttc"}})
    assert any("Conflit" in x["message"] for x in p[1]) and any("Conflit" in x["message"] for x in p[2])
    assert any("Doublon" in x["message"] for x in p[3])
    assert [x["niveau"] for x in p[4]] == ["erreur"]
    assert any("jamais été extrait" in x["message"] for x in p[5])
    assert p[6] == []


def test_compatible_bounds_are_not_a_conflict():
    p = diagnose([rule("gte", "100", rid=1), rule("lte", "100", rid=2)], {"facture": {"montant_ttc"}})
    assert p == {1: [], 2: []}


def test_field_kind():
    assert field_kind("montant_ttc") == "number" and field_kind("echeance") == "date" and field_kind("nom") == "text"
