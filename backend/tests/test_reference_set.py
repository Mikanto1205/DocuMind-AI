import pytest

import app.db_models  # noqa: F401  (toutes les relations nommées doivent être déclarées)
from app.features.quality.models import ReferenceCase
from app.features.quality.reference_set import update_values


def _case(**expected):
    return ReferenceCase(name="f.png", doc_type="facture", ocr_text="x", expected=dict(expected))


def test_modifie_et_retourne_les_champs_changes():
    c = _case(numero_facture="FAC-1", montant_ttc="100")
    assert update_values(c, {"numero_facture": " FAC-2 ", "montant_ttc": "100"}) == ["numero_facture"]
    assert c.expected == {"numero_facture": "FAC-2", "montant_ttc": "100"}


def test_valeur_vide_retire_le_champ():
    c = _case(numero_facture="FAC-1", montant_ttc="100")
    assert update_values(c, {"montant_ttc": "  "}) == ["montant_ttc"]
    assert c.expected == {"numero_facture": "FAC-1"}


def test_champ_inconnu_refuse():
    c = _case(numero_facture="FAC-1")
    with pytest.raises(ValueError, match="absent"):
        update_values(c, {"iban": "FR76"})
    assert c.expected == {"numero_facture": "FAC-1"}


def test_au_moins_un_champ():
    c = _case(numero_facture="FAC-1")
    with pytest.raises(ValueError, match="au moins un champ"):
        update_values(c, {"numero_facture": ""})
    assert c.expected == {"numero_facture": "FAC-1"}


def test_validation_lue_dans_l_historique_jamais_la_date_d_ajout():
    import datetime as dt

    from app.features.documents.models import Document
    from app.features.quality.reference_set import _validation

    quand = dt.datetime(2026, 10, 30, 10, 16, tzinfo=dt.UTC)
    ajout = dt.datetime(2026, 11, 6, 16, 45, tzinfo=dt.UTC)
    c = _case(numero_facture="FAC-1")
    c.document_id, c.created_at = 7, ajout
    c.document = Document(validated_at=None)
    assert _validation(c, {7: (quand, "Jean Rakoto")}) == (quand.isoformat(), "Jean Rakoto")
    # Sans événement : date posée par la validation sur le document, auteur inconnu (jamais l'utilisateur courant)
    c.document = Document(validated_at=quand)
    assert _validation(c, {}) == (quand.isoformat(), None)
    # Historique réellement absent : rien d'inventé, et surtout pas la date d'ajout au jeu
    c.document = Document(validated_at=None)
    assert _validation(c, {}) == (None, None)
