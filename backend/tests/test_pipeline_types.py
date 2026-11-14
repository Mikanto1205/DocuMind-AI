from types import SimpleNamespace

from app.features.extraction.pipeline import (
    DOC_TYPES,
    _build_fields,
    expected_fields,
    is_named_type,
    normalize_type,
    type_label,
)
from app.features.rules.service import evaluate


class _NoDocs:
    """Session factice : aucun document validé de ce type."""

    def query(self, *a):
        return self

    def filter(self, *a):
        return self

    def order_by(self, *a):
        return self

    def limit(self, *a):
        return self

    def all(self):
        return []


def test_type_reconnu_hors_types_connus():
    t = normalize_type("Autorisation d'ordre de virement")
    assert t == "autorisation_d_ordre_de_virement" and is_named_type(t)
    assert not is_named_type("facture") and not is_named_type("autre") and not is_named_type("document")
    assert type_label("Autorisation d'ordre de virement", t) == "Autorisation d'ordre de virement"
    assert type_label(None, "ordre_virement") == "Ordre virement"
    assert type_label("Facture", "facture") is None  # libellés des types connus : côté interface


OV = (
    "AUTORISATION D'ORDRE DE VIREMENT\nRéférence : OV-2026-0458\nDonneur d'ordre : SOCIÉTÉ MALAGASY TRADING\n"
    "Bénéficiaire : ACME Logistique SA\nMontant : 2 500 000 MGA\nMotif : Règlement facture FA-2026-112\n"
    "Fait à Antananarivo, le 27/10/2026"
)


def test_type_d_apres_le_titre():
    from app.features.extraction.classification import title_type
    from app.features.extraction.heuristics import heuristic_extract

    assert title_type(OV) == ("autorisation_d_ordre_de_virement", "Autorisation d'ordre de virement")
    assert title_type("ACME SARL\nFACTURE N° FA-12\nTotal : 10") == ("facture", "Facture")  # société puis titre
    assert title_type("Note : à régler sous 30 jours\nMontant : 12") is None  # champ, pas un titre
    assert title_type("ATTESTATION DE TRAVAIL") == ("attestation_de_travail", "Attestation de travail")
    h = heuristic_extract(OV)  # « facture » dans le motif ne fait plus classer le document en facture
    assert (
        h["doc_type"] == "autorisation_d_ordre_de_virement"
        and h["doc_type_label"] == "Autorisation d'ordre de virement"
    )
    assert h["fields"]["donneur_d_ordre"]["value"] == "SOCIÉTÉ MALAGASY TRADING"
    assert h["fields"]["beneficiaire"]["value"] == "ACME Logistique SA"
    assert h["fields"]["motif"]["value"] == "Règlement facture FA-2026-112"
    assert "fait_a_antananarivo_le_27_10_2026" not in h["fields"]


# Texte OCR réel d'un formulaire d'adhésion vierge (document n° 13)
BLANK_FORM = """@@ ASSOCIATION ;
64 49 ESPOIR & SOLIDARITÉ
Ensemble pour un avenir meilleur
FORMULAIRE D’ADHESION
| Nom*: Adresse * |
| Prénom * :
Code postal * :
Date de naissance * 5 dad
Sexe*: © Masculin © Féminin © Autre Téléphone *
E-mail *
Membre bienfaiteur (soutien financier)
(_] Solidarité (O Santé (O Autre:
Je joins à ce formulaire un règlement de :
Chèque D Espèces Virement bancaire Autre :
Signature :
© 12rueces Las - 75000 Paris 0123456789 contact@espoir-solidarite tr"""


def test_formulaire_vierge_champs_vides_et_anomalie():
    from app.features.extraction.forms import form_fields
    from app.features.extraction.heuristics import heuristic_extract
    from app.features.rules.service import evaluate

    form = form_fields(BLANK_FORM)
    assert form == {
        "nom": "",
        "adresse": "",
        "prenom": "",
        "code_postal": "",
        "date_de_naissance": "",
        "sexe": "",
        "telephone": "",
        "e_mail": "",
        "signature": None,
    }  # rien d'inventé
    form = {k: v or "" for k, v in form.items()}
    h = heuristic_extract(BLANK_FORM)
    assert h["doc_type"] == "formulaire" and h["fields"]["intitule"]["value"] == "Formulaire d’adhesion"
    values = {"intitule": "Formulaire d’adhesion", **form}
    issues = [i for i in evaluate("formulaire", values, []) if i["kind"] == "document_incomplet"]
    assert issues and issues[0]["severity"] == "haute" and issues[0]["message"].startswith("Document non rempli : 9")


