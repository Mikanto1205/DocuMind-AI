"""Classification contractuelle : 10 catégories de contrats, documents complémentaires, documents exclus.

Ordre de lecture : le titre (premières lignes) d'abord, puis le corps. Un document financier (facture, bon de
commande, bon de livraison, reçu, justificatif de paiement) n'est jamais classé contrat, même s'il cite un contrat.
Sans indice suffisant : « Type non déterminé » (le document reste à vérifier), jamais une catégorie forcée."""

import re
from dataclasses import dataclass

from app.features.contracts.text import fold

# (clé, libellé, sous-types [(libellé, motif)]) — motifs sur texte sans accents, en minuscules
CATEGORIES: list[tuple[str, str, list[tuple[str, str]]]] = [
    (
        "travail",
        "Contrat de travail",
        [
            ("CDI", r"contrat de travail a duree indeterminee|\bcdi\b"),
            ("CDD", r"contrat de travail a duree determinee|\bcdd\b"),
            ("Contrat de stage", r"convention de stage|contrat de stage"),
            ("Contrat d'apprentissage", r"contrat d.apprentissage"),
            ("Contrat de travail", r"contrat de travail"),
        ],
    ),
    (
        "confidentialite",
        "Accord de confidentialité",
        [
            (
                "Accord de confidentialité (NDA)",
                r"accord de confidentialite|\bnda\b|clause de confidentialite reciproque",
            ),
            ("Accord de non-divulgation", r"non[- ]divulgation|non[- ]disclosure"),
        ],
    ),
    (
        "financement",
        "Contrat de financement",
        [
            ("Contrat de prêt", r"contrat de pret\b|pret (bancaire|a usage)"),
            ("Contrat de crédit", r"contrat de credit|credit[- ]bail|ouverture de credit"),
            ("Convention de financement", r"convention de financement"),
        ],
    ),
    (
        "assurance",
        "Contrat d'assurance",
        [
            ("Assurance professionnelle", r"assurance (responsabilite civile )?professionnelle|police d.assurance rc"),
            ("Assurance de biens", r"assurance (multirisque|de biens|incendie|habitation|des locaux)"),
            ("Contrat d'assurance", r"contrat d.assurance|police d.assurance"),
        ],
    ),
    (
        "location",
        "Contrat de location",
        [
            ("Bail commercial", r"bail commercial"),
            ("Bail professionnel", r"bail professionnel"),
            ("Location de véhicule", r"location (de|d.un) vehicule"),
            ("Location de matériel", r"location (de|du) materiel|location d.equipement"),
            ("Contrat de location", r"contrat de (location|bail)\b|\bbail\b"),
        ],
    ),
    (
        "sous_traitance",
        "Contrat de sous-traitance",
        [
            ("Contrat de sous-traitance", r"sous[- ]traitance|sous[- ]traitant"),
            ("Contrat d'externalisation", r"externalisation|outsourcing|infogerance"),
        ],
    ),
    (
        "transport",
        "Contrat de transport",
        [
            ("Contrat de logistique", r"contrat de logistique|prestations? logistiques?"),
            ("Contrat de transport", r"contrat de transport|transport de marchandises|commissionnaire de transport"),
        ],
    ),
    (
        "achat",
        "Contrat d'achat et de fourniture",
        [
            ("Contrat-cadre d'achat", r"contrat[- ]cadre d.achat|accord[- ]cadre"),
            ("Contrat d'approvisionnement", r"contrat d.approvisionnement"),
            ("Contrat de fourniture", r"contrat (commercial )?de fourniture|fourniture de (materiel|biens|produits)"),
        ],
    ),
    (
        "prestation",
        "Contrat de prestation",
        [
            ("Contrat de maintenance", r"contrat de maintenance|maintenance (preventive|corrective)"),
            ("Contrat de conseil", r"contrat de conseil|mission de conseil|consulting"),
            ("Contrat d'assistance", r"contrat d.assistance|assistance technique"),
            ("Prestation de services", r"prestation(s)? de services?|contrat de prestation"),
        ],
    ),
    (
        "commercial",
        "Contrat commercial",
        [
            ("Contrat de distribution", r"contrat de distribution|distributeur (exclusif|agree)"),
            ("Contrat de partenariat", r"contrat de partenariat|accord de partenariat"),
            ("Représentation commerciale", r"agent commercial|representation commerciale|contrat d.agence"),
            ("Contrat de vente", r"contrat de vente|vente de (biens|marchandises)|acte de vente"),
            ("Contrat commercial", r"contrat commercial"),
        ],
    ),
]
CATEGORY_LABELS = {k: label for k, label, _ in CATEGORIES} | {"indetermine": "Type non déterminé"}

