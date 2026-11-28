"""Analyse croisée des documents d'un même employé : salaire du contrat ↔ bulletin, type de contrat, date d'entrée,
attestation ↔ entrée.

Une différence n'est pas une erreur par principe : avant de la signaler, on cherche ce qui l'explique (prorata d'un
mois incomplet indiqué sur le bulletin, avenant au contrat). Résultat : concorde, explique ou ecart."""

import datetime as dt
import re
from dataclasses import dataclass

from app.features.contracts.extract import SIGNATURE
from app.features.contracts.text import date_after, fold
from app.features.hr.people import identity
from app.features.rules.service import parse_date, to_number

AMOUNT = r"(\d{1,3}(?:[   .]\d{3})+(?:,\d{1,2})?|\d{4,}(?:,\d{1,2})?)"


@dataclass
class HrDoc:
    id: int
    uuid: str
    filename: str
    category: str
    label: str
    text: str
    values: dict
    person: str | None = None  # clé de l'employé (people.Person.key)


def _after(text: str, label: str, window: int = 90) -> float | None:
    """Premier montant (au moins 4 chiffres) écrit après un libellé, en sautant « 15 jours », « 5 % »…"""
    m = re.search(label, text, re.I)
    if not m:
        return None
    for a in re.finditer(AMOUNT, text[m.end() : m.end() + window]):
        tail = text[m.end() + a.end() : m.end() + a.end() + 8].lower()
        if not re.match(r"\s*(jours?|h\b|%|heures?)", tail):
            return to_number(a.group(1))
    return None


def payslip(text: str, values: dict) -> dict:
    """Montants d'un bulletin de paie, tels qu'écrits (None si absents) ; aucun calcul de paie."""
    primes = []
    for m in re.finditer(r"^\s*((?:prime|indemnit[ée]|gratification|heures suppl)[^\n]{0,60})$", text, re.I | re.M):
        amount = _after(text[m.start() :], re.escape(m.group(1)), 60)
        if amount:
            primes.append({"label": m.group(1).strip(), "amount": amount})
    days = re.search(r"salaire de base[^\n]*\n?[^\n]*?(\d{1,2})\s*jours", text, re.I)
    month = values.get("periode_de_paie") or values.get("periode") or values.get("mois")
    cur = "MGA" if re.search(r"\bMGA\b|ariary", text, re.I) else ("EUR" if re.search(r"\bEUR\b|€", text) else None)
    return {
        "period": month,
        "base": to_number(values["salaire_de_base"])
        if values.get("salaire_de_base")
        else _after(text, r"salaire de base"),
        "gross": to_number(values["salaire_brut"]) if values.get("salaire_brut") else _after(text, r"salaire brut"),
        "net": to_number(values["net_a_payer"])
        if values.get("net_a_payer")
        else _after(text, r"net [àa] payer(?! en)"),
        "deductions": _after(text, r"total des retenues"),
        "bonuses": primes[:6],
        "prorata_days": int(days.group(1)) if days else None,
        "currency": cur,
        "paid_on": values.get("date_de_paiement"),
    }


def contract_salary(text: str) -> tuple[float, str] | None:
    m = re.search(r"salaire mensuel(?: brut)?\s+(?:de\s+)?" + AMOUNT + r"\s*(MGA|Ar|EUR|€)?", text, re.I)
    return (to_number(m.group(1)), (m.group(2) or "").upper().replace("AR", "MGA") or None) if m else None


def _ref(d: HrDoc) -> dict:
    return {"id": d.uuid, "filename": d.filename, "label": d.label}


def _cmp(kind, title, person, status, explanation, recommendation, docs, level=None):
    return {
        "kind": kind,
        "title": title,
        "person": person,
        "status": status,
        "level": level or {"concorde": None, "explique": "faible", "ecart": "modere"}[status],
        "explanation": explanation,
        "recommendation": recommendation,
        "documents": [_ref(d) for d in docs],
    }


def _fmt(n: float) -> str:
    return f"{n:,.0f}".replace(",", " ")