# Texte OCR réel d'un reçu en deux colonnes (document n° 15) : le cartouche « REÇU » et la colonne des valeurs
# sont lus APRÈS le corps et avant leurs libellés
RECU = """ABC SARL
12 rue des Entrepreneurs
75001 Paris
Tél. : 01 23 45 67 89
contact@abc-sarl.fr
Reçu de :
M. Martin Lefèvre
5 rue des Lilas
Objet du paiement
Règlement de la facture n° FA-2025-012
Montant reçu :
Mode de paiement :
Virement bancaire
Arrêté le présent reçu à la somme de :
Mille deux cent euros (1 200,00 €)
Fait à Paris, le 16/04/2025
REÇU
PREUVE DE PAIEMENT
R-2025-032
16/04/2025
Virement bancaire
N° de reçu :
Date d'émission :
Mode de paiement :
Émis par :
ABC SARL
Montant
1 200,00 €
1 200,00 €"""


def test_recu_en_colonnes():
    from app.features.extraction.classification import title_type
    from app.features.extraction.forms import form_fields
    from app.features.extraction.heuristics import heuristic_extract

    assert title_type(RECU) == ("recu", "Reçu")  # le cartouche, pas « facture » du corps
    assert form_fields(RECU) == {
        "tel": "01 23 45 67 89",
        "recu_de": "M. Martin Lefèvre",
        "montant_recu": None,
        "mode_de_paiement": "Virement bancaire",
        "numero_recu": "R-2025-032",
        "date_d_emission": "16/04/2025",
        "emis_par": "ABC SARL",
    }
    h = heuristic_extract(RECU)
    assert h["doc_type"] == "recu" and h["from_title"] and h["fields"]["montant_ttc"]["value"] == "1 200,00"


def test_champs_parasites_du_llm():
    from app.features.extraction.pipeline import _parasite

    for name, value in (("5", "5"), ("pa", "PA"), ("recu", "REÇU"), ("r_2025_032", "R-2025-032")):
        assert _parasite(name, {"value": value}), name
    assert not _parasite("tva", {"value": "20 000"}) and not _parasite("numero_recu", {"value": "R-2025-032"})


def test_formulaire_rempli_et_valeur_incoherente():
    from app.features.extraction.forms import form_fields

    f = form_fields(
        "Nom* : Rakoto  Prénom * : Jean\nDate de naissance * : 12/05/1990\nE-mail * : 5 dad\n"
        "Heure : 10:30\nMontant en lettres : deux mille ariary"
    )
    assert f == {
        "nom": "Rakoto",
        "prenom": "Jean",
        "date_de_naissance": "12/05/1990",
        "e_mail": "",
        "heure": "10:30",
        "montant_en_lettres": "deux mille ariary",
    }


def test_valeur_inventee_ecartee():
    raw = {
        "numero_facture": {"value": "FA-2025-012", "confidence": 0.9},  # recopiée d'un exemple
        "adresse": {"value": "Lot II A 12 Antananarivo", "confidence": 0.8},  # « 12 » ne suffit plus
        "montant": {"value": "2500000 MGA", "confidence": 0.9},
        "beneficiaire": {"value": "ACME Logistique SA", "confidence": 0.9},
    }
    built = _build_fields("autorisation_d_ordre_de_virement", raw, OV, "pdf-natif", 100, [], [])
    assert set(built) == {"montant", "beneficiaire"}


def test_confiance_de_lecture_sans_les_champs_vides():
    from app.features.extraction.pipeline import reading_confidence

    # Formulaire : 1 champ lu à 0,8 + 9 champs vides → 80 % de lecture (et non 8 %) ; le vide est une anomalie
    assert reading_confidence([("Formulaire", 0.8, None)] + [("", 0.0, None)] * 9) == 0.8
    assert reading_confidence([("", 0.0, None)]) is None  # rien de lu : « — », pas « 0 % »


COURS = (
    "[http://mp.cpgedupuydelome.fr] édité le 3 novembre 2017\nEnoncés\n1\nDéterminants\nGroupe symétrique\n"
    "Exercice 1\n[ 02231 ] [Correction]\nSoit n ≥2 et c la permutation circulaire c =\n1\n2\n"
)


