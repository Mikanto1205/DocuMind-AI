"""Lecture financière d'un document : catégorie, sens, tiers, montants, devise, dates et verdict d'analyse.

Tout vient des valeurs réellement extraites (et validées quand c'est le cas) ; rien n'est complété ou deviné.
Les montants sont lus avec l'analyseur des règles métier (to_number) puis manipulés en Decimal ; deux devises
ne sont jamais additionnées. Une devise absente reste « devise non précisée »."""

import datetime as dt
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal

from app.core.config import settings
from app.features.assistant import filters as flt
from app.features.assistant.analytics import currency as field_currency
from app.features.documents.models import Document
from app.features.integrations.transform import CURRENCIES
from app.features.rules.service import parse_date, to_number

NO_CURRENCY = "devise non précisée"
PROCESSED = flt.PROCESSED  # à valider, validé, intégré : documents réellement analysés
VALIDATED = flt.VALIDATED

# Types financiers reconnus par DocuMind (extraction/pipeline.DOC_TYPES et types reconnus par l'IA)
CATEGORIES = {
    "facture": "Factures",
    "avoir": "Avoirs",
    "paiement": "Paiements",
    "depense": "Dépenses",
    "releve": "Relevés bancaires",
}
TYPE_CATEGORY = {
    "facture": "facture",
    "avoir": "avoir",
    "recu": "paiement",
    "note_de_frais": "depense",
    "releve_bancaire": "releve",
}
TYPE_LABELS = {
    "facture": "Facture",
    "avoir": "Avoir",
    "recu": "Reçu / justificatif de paiement",
    "note_de_frais": "Note de frais",
    "releve_bancaire": "Relevé bancaire",
}
# Types reconnus par l'IA (libellé libre) : un ordre de virement ou un justificatif de paiement est un paiement
_PAYMENT_TYPE = re.compile(r"virement|paiement|reglement|remise_de_cheque|cheque")

DATE_FIELDS = ("date_emission", "date_d_emission", "date", "date_d_execution", "date_paiement", "date_de_paiement")
DUE_FIELDS = ("echeance", "date_d_echeance", "date_echeance")


def category(doc_type: str | None) -> str | None:
    t = (doc_type or "").lower()
    if t in TYPE_CATEGORY:
        return TYPE_CATEGORY[t]
    if _PAYMENT_TYPE.search(t):
        return "paiement"
    return None


def financial_types(types: list[str]) -> list[str]:
    return [t for t in types if category(t)]


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def own_names() -> list[str]:
    return [fold(x) for x in settings.FINANCE_OWN_NAMES.split(",") if len(fold(x)) >= 3]


def is_own(*values: str | None) -> bool:
    names = own_names()
    return bool(names) and any(n in fold(v) for v in values if v for n in names)


CURRENCY_FIELDS = ("devise", "devise_du_compte", "monnaie", "currency")
# Noms de champs réellement produits par l'extraction pour chaque information (variantes selon les modèles)
AMOUNT_FIELDS = {
    "facture": ("montant_ttc", "total_ttc", "net_a_payer", "montant", "total"),
    "avoir": ("montant_ttc", "total_ttc", "total_ttc_de_l_avoir", "montant_de_l_avoir", "montant", "total"),
    "paiement": ("montant_ttc", "montant", "montant_paye", "montant_recu", "total"),
    "depense": (
        "montant_ttc", "total_des_frais", "total_frais", "total_des_depenses", "montant_total", "total", "montant",
    ),
    "releve": ("solde_final", "nouveau_solde", "solde_au"),
}  # fmt: skip
EMPLOYEE_FIELDS = (
    "salarie", "employe", "nom_employe", "nom_du_salarie", "collaborateur", "declarant", "demandeur", "nom",
)  # fmt: skip
# Phrase du texte qui annonce un montant : « Le montant de 816 000 MGA », « Solde final au 25/11/2026 : 17 525 000 MGA »
TEXT_LABELS = {
    "facture": r"total\s+ttc|net\s+[àa]\s+payer|montant\s+ttc",
    "avoir": r"total\s+ttc(?:\s+de\s+l.avoir)?|montant\s+de\s+l.avoir|le\s+montant\s+de",
    "paiement": r"montant\s+(?:re[çc]u|pay[ée]|de)",
    "depense": r"total\s+des\s+(?:frais|d[ée]penses)(?:\s+d[ée]clar[ée]es)?|total\s+[àa]\s+rembourser",
    "releve": r"solde\s+final|nouveau\s+solde",
}
_AMOUNT = r"(\d{1,3}(?:[ \u00a0\u202f.,]\d{3})*(?:[.,]\d{1,2})?)"
_CUR = r"(MGA|Ariary|Ar|EUR|€|USD|\$|XOF|FCFA|CHF|GBP|£)"
_PERIOD = re.compile(r"(\d{1,2}/\d{1,2}/\d{4})\s*(?:au|à|-|–)\s*(\d{1,2}/\d{1,2}/\d{4})")