def compare(docs: list[HrDoc]) -> list[dict]:
    out = []
    by_person: dict[str, list[HrDoc]] = {}
    for d in docs:
        if d.person:
            by_person.setdefault(d.person, []).append(d)
    for person, items in by_person.items():
        contracts = [d for d in items if d.category == "contrats" and "avenant" not in fold(d.label)]
        amendments = [d for d in items if "avenant" in fold(d.label)]
        slips = [d for d in items if d.category == "paie"]

        # 1. Salaire du contrat ↔ bulletin de paie
        for c in contracts:
            sal = contract_salary(c.text)
            for s in slips:
                p = payslip(s.text, s.values)
                if not sal or not p["base"]:
                    continue
                monthly, base = sal[0], p["base"]
                if abs(base - monthly) <= max(1, monthly * 0.005):
                    out.append(
                        _cmp(
                            "salaire",
                            "Salaire du contrat et du bulletin",
                            person,
                            "concorde",
                            f"Salaire de base identique : {_fmt(base)}.",
                            "Aucune action.",
                            [c, s],
                        )
                    )
                elif p["prorata_days"] and abs(base - monthly * p["prorata_days"] / 30) <= max(1, monthly * 0.01):
                    out.append(
                        _cmp(
                            "salaire",
                            "Salaire du contrat et du bulletin",
                            person,
                            "explique",
                            f"Le bulletin indique {_fmt(base)} pour {p['prorata_days']} jours travaillés : "
                            f"c'est le prorata du salaire mensuel du contrat ({_fmt(monthly)} × "
                            f"{p['prorata_days']}/30 = {_fmt(monthly * p['prorata_days'] / 30)}).",
                            "Aucune anomalie : mois incomplet (entrée en cours de mois).",
                            [c, s],
                        )
                    )
                elif amendments:
                    out.append(
                        _cmp(
                            "salaire",
                            "Salaire du contrat et du bulletin",
                            person,
                            "ecart",
                            f"Contrat : {_fmt(monthly)} par mois ; bulletin : {_fmt(base)}. Un avenant existe "
                            "et peut expliquer cette différence.",
                            "Vérifier le salaire prévu par l'avenant.",
                            [c, s, *amendments],
                            level="faible",
                        )
                    )
                else:
                    out.append(
                        _cmp(
                            "salaire",
                            "Écart de salaire contrat / bulletin",
                            person,
                            "ecart",
                            f"Contrat : {_fmt(monthly)} par mois ; bulletin : {_fmt(base)}, sans prorata ni "
                            "avenant qui l'explique.",
                            "Vérifier le bulletin avec le service paie.",
                            [c, s],
                        )
                    )

        # 2. Type de contrat cité par les différents documents
        types = {}
        for d in items:
            t = identity(d.text, d.values)["contract_type"]
            if t:
                types.setdefault(t, []).append(d)
        if len(types) > 1:
            out.append(
                _cmp(
                    "type_contrat",
                    "Type de contrat différent selon les documents",
                    person,
                    "ecart",
                    " ; ".join(f"{t} : {', '.join(x.label for x in ds)}" for t, ds in types.items()) + ".",
                    "Vérifier si un avenant a changé le contrat ; sinon corriger le document erroné.",
                    [d for ds in types.values() for d in ds],
                )
            )
        elif len(types) == 1 and len(next(iter(types.values()))) > 1:
            t, ds = next(iter(types.items()))
            out.append(
                _cmp(
                    "type_contrat",
                    "Type de contrat",
                    person,
                    "concorde",
                    f"{t} sur {len(ds)} documents.",
                    "Aucune action.",
                    ds,
                )
            )

        # 3. Date d'entrée : contrat ↔ attestation ↔ bulletin
        entries = {}
        for d in items:
            e = identity(d.text, d.values)["entry"]
            if d.category == "contrats" and (
                hit := date_after(d.text, r"[àa] compter du|prend effet le|d[ée]but des fonctions est fix[ée]e au")
            ):
                e = hit[3].isoformat()
            if e and (pe := parse_date(e)):
                entries.setdefault(pe, []).append(d)
        if len(entries) > 1:
            out.append(
                _cmp(
                    "entree",
                    "Date d'entrée différente selon les documents",
                    person,
                    "ecart",
                    " ; ".join(f"{k:%d/%m/%Y} ({', '.join(x.label for x in v)})" for k, v in sorted(entries.items()))
                    + ".",
                    "Vérifier la date d'entrée réelle et corriger le document erroné.",
                    [d for v in entries.values() for d in v],
                )
            )
        elif entries:
            entry, ds = next(iter(entries.items()))
            if len(ds) > 1:
                out.append(
                    _cmp(
                        "entree",
                        "Date d'entrée",
                        person,
                        "concorde",
                        f"{entry:%d/%m/%Y} sur {len(ds)} documents.",
                        "Aucune action.",
                        ds,
                    )
                )
            # 4. Attestation de travail datée avant l'entrée
            for d in items:
                if "attestation" in fold(d.label) and (hit := date_after(d.text, SIGNATURE)):
                    signed = hit[3]
                    if signed < entry:
                        out.append(
                            _cmp(
                                "attestation",
                                "Attestation antérieure à l'entrée",
                                person,
                                "ecart",
                                f"L'attestation, établie le {signed:%d/%m/%Y}, certifie un emploi qui commence le "
                                f"{entry:%d/%m/%Y}.",
                                "Vérifier la date de l'attestation (erreur de saisie ou "
                                "attestation de promesse d'embauche).",
                                [d, *(x for x in ds if x is not d)],
                            )
                        )
    return out


def month_of(period: str | None, fallback: str | None) -> str | None:
    """« Novembre 2026 » ou une date → « 2026-11 »."""
    months = [
        "janvier",
        "fevrier",
        "mars",
        "avril",
        "mai",
        "juin",
        "juillet",
        "aout",
        "septembre",
        "octobre",
        "novembre",
        "decembre",
    ]
    if period:
        m = re.search(r"([a-z]+)\s+(\d{4})", fold(period))
        if m and m.group(1) in months:
            return f"{m.group(2)}-{months.index(m.group(1)) + 1:02d}"
        if d := parse_date(period):
            return d.strftime("%Y-%m")
    d = parse_date(fallback) if fallback else None
    return d.strftime("%Y-%m") if isinstance(d, dt.date) else None
