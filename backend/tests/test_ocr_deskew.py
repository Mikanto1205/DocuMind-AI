from PIL import Image, ImageDraw

from app.features.extraction.classification import title_type
from app.features.extraction.heuristics import person_name
from app.features.extraction.ocr import _best_angle


def _page(sidebar: bool = False) -> Image.Image:
    """Page de texte droite (lignes noires), éventuellement avec une colonne sombre et une photo comme sur un CV."""
    img = Image.new("L", (700, 1000), 255)
    d = ImageDraw.Draw(img)
    left = 260 if sidebar else 60
    for y in range(60, 950, 34):
        d.rectangle([left, y, 640, y + 10], fill=0)
    if sidebar:
        d.rectangle([0, 0, 220, 1000], fill=40)
        d.polygon([(30, 300), (200, 120), (200, 360)], fill=220)  # forme claire en biais, comme une photo
    return img


def test_page_droite_non_redressee():
    assert _best_angle(_page()) == 0.0


def test_colonne_sombre_non_prise_pour_une_inclinaison():
    assert _best_angle(_page(sidebar=True)) == 0.0


def test_page_penchee_redressee():
    tilted = _page().rotate(-4, resample=Image.BICUBIC, fillcolor=255)
    assert _best_angle(tilted) == 4.0


def test_nom_du_cv():
    colonnes = "a CONTACT\nCompétences\nAssistante Administrative\nJulie Martin\nE-mail : julie.martin@email.com"
    assert person_name(colonnes) == "Julie Martin"
    assert person_name("Lycée Voltaire\nRAKOTO ANDRY\nrakoto.andry@test.mg") == "RAKOTO ANDRY"
    assert person_name("Jean Rakoto\nGestion Administrative") == "Jean Rakoto"
    assert person_name("a CONTACT\n12 rue des Fleurs") is None


def test_morceau_de_phrase_n_est_pas_un_titre():
    assert title_type("u bon\nDéroulement des activités") is None
    assert title_type("Le bon de commande\nArticle : 1")[0] == "bon_commande"
    assert title_type("facture n° 12\nTotal : 100")[0] == "facture"