def _currency_token(text: str | None) -> str | None:
    for tok in re.findall(r"[^\d\s.,:;()]+", text or ""):
        code = CURRENCIES.get(tok.lower().strip(" ."))
        if code:
            return code
        if len(tok) == 3 and tok.isalpha() and tok.isupper():
            return tok
    return None


def amount_currency(v: dict, raw: str | None) -> str:
    """Devise lue dans un champ devise (« MGA Ariary malgache » compris), sinon dans le montant lui-même."""
    cur = field_currency(v)
    if cur != NO_CURRENCY:
        return cur
    for name in CURRENCY_FIELDS[1:]:
        code = _currency_token(v.get(name))
        if code:
            return code
    return _currency_token(raw) or NO_CURRENCY


def amount_in_text(cat: str, texts: list[str]) -> tuple[str | None, str | None]:
    """Montant annoncé par une phrase explicite du document, sur une seule ligne (jamais un nombre isolé) :
    le nombre doit suivre le libellé et être précédé d'un « : » ou suivi d'une devise. Renvoie (montant, devise)."""
    label = TEXT_LABELS.get(cat)
    if not label:
        return None, None
    date = r"(?:\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}[^\d\n]{0,6})?"
    rx = re.compile(rf"(?:{label})[^\d\n:]{{0,25}}{date}(:?)\s*{_AMOUNT}\s*{_CUR}?", re.I)
    for text in texts:
        for line in (text or "").splitlines():
            m = rx.search(line)
            if m and (m.group(1) or m.group(3)):
                cur = m.group(3)
                return m.group(2), (CURRENCIES.get(cur.lower(), cur) if cur else None)
    return None, None


def _dec(raw: str | None) -> Decimal | None:
    n = to_number(raw) if raw else None
    return Decimal(str(n)) if n is not None else None


def first(v: dict, names: tuple[str, ...]) -> str | None:
    return next((v[n] for n in names if v.get(n)), None)


def period_end(v: dict) -> dt.date | None:
    m = _PERIOD.search(v.get("periode") or v.get("period") or "")
    return parse_date(m.group(2)) if m else None


@dataclass
class FinDoc:
    doc: Document
    values: dict
    category: str
    type_label: str
    direction: str | None  # facture : "fournisseur" (à payer) / "client" (à encaisser) ; paiement : "entrant"/"sortant"
    party: str | None
    party_role: str
    amount: Decimal | None
    currency: str
    ht: Decimal | None
    tva: Decimal | None
    date: dt.date | None
    date_source: str  # "document" ou "import"
    due: dt.date | None
    duplicate: bool
    amount_source: str = "champ"  # "champ" (valeur extraite) ou "texte" (phrase explicite du document)
    party_source: str = "champ"  # "champ" ou "nif" (retrouvé par le NIF sur un autre document)
    open_anomalies: list = field(default_factory=list)
    verdict: str = "conforme"
    reasons: list[str] = field(default_factory=list)
    payment: str | None = None