# Documents contractuels complémentaires (rattachés à un contrat principal quand il est identifiable)
COMPLEMENTARY: list[tuple[str, str, str]] = [
    ("avenant", "Avenant", r"\bavenant\b"),
    ("accord_resiliation", "Accord de résiliation", r"accord de resiliation|protocole de resiliation"),
    ("mise_en_demeure", "Lettre de mise en demeure", r"mise en demeure"),
    ("lettre_renouvellement", "Lettre de renouvellement", r"lettre de renouvellement|renouvellement du contrat"),
    ("annexe", "Annexe contractuelle", r"^\s*annexe\b|annexe (n|no|numero|\d)"),
    ("cahier_des_charges", "Cahier des charges contractuel", r"cahier des charges"),
    ("protocole", "Protocole d'accord", r"protocole d.accord"),
    ("convention", "Convention", r"\bconvention\b(?! de (stage|financement))"),  # celles-ci sont des contrats
]
COMPLEMENTARY_LABELS = {k: label for k, label, _ in COMPLEMENTARY}

# Jamais des contrats : chacun a son module (financier, achats) ; ils peuvent seulement être rapprochés d'un contrat
EXCLUDED_TYPES = {
    "facture",
    "bon_commande",
    "bon_livraison",
    "recu",
    "avoir",
    "note_de_frais",
    "releve_bancaire",
    "devis",
    "cv",
    "formulaire",
}
EXCLUDED_TITLE = re.compile(
    r"^\s*(facture|invoice|bon de commande|bon de livraison|recu|justificatif de paiement|avis de paiement)\b"
)
CONTRACT_SIGNALS = re.compile(
    r"entre les soussignes|ci[- ]apres (denomme|designe)|il a ete convenu|les parties (conviennent|sont convenues)"
    r"|fait en \w+ exemplaires|lu et approuve|article (1|premier)\b"
)
CONTRACT_TYPE_HINT = re.compile(r"contrat|avenant|convention|accord|bail|protocole|annexe|nda|mise_en_demeure|cahier")


@dataclass
class Classification:
    kind: str  # "principal", "complementaire" ou "non_contractuel"
    category: str  # clé de CATEGORIES, ou "indetermine"
    subtype: str | None
    complement: str | None  # clé de COMPLEMENTARY
    label: str
    confidence: float
    evidence: str | None
    reason: str


def _title(plain: str) -> str:
    lines = [ln.strip() for ln in plain.splitlines() if ln.strip()]
    return "\n".join(lines[:8])


def classify(text: str, doc_type: str | None = None, doc_label: str | None = None) -> Classification:
    plain = fold(text or "")
    title = _title(plain)
    hint = fold(f"{doc_type or ''} {doc_label or ''}")
    if (doc_type or "") in EXCLUDED_TYPES or any(EXCLUDED_TITLE.search(line) for line in title.splitlines()[:4]):
        return Classification(
            "non_contractuel",
            "indetermine",
            None,
            None,
            "Document non contractuel",
            0.9,
            None,
            "Document financier ou administratif : il relève de son propre module.",
        )
    signals = len(CONTRACT_SIGNALS.findall(plain))
    contractual = doc_type == "contrat" or bool(CONTRACT_TYPE_HINT.search(hint)) or "contrat" in title or signals >= 2

    # Document complémentaire : reconnu à son titre (un contrat principal peut citer « annexe » dans son corps)
    for key, label, pattern in COMPLEMENTARY:
        m = re.search(pattern, title, re.M)
        if m and not re.search(r"^\s*contrat\b", title, re.M):
            category, subtype, _, _ = _category(plain, title)
            return Classification(
                "complementaire",
                category,
                subtype,
                key,
                label,
                0.8,
                m.group(0).strip(),
                f"Titre du document : « {m.group(0).strip()} ».",
            )
    if not contractual:
        return Classification(
            "non_contractuel",
            "indetermine",
            None,
            None,
            "Document non contractuel",
            0.6,
            None,
            "Aucun indice contractuel (titre, « entre les soussignés », articles, signatures).",
        )
    category, subtype, evidence, in_title = _category(plain, title)
    if category == "indetermine":
        return Classification(
            "principal",
            "indetermine",
            None,
            None,
            "Type non déterminé",
            0.4,
            None,
            "Document contractuel, mais aucune catégorie reconnue : à vérifier.",
        )
    return Classification(
        "principal",
        category,
        subtype,
        None,
        subtype or CATEGORY_LABELS[category],
        0.9 if in_title else 0.65,
        evidence,
        "Catégorie lue dans le titre." if in_title else "Catégorie déduite du contenu.",
    )


def _category(plain: str, title: str) -> tuple[str, str | None, str | None, bool]:
    """Catégorie trouvée dans le titre en priorité, sinon dans le corps (premier motif qui correspond)."""
    for zone, in_title in ((title, True), (plain, False)):
        for key, _, subtypes in CATEGORIES:
            for label, pattern in subtypes:
                m = re.search(pattern, zone)
                if m:
                    return key, label, m.group(0), in_title
    return "indetermine", None, None, False
