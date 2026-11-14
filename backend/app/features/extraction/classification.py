"""Type du document : titre lu en tête de page, mots-clés caractéristiques, noms de champs."""

import re
import unicodedata

# Ligne « Libellé : valeur »
KEY_VALUE = re.compile(r"^[ \t]*([^\W\d_][^:\n]{1,40}?)[ \t]*:[ \t]*(\S[^\n]{0,119}?)[ \t]*$", re.M)
TITLE = re.compile(
    r"facture|invoice|bon\s+de|contrat|contract|re[çc]u\b|receipt|purchase\s+order|relev[ée]|statement|formulaire", re.I
)

# L'ORDRE EST IMPORTANT : CV et Contrat en premier pour éviter qu'ils soient pris pour des factures
TYPE_KEYS = [
    ("cv", ("curriculum vitae", "cv", "compétences", "experience professionnelle", "formation", "langues")),
    ("contrat", ("contrat", "contract", "clause", "signataire", "signature des parties", "entre les soussignés")),
    (
        "releve_bancaire",
        (
            "relevé de compte",
            "releve de compte",
            "relevé bancaire",
            "releve bancaire",
            "bank statement",
            "account statement",
        ),
    ),
    ("bon_livraison", ("bon de livraison", "delivery note", "bordereau de livraison")),
    ("bon_commande", ("bon de commande", "purchase order")),
    ("facture", ("facture", "invoice")),
    ("recu", ("reçu", "receipt")),
    ("formulaire", ("formulaire", "application form")),
]
# Mots entiers : « formation » ne doit pas reconnaître « information », ni « cv » un morceau de mot
TYPE_PATTERNS = [
    (t, re.compile(r"(?<!\w)(?:" + "|".join(re.escape(k) for k in keys) + r")(?!\w)")) for t, keys in TYPE_KEYS
]
# Mots courants dans d'autres documents (« Formation des équipes » sur une facture, « signataire » sur un
# formulaire) : un seul ne suffit pas, il en faut deux différents ; un mot fort (« facture ») suffit seul
WEAK_KEYS = frozenset({"formation", "langues", "compétences", "clause", "signataire"})
MIN_SCORE = 2


def _word(key: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + re.escape(key) + r"(?!\w)")


TYPE_KEY_PATTERNS = [(t, [(k, _word(k)) for k in keys]) for t, keys in TYPE_KEYS]


def type_scores(text: str) -> dict[str, int]:
    """Score par type connu : 2 par mot fort trouvé, 1 par mot faible (chaque mot compté une fois)."""
    low = text.lower()
    scores = {}
    for doc_type, keys in TYPE_KEY_PATTERNS:
        score = sum(1 if key in WEAK_KEYS else 2 for key, pattern in keys if pattern.search(low))
        if score:
            scores[doc_type] = score
    return scores


def keyword_type(text: str) -> str | None:
    """Type le mieux étayé par les mots-clés (score ≥ MIN_SCORE). À égalité, aucun type : un rapport qui cite
    « Facture », « Bon de livraison » et « Reçu » n'est aucun des trois (le titre, lui, est lu avant les mots-clés)."""
    scores = type_scores(text)
    best = max(scores.values(), default=0)
    leaders = [t for t, score in scores.items() if score == best]
    return leaders[0] if best >= MIN_SCORE and len(leaders) == 1 else None


def field_name(raw) -> str:
    """Nom de champ sûr : ASCII minuscule, chiffres et « _ », 60 caractères (taille de la colonne)."""
    s = unicodedata.normalize("NFKD", str(raw)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:60]


