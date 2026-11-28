"""Les 12 catégories de documents RH : reconnues au type enregistré, au titre, aux champs et au nom de fichier.

Les huit premières sont prioritaires ; les quatre autres sont prévues (classées et listées, sans analyse dédiée).
Un document financier ou un contrat non RH (commercial, location…) n'est jamais classé RH."""

import re
from dataclasses import dataclass

from app.features.contracts.text import fold

# (clé, libellé, prioritaire, sous-types [(libellé, motif sur texte sans accents)])
CATEGORIES: list[tuple[str, str, bool, list[tuple[str, str]]]] = [
    (
        "personnel",
        "Documents du personnel",
        True,
        [
            ("Fiche individuelle", r"fiche (individuelle|du personnel|de renseignements)"),
            ("Registre du personnel", r"registre (unique )?du personnel"),
            ("Organigramme", r"organigramme"),
            ("Formulaire d'identification", r"formulaire d.identification"),
        ],
    ),
    (
        "contrats",
        "Contrats de travail",
        True,
        [
            ("CDI", r"duree indeterminee|\bcdi\b"),
            ("CDD", r"duree determinee|\bcdd\b"),
            ("Contrat de stage", r"(convention|contrat) de stage"),
            ("Contrat d'apprentissage", r"contrat d.apprentissage"),
            ("Avenant au contrat de travail", r"avenant au contrat de travail"),
            ("Contrat de travail", r"contrat de travail|convention de travail"),
        ],
    ),
    (
        "paie",
        "Paie et rémunération",
        True,
        [
            ("Bulletin de paie", r"bulletin (de )?(paie|salaire)|fiche de paie|bulletin_de_paie"),
            ("État des salaires", r"etat (recapitulatif )?des salaires|livre de paie"),
            ("Primes et indemnités", r"etat des primes|primes et indemnites"),
            ("Retenues et cotisations", r"etat des (retenues|cotisations)"),
            ("Justificatif de paiement de salaire", r"justificatif de (paiement de )?salaire"),
        ],
    ),
    (
        "presence",
        "Présence et pointage",
        True,
        [
            ("Feuille de présence", r"feuille de presence|registre de presence"),
            ("Relevé de pointage", r"pointage"),
            ("Heures supplémentaires", r"heures supplementaires"),
            ("Suivi des retards", r"suivi des retards"),
            ("Planning de travail", r"planning de travail"),
        ],
    ),
    (
        "conges",
        "Congés et absences",
        True,
        [
            ("Demande de congé", r"demande de conge"),
            ("Registre des congés", r"registre des conges|etat (recapitulatif )?des conges|planning des conges"),
            ("Autorisation d'absence", r"autorisation d.absence"),
            ("Justificatif d'absence", r"justificatif d.absence|certificat d.absence"),
        ],
    ),
    (
        "recrutement",
        "Recrutement",
        True,
        [
            ("CV", r"curriculum vitae|\bcv\b"),
            ("Lettre de motivation", r"lettre (de )?motivation|candidature (au|pour le) poste"),
            ("Fiche de candidature", r"fiche de candidature"),
            ("Fiche d'entretien", r"fiche d.entretien|compte rendu d.entretien"),
            ("Offre d'emploi", r"offre d.emploi"),
            ("Rapport de sélection", r"rapport de selection"),
        ],
    ),
    (
        "formation",
        "Formation",
        True,
        [
            ("Plan de formation", r"plan de formation"),
            ("Attestation de formation", r"attestation de (suivi de )?formation"),
            ("Certificat de formation", r"certificat de formation|certification"),
            ("Liste des participants", r"liste des participants|feuille d.emargement"),
            ("Rapport de formation", r"rapport de formation|evaluation (a chaud|apres formation)"),
        ],
    ),
    (
        "evaluation",
        "Évaluation et carrière",
        True,
        [
            ("Évaluation professionnelle", r"(rapport|fiche|entretien) d.evaluation|evaluation annuelle"),
            ("Fiche de compétences", r"fiche de competences|referentiel de competences"),
            ("Décision de promotion", r"decision de promotion|promotion"),
            ("Décision de mutation", r"decision de mutation|mutation"),
            ("Plan de développement", r"plan de developpement"),
        ],
    ),
    (
        "disciplinaire",
        "Discipline",
        False,
        [
            ("Lettre d'avertissement", r"avertissement"),
            ("Notification disciplinaire", r"disciplinaire|sanction"),
            ("Rapport d'incident", r"rapport d.incident"),
        ],
    ),
    (
        "depart",
        "Départ du personnel",
        False,
        [
            ("Lettre de démission", r"demission"),
            ("Lettre de licenciement", r"licenciement"),
            ("Rupture conventionnelle", r"rupture conventionnelle"),
            ("Certificat de travail", r"certificat de travail"),
            ("Solde de tout compte", r"solde de tout compte"),
            ("Restitution du matériel", r"restitution (du )?materiel"),
        ],
    ),
    (
        "administratif",
        "Administratif et social",
        False,
        [
            ("Attestation de travail", r"attestation de travail|attestation_de_travail"),
            ("Attestation d'emploi", r"attestation d.emploi"),
            ("Déclaration de cotisations sociales", r"declaration (des )?cotisations|cnaps|ostie"),
            ("Déclaration du personnel", r"declaration (administrative )?du personnel"),
        ],
    ),
    (
        "sante",
        "Santé et sécurité au travail",
        False,
        [
            ("Accident du travail", r"accident (du travail|professionnel)"),
            ("Prévention des risques", r"prevention des risques|document unique"),
            ("Formation à la sécurité", r"formation (a la )?securite"),
            ("Aptitude au travail", r"aptitude (au travail|medicale)|visite medicale"),
        ],
    ),
]
LABELS = {k: label for k, label, _, _ in CATEGORIES}
PRIORITY = {k: p for k, _, p, _ in CATEGORIES}
# Données de santé : comptées et listées, jamais détaillées (noms masqués pour tous)
RESTRICTED = {"sante"}
NOT_HR_TYPES = {
    "facture",
    "recu",
    "avoir",
    "note_de_frais",
    "releve_bancaire",
    "bon_commande",
    "bon_livraison",
    "devis",
    "autorisation_d_ordre_de_virement",
    "enonces",
    "inconnu",
}
EMPLOYEE_CATEGORIES = {
    "personnel",
    "contrats",
    "paie",
    "presence",
    "conges",
    "formation",
    "evaluation",
    "disciplinaire",
    "depart",
    "administratif",
    "sante",
}