def test_document_redige_titre_source_date():
    from app.features.extraction.classification import title_type
    from app.features.extraction.heuristics import heuristic_extract

    assert title_type(COURS) == ("enonces", "Enoncés")
    h = heuristic_extract(COURS)
    got = {k: v["value"] for k, v in h["fields"].items()}
    assert got == {
        "titre": "Déterminants",
        "sujet": "Groupe symétrique",
        "source": "http://mp.cpgedupuydelome.fr",
        "date": "2017-11-03",
    }
    built = _build_fields("enonces", h["fields"], COURS, "pdf-natif", 100, [], [])
    assert built["date"][0] == "2017-11-03" and built["date"][1] > 0  # date en lettres retrouvée dans le texte


def test_structure_sections_et_exercices():
    from app.features.extraction.heuristics import structure

    text = (
        COURS + "Montrer que H est un sous-groupe de (Sn, ◦)\nExercice 2\nTexte\n"
        "Formes multilinéaires alternées\nExercice 3\nSoit F\nExercice 3\n"
    )
    assert structure(text) == (["Groupe symétrique", "Formes multilinéaires alternées"], {"exercice": 3})


def test_consignes_ne_sont_pas_des_champs():
    from app.features.extraction.forms import form_fields
    from app.features.extraction.heuristics import heuristic_extract

    text = (
        COURS
        + (
            "Déterminer la signature de :\nMontrer que l'application φ : E × E →K est bilinéaire\n"
            "Calculer de deux façons :\nRésoudre dans K les systèmes suivants :\n"
        )
        * 3
    )
    assert form_fields(text) == {}
    assert heuristic_extract(text)["fields"]["titre"]["value"] == "Déterminants"


def test_dates_en_lettres_et_indice_de_type():
    import datetime as dt

    from app.features.extraction.classification import has_type_evidence
    from app.features.rules.service import parse_date

    assert parse_date("3 novembre 2017") == dt.date(2017, 11, 3) and parse_date("1er Mai 2026") == dt.date(2026, 5, 1)
    assert parse_date("32 novembre 2017") is None and parse_date("3 brumaire 2017") is None
    schema = "Vérifier / Corriger\nPlateforme AI Document Intelligence\nPiste d'Audit"
    assert not has_type_evidence("cv", schema)  # un schéma n'est pas un CV, même si l'IA le dit
    assert has_type_evidence("facture", "FACTURE N° 12") and has_type_evidence("cv", "Curriculum Vitae\nRakoto")


def test_recopie_du_prompt_ecartee():
    from app.features.extraction.llm import USER_PROMPT, _drop_prompt_copies

    f = {
        "nom": {"value": "TOUJOURS la première ligne en gros caractères (souvent en majuscules)"},
        "titre": {"value": "Vérifier / Corriger"},
    }
    _drop_prompt_copies(f, USER_PROMPT, "Vérifier / Corriger\nRakoto Jean")
    assert list(f) == ["titre"]


def test_aucune_donnee_extraite_est_signalee():
    kinds = lambda values: [i["kind"] for i in evaluate("autre", values, [])]  # noqa: E731
    assert kinds({}) == ["extraction_vide"]
    assert kinds({"a": "", "b": "", "c": "", "d": ""}) == ["extraction_vide"]  # pas aussi « document_incomplet »
    assert "extraction_vide" not in kinds({"reference": "OV-1"})


def test_document_non_rempli_ne_compte_pas_comme_fraude():
    from types import SimpleNamespace as A

    from app.features.anomalies.service import fraud_score

    assert fraud_score([A(kind="document_incomplet", severity="haute", resolved=False)]) == 0
    assert fraud_score([A(kind="doublon", severity="haute", resolved=False)]) == 40


def test_champs_attendus_selon_le_type():
    assert expected_fields(_NoDocs(), 1, "facture", ["inutile"])[:2] == ["fournisseur", "numero_facture"]
    got = expected_fields(_NoDocs(), 1, "ordre_virement", ["Donneur d'ordre", "beneficiaire", "nom_du_champ", 3])
    assert got == ["donneur_d_ordre", "beneficiaire"]  # gabarit et valeur non textuelle écartés
    built = _build_fields(
        "ordre_virement",
        {"beneficiaire": {"value": "ACME", "confidence": 0.9}, "motif": {"value": "Loyer", "confidence": 0.9}},
        "Bénéficiaire : ACME Motif : Loyer",
        "pdf-natif",
        100,
        [],
        ["donneur_d_ordre", "beneficiaire"],
    )
    assert built["beneficiaire"][0] == "ACME" and built["motif"][0] == "Loyer"  # toutes les informations gardées
    assert built["donneur_d_ordre"] == ("", 0.0, None)  # champ attendu manquant, ajouté vide


