import pytest

from app.features.extraction.llm import _salvage

# Réponse réelle coupée après une boucle de répétition : les champs complets du début restent exploitables
LOOP = (
    '{"doc_type": "facture", "language": "fr", "fields": {"fournisseur": {"value": "Société Échéance Test", '
    '"confidence": 0.9}, "montant_ttc": {"value": "120000", "confidence": 0.8}, "tva": {"value": null, '
    '"confidence": 0.3}, "prix_unitaire": {"value": 100, "confidence": 0.9}, "prix_unitaire_29": {"value": "100", '
    '"confidence": 0.9}, "prix_unitaire_30": {"value": "100", "confidence": 0.9}, "prix_unitaire_'
)


def test_champs_recuperes_sans_la_repetition():
    r = _salvage(LOOP)
    assert r["doc_type"] == "facture" and r["language"] == "fr"
    assert r["fields"] == {
        "fournisseur": {"value": "Société Échéance Test", "confidence": 0.9},
        "montant_ttc": {"value": "120000", "confidence": 0.8},
        "tva": {"value": None, "confidence": 0.3},
        "prix_unitaire": {"value": 100, "confidence": 0.9},
    }


def test_reponse_inexploitable():
    with pytest.raises(ValueError):
        _salvage('{"doc_type": "facture", "fields": {"fournisseur": {"value": "AB')