# Noms qui ouvrent le titre d'un document (« AUTORISATION D'ORDRE DE VIREMENT », « Note de frais »…) :
# un titre est plus fiable que le corps du texte, qui peut citer d'autres documents (« Règlement facture … »)
DOC_NOUNS = frozenset(
    [
        "autorisation",
        "attestation",
        "certificat",
        "procuration",
        "bulletin",
        "declaration",
        "demande",
        "devis",
        "note",
        "quittance",
        "mandat",
        "convention",
        "proces",
        "avis",
        "bordereau",
        "lettre",
        "rapport",
        "fiche",
        "cheque",
        "avenant",
        "accord",
        "engagement",
        "reconnaissance",
        "permis",
        "extrait",
        "etat",
        "situation",
        "decompte",
        "bilan",
        "budget",
        "police",
        "constat",
        "ordonnance",
        "convocation",
        "decision",
        "arrete",
        "circulaire",
        "memo",
        "requisition",
        "proforma",
        "avoir",
        "ordre",
        "titre",
        "carte",
        "justificatif",
        "recapitulatif",
        "releve",
        "facture",
        "contrat",
        "bon",
        "recu",
        "formulaire",
        "curriculum",
        "cv",
        "authorization",
        "authorisation",
        "certificate",
        "statement",
        "letter",
        "report",
        "form",
        "application",
        "request",
        "notice",
        "quotation",
        "quote",
        "payslip",
        "transfer",
        "agreement",
        "memorandum",
        "voucher",
        "invoice",
        "receipt",
        "contract",
        "order",
        "purchase",
        "delivery",
        "enonces",
        "enonce",
        "exercices",
        "cours",
        "corrige",
        "td",
        "tp",
        "examen",
        "sujet",
        "polycopie",
        "chapitre",
        "devoir",
        "controle",
        "memoire",
        "these",
        "article",
        "presentation",
        "programme",
        "compte_rendu",
    ]
)
TITLE_CUT = re.compile(r"\s+(?:n[°ºo]\s*\.?|no\.|num[eé]ro|r[eé]f\b)|\s*[:#(]|\s+\d", re.I)


def _as_title(line: str) -> tuple[str, str] | None:
    if KEY_VALUE.match(line) and not dict(TYPE_PATTERNS)["facture"].search(line.lower()):
        return None  # « Note : … », « Objet : … » sont des champs, pas des titres (sauf « Facture : n° … »)
    title = TITLE_CUT.split(line, maxsplit=1)[0].strip(" .-–*")
    words = field_name(title).split("_")
    if not (4 <= len(title) <= 90) or not set(words[:2]) & DOC_NOUNS:
        return None
    # Morceau de phrase coupé par l'OCR (« u bon », de « au bon déroulement ») : un titre commence par son nom,
    # ou par un mot en majuscule (« Le bon »)
    if words[0] not in DOC_NOUNS and (len(words[0]) < 2 or title[0].islower()):
        return None
    label = title[:1].upper() + title[1:].lower()
    for doc_type, pattern in TYPE_PATTERNS:
        if pattern.search(title.lower()):
            return doc_type, label
    return field_name(title), label


def title_type(text: str) -> tuple[str, str] | None:
    """(type, intitulé) d'après le titre : type connu (« formulaire », « Formulaire d'adhésion ») ou type nommé
    par le titre (« autorisation_d_ordre_de_virement », « Autorisation d'ordre de virement ») ; None sans titre."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for line in lines[:4]:
        if title := _as_title(line):
            return title
    # Mise en page en colonnes : l'OCR peut lire le cartouche (« REÇU », « FACTURE N° 12 ») après l'en-tête et
    # le corps ; on le reconnaît à un intitulé court, en majuscules, sans chiffre (numéro ou parasite OCR
    # après l'intitulé tolérés : « FACTURE 2 »)
    for line in lines[4:]:
        head = TITLE_CUT.split(line, maxsplit=1)[0].strip()
        letters = re.sub(r"[\W_]", "", head)
        is_heading = letters and head == head.upper() and not re.search(r"\d", head) and len(head.split()) <= 5
        if is_heading and (title := _as_title(line)):
            return title
    return None


def has_type_evidence(doc_type: str, text: str) -> bool:
    """Le texte étaye-t-il ce type connu (un mot fort comme « facture », ou deux mots faibles différents) ?"""
    return type_scores(text).get(doc_type, 0) >= MIN_SCORE


def _guess_type(text: str) -> str:
    if title := title_type(text):
        return title[0]
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for scope in ("\n".join(lines[:6]), text):  # le haut de page prime sur le corps du texte
        if doc_type := keyword_type(scope):
            return doc_type
    return "autre"