def test_normalisation_des_types():
    assert normalize_type("Relevé bancaire") == "releve_bancaire"
    assert normalize_type("Bon de commande") == "bon_commande"
    assert normalize_type("reçu") == "recu"
    assert normalize_type("invoice") == "facture"
    assert normalize_type(None) == ""


def test_nouveaux_types_acceptes():
    assert {"releve_bancaire", "formulaire"} <= DOC_TYPES


def test_nom_conserve_pour_formulaire_mais_pas_pour_une_facture():
    raw = {"nom": {"value": "Jean Dupont", "confidence": 0.9}}
    assert _build_fields("formulaire", raw, "Nom : Jean Dupont", "pdf-natif", 100, [])["nom"][0] == "Jean Dupont"
    assert "nom" not in _build_fields("facture", raw, "Nom : Jean Dupont", "pdf-natif", 100, [])


def test_champs_obligatoires_du_releve():
    out = _build_fields("releve_bancaire", {}, "texte", "pdf-natif", 100, [])
    assert {"banque", "solde_initial", "solde_final"} <= set(out)


def test_regex_invalide_ne_plante_pas():
    rule = SimpleNamespace(
        active=True,
        doc_type="*",
        field="numero_facture",
        operator="regex",
        value="(",
        severity="moyenne",
        name="format",
    )
    issues = evaluate("facture", {"numero_facture": "FA-1"}, [rule])
    assert any("invalide" in i["message"] for i in issues)


def test_messages_echec_comprehensibles():
    from app.features.extraction.pipeline import NO_TEXT, user_error

    class FileDataError(Exception):
        pass

    assert "300 dpi" in user_error(ValueError(NO_TEXT))
    assert "mot de passe" in user_error(ValueError("document closed or encrypted"))
    assert "endommagé" in user_error(FileDataError("cannot open broken document"))
    assert "Retraiter" in user_error(RuntimeError("boom"))


def test_champs_d_un_autre_type_ecartes():
    from app.features.extraction.pipeline import _build_fields

    text = "FACTURE N° 2025-045\nTotal TTC 41,25 €\nTVA 3,75 € 0"
    raw = {
        "numero_facture": {"value": "2025-045", "confidence": 0.9},
        "solde_initial": {"value": "0", "confidence": 0.9},
        "total_debits": {"value": "0", "confidence": 0.9},
    }
    built = _build_fields("facture", raw, text, "ocr", 90.0, [])
    assert "numero_facture" in built and "solde_initial" not in built and "total_debits" not in built
    assert "solde_initial" in _build_fields("releve_bancaire", raw, text, "ocr", 90.0, [])


# Facture réelle (OCR) : « Formation des équipes » dans une ligne d'article, cartouche lu « FACTURE 2 »
FACTURE_FORMATION = """GreenConseil
Conseil & Accompagnement
pour un avenir durable
14 avenue du Parc
75016 Paris
Client
Société Horizon
FACTURE 2
N° 2025-032
Date d'émission :
08/04/2025
Référence Désignation Quantité Prix unitaire HT Total HT
= Formation des équipes (sensibilisation aux > 0
CON-003 éco-gestes) 2 350,00 € 700,00 €
Total TTC
5 760,00 €"""


def test_facture_mentionnant_une_formation_reste_une_facture():
    from app.features.extraction.classification import _guess_type, has_type_evidence, title_type
    from app.features.extraction.heuristics import heuristic_extract

    assert title_type(FACTURE_FORMATION)[0] == "facture"  # « FACTURE 2 » : chiffre parasite toléré
    assert _guess_type(FACTURE_FORMATION) == "facture"
    assert heuristic_extract(FACTURE_FORMATION)["doc_type"] == "facture"
    assert not has_type_evidence("cv", FACTURE_FORMATION)  # un seul mot faible ne prouve pas un CV


def test_vrai_cv_reconnu_par_ses_mots_cles():
    from app.features.extraction.classification import _guess_type, has_type_evidence

    cv = "RAKOTO Jean\nDéveloppeur\nCompétences : Python, SQL\nFormation : Master informatique\nLangues : français"
    assert _guess_type(cv) == "cv" and has_type_evidence("cv", cv)
    assert _guess_type("CURRICULUM VITAE\nJean Rakoto") == "cv"
