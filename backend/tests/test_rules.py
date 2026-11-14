from app.features.rules.service import evaluate, to_number


def test_to_number():
    assert to_number("1 200 000 Ar") == 1200000
    assert to_number("1.200.000,50") == 1200000.5
    assert to_number("1,200,000.50") == 1200000.5
    assert to_number("abc") is None


def test_facture_incoherente():
    values = {
        "fournisseur": "ACME",
        "numero_facture": "FA-1",
        "date_emission": "2025-10-10",
        "montant_ht": "1200000",
        "tva": "144000",
        "montant_ttc": "1500000",
    }
    issues = evaluate("facture", values, [])
    assert any(i["kind"] == "incoherence" for i in issues)


def test_facture_correcte():
    values = {
        "fournisseur": "ACME",
        "numero_facture": "FA-1",
        "date_emission": "2025-10-10",
        "montant_ht": "1200000",
        "tva": "144000",
        "montant_ttc": "1344000",
    }
    assert evaluate("facture", values, []) == []
