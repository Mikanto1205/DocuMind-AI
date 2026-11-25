"""Filtres communs à la recherche et aux calculs : dates selon la base demandée, statut de paiement, fournisseur.

Les valeurs extraites sont du texte : elles sont lues avec les mêmes analyseurs que les règles métier
(parse_date, to_number). Le statut de paiement est DÉDUIT des données réellement présentes :
- « paye »     : une date de paiement est renseignée, ou le montant payé couvre le TTC ;
- « partiel »  : un montant payé ou un reste à payer montre un paiement incomplet ;
- « impaye »   : aucune trace de paiement ; « en_retard » : impayée et échéance dépassée.
Sans champ de paiement dans le document, une facture est comptée comme impayée : la réponse le précise."""

import datetime as dt
import unicodedata

from app.features.assistant.intent import Plan, norm
from app.features.documents.models import Document
from app.features.rules.service import parse_date, to_number

PROCESSED = ("a_valider", "valide", "integre")
VALIDATED = ("valide", "integre")
PAID_FIELDS = ("date_paiement", "date_de_paiement", "date_reglement", "date_de_reglement")
PAID_AMOUNT = ("montant_paye", "montant_regle", "deja_paye", "acompte")
REMAINING = ("reste_a_payer", "solde_du", "montant_du", "net_a_payer_restant")
STATUS_FIELDS = ("statut_paiement", "etat_paiement", "statut_de_paiement")


def values(d: Document) -> dict[str, str]:
    return {f.name: (f.value or "").strip() for f in d.fields if (f.value or "").strip()}


def doc_date(d: Document, v: dict, basis: str | None) -> dt.date | None:
    """Date du document selon la base : émission, échéance, paiement, signature, ou traitement (import)."""
    if basis == "traitement":
        return d.created_at.date() if d.created_at else None
    if basis == "echeance":
        return parse_date(v.get("echeance") or v.get("date_echeance"))
    if basis == "paiement":
        return next((parse_date(v[k]) for k in PAID_FIELDS if v.get(k)), None)
    if basis == "signature":
        return parse_date(v.get("date_signature") or v.get("date_debut") or v.get("date"))
    found = parse_date(v.get("date_emission") or v.get("date"))
    if found or basis == "emission":
        return found
    return d.created_at.date() if d.created_at else None


def payment_status(v: dict, today: dt.date) -> str:
    status = norm(next((v[k] for k in STATUS_FIELDS if v.get(k)), ""))
    if status:
        if "partiel" in status:
            return "partiel"
        if ("impaye" in status or "non paye" in status or "attente" in status) and not status.startswith("paye"):
            return _late(v, today)
        if "paye" in status or "regle" in status or "acquitte" in status:
            return "paye"
    if any(v.get(k) for k in PAID_FIELDS):
        return "paye"
    ttc = to_number(v.get("montant_ttc"))
    paid = next((to_number(v[k]) for k in PAID_AMOUNT if v.get(k)), None)
    rest = next((to_number(v[k]) for k in REMAINING if v.get(k)), None)
    if paid is not None and ttc is not None:
        return "paye" if paid >= ttc - 0.01 else ("partiel" if paid > 0 else _late(v, today))
    if rest is not None:
        return "paye" if rest <= 0.01 else ("partiel" if ttc and rest < ttc else _late(v, today))
    return _late(v, today)


def _late(v: dict, today: dt.date) -> str:
    due = parse_date(v.get("echeance") or v.get("date_echeance"))
    return "en_retard" if due and due < today else "impaye"


def has_payment_data(v: dict) -> bool:
    return any(v.get(k) for k in (*PAID_FIELDS, *PAID_AMOUNT, *REMAINING, *STATUS_FIELDS))


def matches(d: Document, v: dict, plan: Plan, today: dt.date) -> bool:
    """Filtres de date (selon la base demandée), de paiement et de fournisseur, appliqués aux valeurs extraites."""
    if plan.supplier:
        s = norm(v.get("fournisseur") or v.get("emetteur") or v.get("commercant") or "")
        if norm(plan.supplier) not in s:
            return False
    if plan.period:
        when = doc_date(d, v, plan.date_basis)
        if when is None or not (plan.period.start <= when <= plan.period.end):
            return False
    if plan.payment:
        st = payment_status(v, today)
        if plan.payment == "impaye":
            return st in ("impaye", "en_retard", "partiel")
        return st == plan.payment
    return True


def fold(text: str) -> tuple[str, list[int]]:
    """Texte en minuscules sans accents, avec la position d'origine de chaque caractère (extraits, pages)."""
    out: list[str] = []
    origin: list[int] = []
    for i, ch in enumerate(text):
        base = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode().lower() or (
            " " if ch.isspace() else ""
        )
        if ch == "’":
            base = "'"
        for b in base:
            out.append(b)
            origin.append(i)
    return "".join(out), origin


def alnum(text: str) -> str:
    """Référence comparable : lettres et chiffres seulement, en majuscules (« fac 2026-001 » → FAC2026001)."""
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(c for c in s.upper() if c.isalnum())
