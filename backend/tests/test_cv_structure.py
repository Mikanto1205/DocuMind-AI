"""Lecture des CV par sections. Le cas de référence est le texte OCR réel du CV de Julie Martin (jeu de test :
ces valeurs ne doivent jamais servir de valeurs par défaut dans le moteur)."""

from app.features.extraction.cv import _date, _split_place, parse_cv
from app.features.extraction.heuristics import heuristic_extract

# Texte produit par Tesseract sur le document (deux colonnes : la colonne de gauche est lue en premier)
JULIE_OCR = """a CONTACT
06 12 34 56 78
D] julie.martin@email.com‏
Q 12 rue des Fleurs
75001 Paris
fin] linkedin.com/in/julie-martin
© compétences
Gestion administrative
Accueil téléphonique
Rédaction de courriers et e-mails
Organisation et planification
Maîtrise des outils bureautiques
(Word, Excel, PowerPoint)
Gestion de dossiers
Sens du contact et de l'écoute
© LANGUES
e Francais : langue maternelle
٠ Anglais : niveau B1
٠ Espagnol : niveau A2
vw CENTRES D'INTÉRÊT
e Voyages
e Lecture
« Sport (yoga)
e Photographie
Julie Martin
Assistante administrative
Organisée, rigoureuse et dynamique, je souhaite mettre
mes compétences au service de votre entreprise afin de
contribuer a la bonne gestion administrative et au bon
déroulement des activités quotidiennes.
EXPÉRIENCE PROFESSIONNELLE
Sept. 2021 - Aujourd'hui ABC SARL - Paris
Assistante administrative
* Accueil téléphonique et physique des clients
٠ Gestion des courriers et e-mails
٠ Suivi des dossiers et des factures
« Planification des rendez-vous et des réunions
« Classement et archivage des documents
Janv. 2019 - Août 2021 TechnoFournitures - Lyon
Assistante administrative
« Saisie et mise à jour des bases de données
٠ Suivi des commandes et des livraisons
٠ Préparation des documents administratifs
* Contact avec les fournisseurs
Sept. 2017 - Déc. 2018 Mairie de Paris (stage)
Stagiaire en administration
٠ Classement et archivage des dossiers
٠ Aide à la rédaction de courriers
٠ Accueil du public et gestion des appels
FORMATION
2017 - 2019 BTS Gestion de la PME
Lycée Voltaire - Paris
2015 - 2017 Baccalauréat STMG (option gestion)
Lycée Rabelais - Paris
* INFORMATIONS COMPLÉMENTAIRES
Permis B - Véhiculée
Disponible immédiatement
ABC SARL - 12 rue des Entrepreneurs - 75001 Paris
Tél. : 01 23 45 67 89
» Matin
Entreprise"""


def _julie():
    result = parse_cv(JULIE_OCR)
    assert result is not None
    return result["structure"], result["fields"]


def test_identite_et_contact():
    s, f = _julie()
    assert s["identite"]["nom_complet"] == "Julie Martin"
    assert s["identite"]["profession"] == "Assistante administrative"
    assert s["identite"]["presentation"].startswith("Organisée, rigoureuse et dynamique")
    assert s["contact"] == {
        "telephone": "06 12 34 56 78",
        "email": "julie.martin@email.com",
        "adresse": "12 rue des Fleurs",
        "code_postal": "75001",
        "ville": "Paris",
        "linkedin": "linkedin.com/in/julie-martin",
        "liens": [],
    }


def test_prenom_et_nom_non_tranches_quand_ambigus():
    s, _ = _julie()
    assert s["identite"]["prenom"] is None and s["identite"]["nom_famille"] is None  # « Julie Martin » : ambigu
    other = parse_cv("CONTACT\nmarie@x.fr\nCOMPÉTENCES\nExcel\nMarie DUPONT\nComptable")["structure"]
    assert (other["identite"]["prenom"], other["identite"]["nom_famille"]) == ("Marie", "DUPONT")


def test_telephone_personnel_distinct_du_telephone_entreprise():
    s, f = _julie()
    assert f["telephone"]["value"] == "06 12 34 56 78"
    tiers = s["informations_complementaires"]["coordonnees_tierces"]
    assert tiers == [{"texte": "ABC SARL - 12 rue des Entrepreneurs - 75001 Paris", "telephone": "01 23 45 67 89"}]
    assert f["telephone_tiers"]["value"] == "01 23 45 67 89"


