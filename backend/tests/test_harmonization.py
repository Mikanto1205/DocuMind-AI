"""Harmonisation des champs : garde sémantique, traçabilité, seules les règles validées s'appliquent."""

import pytest

from app.features.extraction import aliases as al


@pytest.mark.parametrize(
    ("alias", "canonical"),
    [
        ("montant_ht", "montant_ttc"),  # champ standard distinct
        ("total_hors_taxe", "montant_ttc"),  # HT ≠ TTC
        ("total_ttc_facture", "montant_ht"),
        ("date_de_cloture", "date_debut"),  # début ≠ fin
        ("date_d_emission_facture", "echeance"),  # émission ≠ échéance
        ("numero_de_livraison", "numero_commande"),  # livraison ≠ commande
        ("total_debit", "total_credits"),
        ("montant_tva", "montant_ttc"),  # déjà associé à « tva » par une correspondance intégrée
        ("x", "montant_ttc"),
        ("total_facture", "champ_inconnu"),
    ],
)
def test_semantically_wrong_associations_are_refused(alias, canonical):
    assert al.conflict_reason(alias, canonical) is not None


@pytest.mark.parametrize(
    ("alias", "canonical"),
    [("total_facture", "montant_ttc"), ("montant_global", "montant_ttc"), ("societe_emettrice", "fournisseur")],
)
def test_legitimate_associations_are_accepted(alias, canonical):
    assert al.conflict_reason(alias, canonical) is None


def test_builtin_correspondences_pass_the_semantic_guard():
    assert {a: c for a, c in al.BUILTIN.items() if al.conflict_reason(a, c)} == {}


def test_harmonized_field_keeps_its_original_name_and_value(monkeypatch):
    monkeypatch.setattr(al, "_learned", lambda: {"total_facture": ("montant_ttc", 42)})
    out = al.apply("facture", {"total_facture": {"value": "1 500 000 Ar", "confidence": 0.9}, "vat": "300 000"})
    assert out["montant_ttc"] == {"value": "1 500 000 Ar", "confidence": 0.9, "source_name": "total_facture",
                                  "alias_rule": 42}  # fmt: skip
    assert out["tva"] == {"value": "300 000", "source_name": "vat", "alias_rule": 0}  # correspondance intégrée
    # Deuxième passage (pipeline après l'IA) : le nom d'origine n'est pas écrasé
    assert al.apply("facture", out)["montant_ttc"]["source_name"] == "total_facture"


def test_only_validated_rules_are_applied(monkeypatch):
    monkeypatch.setattr(al, "_learned", lambda: {})  # proposée / refusée / désactivée : absentes de _learned
    out = al.apply("facture", {"total_facture": "1 500 000"})
    assert out == {"total_facture": "1 500 000"}


def test_rule_only_applies_to_document_types_that_have_the_standard_field(monkeypatch):
    monkeypatch.setattr(al, "_learned", lambda: {"reference_client": ("numero_commande", 7)})
    assert "numero_commande" in al.apply("bon_commande", {"reference_client": "PO-12"})
    assert al.apply("cv", {"reference_client": "PO-12"}) == {"reference_client": "PO-12"}
    assert al.applies_to("numero_commande") == ["bon_commande", "bon_livraison", "facture"]


def test_value_fit_rejects_values_of_another_nature():
    assert al._value_fit("date_emission", ["12/03/2026", "2026-04-01"]) == 1.0
    assert al._value_fit("date_emission", ["SARL Rakoto", "Analakely"]) == 0.0
    assert al._value_fit("montant_ttc", ["1 500 000 Ar", "abc"]) == 0.5
    assert al._value_fit("fournisseur", ["X"]) is None  # nature non jugée


def test_categories_cover_every_standard_field_once():
    fields = [f for c in al.categories() for f in c["fields"]]
    assert sorted(fields) == sorted(al.ALL) and len(fields) == len(set(fields))
