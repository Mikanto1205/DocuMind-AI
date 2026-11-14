from app.features.insights.learning import _regex_from, _shape
from app.features.integrations.mapping import suggest
from app.features.rules.service import valid_iban


def test_iban():
    assert valid_iban("GB82 WEST 1234 5698 7654 32")
    assert not valid_iban("GB82 WEST 1234 5698 7654 33")


def test_mapping_alias_et_similarite():
    m = suggest(["supplier_name", "total_amount", "vat_amount", "invoice_date"])
    assert m["supplier_name"]["source"] == "fournisseur"
    assert m["total_amount"]["source"] == "montant_ttc"
    assert m["vat_amount"]["source"] == "tva"
    assert m["invoice_date"]["source"] == "date_emission"


def test_alias_accents_et_types_nommes():
    from app.features.extraction.aliases import apply, key

    assert key("Bénéficiaire") == "beneficiaire" and key("compte_a_débiter") == "compte_a_debiter"
    f = {"reference": {"value": "OV-1"}, "total": {"value": "10"}}
    assert set(apply("ordre_virement", f)) == {"reference", "total"}  # type nommé : noms gardés
    assert "montant_ttc" in apply("facture", f)  # type connu : alias appliqués


def test_format_regex():
    assert _shape("FA-2025-001") == _shape("FA-2026-014")
    import re

    assert re.fullmatch(_regex_from("FA-2025-001"), "FA-2026-14")
