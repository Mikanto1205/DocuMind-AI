from app.features.bank.service import amounts_in
from app.features.documents.models import Document, ExtractionField
from app.features.extraction.doctypes import heuristic, num, statement_issues


def _doc(**v):
    return Document(
        doc_type="releve_bancaire", fields=[ExtractionField(name=k, value=x, status="ok") for k, x in v.items()]
    )


def test_num():
    assert num("1 344 000") == 1344000
    assert num("1.344.000,50") == 1344000.5
    assert num("1,344,000.50") == 1344000.5
    assert num("-1 200,5") == -1200.5
    assert num("abc") is None


def test_releve_heuristique():
    text = (
        "Relevé de compte\nBanque : BNI Madagascar\nTitulaire : ACME SARL\nDu 01/09/2025 au 30/09/2025\n"
        "Solde initial : 1 000 000\nTotal des débits : 400 000\nTotal des crédits : 650 000\nSolde final : 1 250 000"
    )
    f = heuristic("releve_bancaire", text)
    assert f["date_fin"]["value"] == "2025-09-30"
    assert f["solde_final"]["value"] == "1 250 000"
    assert f["banque"]["value"] == "BNI Madagascar"


def test_solde_coherent_et_incoherent():
    ok = {"solde_initial": "1000000", "total_debits": "400000", "total_credits": "650000", "solde_final": "1250000"}
    assert statement_issues(_doc(**ok)) == []
    bad = statement_issues(_doc(**{**ok, "solde_final": "1300000"}))
    assert bad and bad[0]["kind"] == "incoherence"


def test_montants_du_releve_sans_les_dates():
    a = amounts_in("10/09/2025 VIR ACME 1 344 000,00\nREF 2025")
    assert 1344000.0 in a and 2025.0 in a
    assert 10.0 not in a
