import pytest

from app.features.extraction.classification import _guess_type, keyword_type
from app.features.extraction.heuristics import heuristic_extract, supplier_name

# Impression d'une page de statistiques : un tableau cite plusieurs types de documents
RAPPORT = (
    "03/11/2026 11:05\nAnalytique & apprentissage\nDocuMind Al\nPrévisions de trésorerie\nDocuments traités\n20\n"
    "Par type de document\nTYPE\nBon de livraison\nEnonces\nFacture\nReçu\n"
)


def test_rapport_qui_cite_plusieurs_types_n_en_prend_aucun():
    assert keyword_type(RAPPORT) is None
    result = heuristic_extract(RAPPORT)
    assert result["doc_type"] == "autre"
    assert "fournisseur" not in result["fields"]
    assert result["fields"]["titre"]["value"] == "Analytique & apprentissage"


def test_type_net_conserve():
    assert _guess_type("Société ACME\nVeuillez régler la facture ci-dessous") == "facture"
    assert keyword_type("Contrat de service, clause 3, facture jointe") == "contrat"  # contrat + clause > facture


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Fournisseur : ACME Madagascar\nDate : 10/10/2025", "ACME Madagascar"),
        ("03/11/2026 11:05\nSociété Bati\nTotal", "Société Bati"),  # une date n'est pas un fournisseur
        ("12 rue des Entrepreneurs\nABC SARL", "ABC SARL"),  # une adresse non plus
        ("$ Le Petit Café\nMenu", "Le Petit Café"),  # symbole parasite de l'OCR
        ("فاتورة رقم 777-2026\nACME", "ACME"),
        ("FACTURE N° 12\nsite : www.acme.mg\ncontact@acme.mg\nGreenConseil", "GreenConseil"),
    ],
)
def test_fournisseur(text, expected):
    assert supplier_name(text)[0] == expected


def test_pas_de_fournisseur_plutot_qu_une_valeur_fausse():
    assert supplier_name("03/11/2026 11:05\n12 rue des Fleurs\n42") is None
