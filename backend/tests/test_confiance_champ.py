"""Confiance d'un champ : plafonnée par la qualité de lecture des mots qui le portent, pas par la page entière."""

from app.features.extraction.pipeline import _build_fields, _find_bbox, _norm

TEXT = "Fournisseur : ACME SARL\nMontant TTC : 1 344 000"


def _words(confs):
    tokens = ["Fournisseur", ":", "ACME", "SARL", "Montant", "TTC", ":", "1", "344", "000"]
    return [
        {"t": t, "p": 1, "x0": i * 0.05, "y0": 0.1, "x1": i * 0.05 + 0.04, "y1": 0.12, "c": c}
        for i, (t, c) in enumerate(zip(tokens, confs, strict=True))
    ]


def test_lecture_du_mot_le_moins_bien_lu():
    words = _words([96, 90, 95, 41, 96, 96, 90, 93, 88, 97])
    box = _find_bbox("ACME SARL", words, [_norm(w["t"]) for w in words])
    assert box["lecture"] == 0.41  # « SARL » mal lu : le champ entier est incertain


def test_confiance_du_champ_plafonnee_par_ses_mots():
    words = _words([96, 90, 95, 41, 96, 96, 90, 93, 88, 97])
    raw = {
        "fournisseur": {"value": "ACME SARL", "confidence": 0.9},
        "montant_ttc": {"value": "1344000", "confidence": 0.9},
    }
    built = _build_fields("facture", raw, TEXT, "ocr", 92.0, words, expected=[])
    assert built["fournisseur"][1] == 0.41  # mot mal lu
    assert built["montant_ttc"][1] == 0.88  # les trois groupes de chiffres bien lus
    assert built["fournisseur"][2]["page"] == 1


def test_valeur_non_localisee_plafonnee_par_la_page():
    raw = {"fournisseur": {"value": "ACME SARL", "confidence": 0.9}}
    built = _build_fields("facture", raw, TEXT, "ocr", 70.0, [], expected=[])
    assert built["fournisseur"][1] == 0.7


def test_pdf_natif_sans_plafond_de_lecture():
    raw = {"fournisseur": {"value": "ACME SARL", "confidence": 0.9}}
    built = _build_fields("facture", raw, TEXT, "pdf-natif", 100.0, [], expected=[])
    assert built["fournisseur"][1] == 0.9