@dataclass
class HrClass:
    category: str
    label: str  # sous-type lisible (« Bulletin de paie »)
    evidence: str


def classify(
    doc_type: str | None,
    doc_label: str | None,
    filename: str,
    text: str,
    values: dict,
    contract_category: str | None = None,
) -> HrClass | None:
    """Catégorie RH d'un document, ou None s'il n'est pas RH. `contract_category` : catégorie donnée par l'analyse
    des contrats (seuls les contrats de travail sont RH)."""
    if (doc_type or "") in NOT_HR_TYPES:
        return None
    if doc_type == "contrat" and contract_category is not None and contract_category != "travail":
        return None
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    zones = [
        fold(f"{doc_type or ''} {doc_label or ''}").replace("_", " "),
        fold("\n".join(lines[:10])),
        fold(" ".join(str(v) for k, v in values.items() if k in ("objet", "intitule", "titre", "type_de_document"))),
        fold(filename).replace("_", " "),
    ]
    for zone in zones:
        for key, _, _, subtypes in CATEGORIES:
            for label, pattern in subtypes:
                if re.search(pattern, zone):
                    if key == "contrats" and doc_type not in ("contrat", None) and "contrat" not in zone:
                        continue  # « CDI » cité sur un bulletin ou une attestation : ce n'est pas un contrat
                    return HrClass(key, label, zone[:80])
    return None