def test_trois_experiences_completes():
    s, _ = _julie()
    exp = s["experiences"]
    assert [(e["entreprise"], e["ville"]) for e in exp] == [
        ("ABC SARL", "Paris"),
        ("TechnoFournitures", "Lyon"),
        ("Mairie de Paris (stage)", None),
    ]
    assert [(e["date_debut"], e["date_fin"], e["actuel"]) for e in exp] == [
        ("2021-09", None, True),
        ("2019-01", "2021-08", False),
        ("2017-09", "2018-12", False),
    ]
    assert [e["poste"] for e in exp] == [
        "Assistante administrative",
        "Assistante administrative",
        "Stagiaire en administration",
    ]
    assert [len(e["missions"]) for e in exp] == [5, 4, 3]
    assert exp[0]["missions"][0] == "Accueil téléphonique et physique des clients"
    assert exp[2]["type"] == "stage"


def test_deux_formations():
    s, _ = _julie()
    assert [
        (f["diplome"], f["etablissement"], f["ville"], f["date_debut"], f["date_fin"]) for f in s["formations"]
    ] == [
        ("BTS Gestion de la PME", "Lycée Voltaire", "Paris", "2017", "2019"),
        ("Baccalauréat STMG (option gestion)", "Lycée Rabelais", "Paris", "2015", "2017"),
    ]
    assert s["formations"][1]["specialisation"] == "option gestion"


def test_sept_competences_dont_ligne_prolongee():
    s, _ = _julie()
    assert s["competences"] == [
        "Gestion administrative",
        "Accueil téléphonique",
        "Rédaction de courriers et e-mails",
        "Organisation et planification",
        "Maîtrise des outils bureautiques (Word, Excel, PowerPoint)",
        "Gestion de dossiers",
        "Sens du contact et de l'écoute",
    ]


def test_langues_et_complements():
    s, _ = _julie()
    assert [(lang["nom"], lang["niveau"], lang["cecrl"], lang["maternelle"]) for lang in s["langues"]] == [
        ("Francais", "langue maternelle", None, True),
        ("Anglais", "niveau B1", "B1", False),
        ("Espagnol", "niveau A2", "A2", False),
    ]
    info = s["informations_complementaires"]
    assert info["centres_interet"] == ["Voyages", "Lecture", "Sport (yoga)", "Photographie"]
    assert (info["permis"], info["mobilite"], info["disponibilite"]) == ("B", "Véhiculée", "Disponible immédiatement")
    assert info["autres"] == ["Matin", "Entreprise"]  # conservé tel quel, jamais supprimé ni interprété


def test_champs_plats_recopient_le_document():
    _, f = _julie()
    assert f["experience_1"]["value"] == "Sept. 2021 - Aujourd'hui ABC SARL - Paris\nAssistante administrative"
    assert f["formation_2"]["value"] == "2015 - 2017 Baccalauréat STMG (option gestion)\nLycée Rabelais - Paris"
    assert f["centres_interet"]["value"] == "Voyages, Lecture, Sport (yoga), Photographie"
    assert "tel" not in f  # plus de champ dupliqué ambigu


def test_rien_n_est_invente_quand_une_section_manque():
    s = parse_cv("CONTACT\nleo@exemple.fr\nCOMPÉTENCES\nSoudure\nLeo Durand")["structure"]
    assert s["experiences"] == [] and s["formations"] == [] and s["langues"] == []
    assert s["contact"]["telephone"] is None and s["informations_complementaires"]["permis"] is None


def test_texte_sans_sections_rend_la_main():
    assert parse_cv("Lettre de motivation\nMadame, Monsieur,") is None


def test_pipeline_local_utilise_la_structure():
    result = heuristic_extract("CURRICULUM VITAE\n" + JULIE_OCR)
    assert result["doc_type"] == "cv"
    assert result["structured"]["experiences"][1]["entreprise"] == "TechnoFournitures"
    assert result["fields"]["telephone"]["value"] == "06 12 34 56 78"
    assert "tel" not in result["fields"]


def test_dates_et_lieux():
    assert _date("Sept. 2021") == "2021-09" and _date("Août 2021") == "2021-08" and _date("2017") == "2017"
    assert _date("Aujourd'hui") is None
    assert _split_place("ABC SARL - Paris") == ("ABC SARL", "Paris")
    assert _split_place("Mairie de Paris (stage)") == ("Mairie de Paris (stage)", None)