def read(d: Document) -> FinDoc | None:
    cat = category(d.doc_type)
    if not cat:
        return None
    v = flt.values(d)
    raw_amount = first(v, AMOUNT_FIELDS[cat])
    amount, source, text_cur = _dec(raw_amount), "champ", None
    if amount is None:  # phrase explicite dans une valeur extraite ou dans le texte lu
        raw_amount, text_cur = amount_in_text(cat, [*v.values(), d.ocr_text or ""])
        amount, source = _dec(raw_amount), "texte"
    direction, party, role = None, None, "Tiers"
    if cat in ("facture", "avoir"):
        client = first(v, ("client", "nom_client"))
        supplier = first(v, ("fournisseur", "emetteur", "societe", "raison_sociale"))
        if is_own(supplier):
            direction, party, role = "client", client, "Client"
        else:
            direction, party, role = "fournisseur", supplier, "Fournisseur"
    elif cat == "paiement":
        payee = first(v, ("beneficiaire", "commercant", "emis_par", "recu_de"))
        payer = first(v, ("payeur", "donneur_d_ordre"))
        if is_own(payee):
            direction, party, role = "entrant", payer, "Payeur"
        elif is_own(payer):
            direction, party, role = "sortant", payee, "Bénéficiaire"
        else:
            party, role = payee or payer, "Bénéficiaire" if payee else "Payeur"
    elif cat == "depense":
        party, role = first(v, (*EMPLOYEE_FIELDS, "commercant")), "Salarié"
    else:
        party, role = first(v, ("banque", "titulaire")), "Banque"
    when = parse_date(first(v, ("date_fin",) if cat == "releve" else DATE_FIELDS)) or period_end(v)
    if when is None and cat == "releve":
        when = parse_date(v.get("date"))
    currency = NO_CURRENCY
    if amount is not None:
        currency = amount_currency(v, raw_amount)
        if currency == NO_CURRENCY and text_cur:
            currency = text_cur
    return FinDoc(
        doc=d,
        values=v,
        category=cat,
        type_label=TYPE_LABELS.get(d.doc_type) or d.doc_type_label or d.doc_type.replace("_", " ").capitalize(),
        direction=direction,
        party=party,
        party_role=role,
        amount=amount,
        currency=currency,
        ht=_dec(v.get("montant_ht")),
        tva=_dec(v.get("tva")),
        date=when or (d.created_at.date() if d.created_at else None),
        date_source="document" if when else "import",
        due=parse_date(first(v, DUE_FIELDS)),
        duplicate=False,
        amount_source=source if amount is not None else "champ",
    )


def resolve_parties(docs: list[FinDoc], all_values: list[dict]) -> None:
    """Tiers absent mais NIF présent : nom retrouvé sur un autre document où ce même NIF est associé à un nom
    (nif_commercant → commercant, nif_fournisseur → fournisseur…). Jamais deviné : NIF identique exigé."""
    names: dict[str, str] = {}
    for v in all_values:
        for k, nif in v.items():
            if k.startswith("nif_") and v.get(k[4:]):
                names.setdefault(re.sub(r"\D", "", nif), v[k[4:]])
    for f in docs:
        nif = re.sub(r"\D", "", f.values.get("nif") or f.values.get("nif_fournisseur") or "")
        if not f.party and len(nif) >= 6 and nif in names:
            f.party, f.party_source = names[nif], "nif"


def judge(f: FinDoc, open_anomalies: list) -> None:
    """Verdict de l'analyse : « anomalie » (anomalie ouverte), « a_verifier » (pas encore validé par un humain,
    montant illisible ou dossier escaladé), sinon « conforme »."""
    f.open_anomalies = open_anomalies
    f.duplicate = any(a.kind == "doublon" for a in open_anomalies)
    reasons = []
    if open_anomalies:
        f.verdict = "anomalie"
        reasons.append(f"{len(open_anomalies)} anomalie(s) ouverte(s)")
    if f.doc.status not in VALIDATED:
        reasons.append("données pas encore validées par un humain")
    if f.category != "releve" and f.amount is None:
        reasons.append("montant absent ou illisible")
    elif f.amount_source == "texte":
        reasons.append("montant lu dans le texte, à confirmer (champ non extrait)")
    if f.doc.escalated:
        reasons.append("dossier escaladé")
    if f.verdict != "anomalie":
        f.verdict = "a_verifier" if reasons else "conforme"
    f.reasons = reasons


def classify_anomaly(kind: str, message: str) -> str:
    """Famille d'anomalie pour le graphique, d'après le type et le message réellement produits par les contrôles."""
    m = fold(message)
    if kind == "doublon":
        return "doublon"
    if kind == "incoherence" and re.search(r"\b(ht|ttc|tva|total|somme|calcul)\b", m):
        return "calcul"
    if kind == "montant_anormal" or (kind == "fraude" and "meme montant" in m):
        return "montant"
    if kind == "incoherence" and re.search(r"\b(date|echeance)\b", m):
        return "date"
    if kind in ("champ_manquant", "document_incomplet", "extraction_vide"):
        return "manquant"
    if kind == "fraude":
        return "fraude"
    if kind == "reconciliation":
        return "rapprochement"
    return "autre"


ANOMALY_FAMILIES = {
    "doublon": "Factures ou documents en double",
    "calcul": "Erreurs de calcul (HT + TVA ≠ TTC)",
    "montant": "Montants incohérents ou inhabituels",
    "date": "Problèmes de dates ou d'échéances",
    "manquant": "Données obligatoires manquantes",
    "fraude": "Risques de fraude",
    "rapprochement": "Rapprochement (commande, livraison)",
    "autre": "Autres incohérences (IBAN, règles)",
}
