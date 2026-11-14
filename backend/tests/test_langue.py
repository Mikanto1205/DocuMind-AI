from app.features.extraction.pipeline import detect_language


def test_francais():
    assert detect_language("FACTURE N° 12\nFournisseur : ACME\nMontant TTC : 1 200 000 Ar", None) == "fr"


def test_anglais_sans_mot_cle_facture():
    # avant : « fr » par défaut faute des 5 mots-clés anglais recherchés
    assert detect_language("Bill to the customer\nTotal due on 10/10/2025\nPrice per unit", None) == "en"


def test_arabe_y_compris_formes_de_presentation():
    assert detect_language("فاتورة رقم 12 المبلغ الإجمالي", None) == "ar"
    assert detect_language("ﻓﺎﺗﻮﺭﺓ ﺭﻗﻢ", None) == "ar"  # formes de présentation (sortie OCR fréquente)


def test_document_bilingue_majoritairement_francais():
    assert detect_language("Facture de la société pour le client — Invoice", None) == "fr"


def test_texte_sans_indice_garde_la_langue_du_llm():
    assert detect_language("12345 678", "en") == "en"
    assert detect_language("12345 678", "xx") == "fr"
