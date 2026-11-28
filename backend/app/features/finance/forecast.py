"""Onglet « Prévisions financières » : trésorerie connue, encaissements et décaissements à venir, estimations.

Deux natures de montants, jamais confondues :
- CONFIRMÉ : lu dans un document (facture non réglée avec son échéance, ordre de virement à exécuter) ;
- ESTIMÉ  : déduit de l'historique (dépenses récurrentes d'un fournisseur, rythme mensuel moyen des dépenses).
Le solde de départ est le solde final du dernier relevé bancaire importé ; il n'est combiné qu'aux flux de la
même devise. Sans historique suffisant, aucune estimation n'est produite : l'écran l'explique."""

import datetime as dt
import statistics
from collections import defaultdict
from decimal import Decimal

from app.features.assistant import filters as flt
from app.features.finance import classify as fc
from app.features.finance.classify import FinDoc
from app.features.rules.service import parse_date, to_number

HORIZONS = (1, 3, 6, 12)
HISTORY_MONTHS = 12
MIN_MONTHS = 3  # mois d'historique minimum pour estimer un rythme de dépenses
SOON_DAYS = 30
RECURRING = ((25, 35, "mensuelle", 1), (80, 100, "trimestrielle", 3))  # (écart min, max en jours, rythme, mois)


def _month(d: dt.date) -> dt.date:
    return d.replace(day=1)


def _add_month(d: dt.date, n: int = 1) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    return dt.date(d.year + y, m + 1, 1)


def _same_day(d: dt.date, months: int) -> dt.date:
    """Même jour, n mois plus tard (borné à la fin du mois : 31 janvier + 1 mois = 28 ou 29 février)."""
    first = _add_month(d.replace(day=1), months)
    return first.replace(day=min(d.day, ((_add_month(first) - dt.timedelta(days=1)).day)))


def _buckets(today: dt.date, months: int) -> tuple[str, list[tuple[dt.date, dt.date]]]:
    """Périodes de la prévision : semaines pour 1 mois, mois au-delà. (début, fin incluse)"""
    end = _add_month(today.replace(day=1), months) - dt.timedelta(days=1) if months > 1 else today + dt.timedelta(30)
    if months == 1:
        out, s = [], today - dt.timedelta(days=today.weekday())
        while s <= end:
            out.append((s, s + dt.timedelta(days=6)))
            s += dt.timedelta(days=7)
        return "week", out
    out, s = [], today.replace(day=1)
    while s <= end:
        out.append((s, _add_month(s) - dt.timedelta(days=1)))
        s = _add_month(s)
    return "month", out


def treasury(docs: list[FinDoc]) -> dict | None:
    """Solde final du relevé bancaire le plus récent (date de fin, sinon date, sinon import)."""
    best = None
    for f in docs:
        if f.category != "releve":
            continue
        if f.amount is None:  # solde final : champ extrait ou phrase « Solde final au … : … »
            continue
        at = f.date if f.date_source == "document" else None
        if best is None or (at or dt.date.min) > (best[0] or dt.date.min):
            best = (at, f)
    if not best:
        return None
    at, f = best
    return {
        "amount": float(f.amount),
        "currency": f.currency,
        "from_text": f.amount_source == "texte",
        "date": at.isoformat() if at else None,
        "document": {"id": str(f.doc.uuid), "filename": f.doc.filename},
        "validated": f.doc.status in fc.VALIDATED,
    }


def _paid_refs(docs: list[FinDoc]) -> set[str]:
    """Numéros de facture cités par un reçu ou un justificatif de paiement : factures réglées."""
    return {
        flt.alnum(f.values["numero_facture"])
        for f in docs
        if f.category == "paiement" and f.values.get("numero_facture")
    }


def _open_amount(f: FinDoc) -> Decimal | None:
    rest = next((to_number(f.values[k]) for k in flt.REMAINING if f.values.get(k)), None)
    return Decimal(str(rest)) if rest is not None and rest > 0 else f.amount


def _item(f: FinDoc, kind: str, nature: str, amount: Decimal, when: dt.date | None, today: dt.date, label: str) -> dict:
    late = (today - f.due).days if f.due and f.due < today else 0
    return {
        "kind": kind,
        "nature": nature,
        "source": label,
        "document": {"id": str(f.doc.uuid), "filename": f.doc.filename, "validated": f.doc.status in fc.VALIDATED},
        "party": f.party,
        "reference": f.values.get("numero_facture") or f.values.get("reference"),
        "amount": float(amount),
        "currency": f.currency,
        "date": when.isoformat() if when else None,
        "due": f.due.isoformat() if f.due else None,
        "late_days": late,
    }


def _invoices(docs: list[FinDoc], today: dt.date) -> tuple[list[dict], list[dict], list[str]]:
    """Factures non réglées (fournisseurs → décaissements, clients → encaissements) et ordres de virement à venir."""
    paid = _paid_refs(docs)
    flows, undated, notes = [], [], []
    unknown_payment = 0
    for f in docs:
        if f.duplicate:
            continue
        if f.category == "facture" and f.amount is not None:
            v = {**f.values, "echeance": f.due.isoformat() if f.due else ""}
            ref = flt.alnum(f.values.get("numero_facture") or "")
            status = "paye" if ref and ref in paid else flt.payment_status(v, today)
            if status == "paye":
                continue
            if not flt.has_payment_data(f.values) and not (ref and ref in paid):
                unknown_payment += 1
            kind = "encaissement" if f.direction == "client" else "decaissement"
            label = "Facture client à encaisser" if kind == "encaissement" else "Facture fournisseur à régler"
            amount = _open_amount(f)
            if f.due is None:
                undated.append(_item(f, kind, "confirme", amount, None, today, label))
            else:
                flows.append(_item(f, kind, "confirme", amount, max(f.due, today), today, label))
        elif f.category == "paiement" and f.direction != "entrant" and f.amount is not None:
            run = parse_date(f.values.get("date_d_execution") or f.values.get("date_execution"))
            if run and run >= today:
                flows.append(_item(f, "decaissement", "confirme", f.amount, run, today, "Ordre de virement à exécuter"))
    if unknown_payment:
        notes.append(
            f"{unknown_payment} facture(s) sans aucune donnée de paiement (date, montant payé, reçu lié) : "
            "considérées comme non réglées."
        )
    return flows, undated, notes


def _recurring(docs: list[FinDoc], flows: list[dict], today: dt.date, end: dt.date) -> list[dict]:
    """Dépenses récurrentes identifiables : au moins 3 factures d'un même fournisseur à intervalle régulier."""
    groups: dict[tuple[str, str], list[FinDoc]] = defaultdict(list)
    for f in docs:
        if (
            f.category == "facture"
            and f.direction == "fournisseur"
            and f.amount is not None
            and f.party
            and not f.duplicate
            and f.date_source == "document"
        ):
            groups[(fc.fold(f.party), f.currency)].append(f)
    out = []
    for (_, cur), items in groups.items():
        items.sort(key=lambda f: f.date)
        dates = sorted({f.date for f in items})
        if len(dates) < 3:
            continue
        gaps = [(b - a).days for a, b in zip(dates, dates[1:], strict=False)]
        gap = statistics.median(gaps)
        rhythm, step = next(((name, n) for lo, hi, name, n in RECURRING if lo <= gap <= hi), (None, 0))
        if not rhythm or (len(gaps) > 1 and statistics.pstdev(gaps) > 0.25 * gap):
            continue
        amount = Decimal(str(statistics.median([float(f.amount) for f in items])))
        last = items[-1]
        k = 1
        nxt = _same_day(dates[-1], step)
        while nxt <= end:
            already = any(
                x["kind"] == "decaissement"
                and x["currency"] == cur
                and x["party"] == last.party
                and x["date"]
                and abs((dt.date.fromisoformat(x["date"]) - nxt).days) <= 10
                for x in flows
            )
            if nxt >= today and not already:
                item = _item(
                    last, "decaissement", "estime", amount, nxt, today, f"Dépense récurrente ({rhythm}) estimée"
                )
                item.update(
                    {
                        "document": None,
                        "reference": None,
                        "due": None,
                        "late_days": 0,
                        "basis": f"{len(items)} factures, intervalle médian {round(gap)} jours",
                    }
                )
                out.append(item)
            k += 1
            nxt = _same_day(dates[-1], step * k)
    return out


def _history(docs: list[FinDoc], today: dt.date, kind: str) -> dict[str, list[float]]:
    """Montants mensuels des 12 derniers mois complets, par devise (dépenses : factures fournisseurs et notes de
    frais ; recettes : factures clients). Les mois sans document comptent pour zéro à partir du premier mois actif."""
    first_month = _add_month(today.replace(day=1), -HISTORY_MONTHS)
    by: dict[str, dict[dt.date, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for f in docs:
        if f.amount is None or f.duplicate or f.date_source != "document" or not f.date:
            continue
        outflow = (f.category == "facture" and f.direction == "fournisseur") or f.category == "depense"
        inflow = f.category == "facture" and f.direction == "client"
        if (kind == "out" and outflow) or (kind == "in" and inflow):
            m = _month(f.date)
            if first_month <= m < today.replace(day=1):
                by[f.currency][m] += f.amount
    series = {}
    for cur, months in by.items():
        start = min(months)
        s, values = start, []
        while s < today.replace(day=1):
            values.append(float(months.get(s, Decimal(0))))
            s = _add_month(s)
        series[cur] = values
    return series


def reliability(values: list[float] | None) -> dict:
    active = sum(1 for v in values or [] if v > 0)
    if not values or active < MIN_MONTHS:
        return {
            "level": "insuffisante",
            "label": "Historique insuffisant",
            "months": active,
            "explanation": f"{active} mois avec des dépenses sur les {HISTORY_MONTHS} derniers mois complets : il en "
            f"faut au moins {MIN_MONTHS} pour estimer un rythme. Seuls les montants confirmés sont projetés.",
        }
    mean = statistics.mean(values)
    cv = statistics.pstdev(values) / mean if mean else 1.0
    level = "elevee" if active >= 6 and cv < 0.35 else "moyenne" if cv < 0.75 else "faible"
    label = {"elevee": "Fiabilité élevée", "moyenne": "Fiabilité moyenne", "faible": "Fiabilité faible"}[level]
    return {
        "level": level,
        "label": label,
        "months": active,
        "variation": round(cv * 100),
        "explanation": f"Estimation fondée sur {len(values)} mois d'historique ({active} avec des dépenses), "
        f"variation d'un mois à l'autre de {round(cv * 100)} %.",
    }


def compute(docs: list[FinDoc], months: int, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    unit, buckets = _buckets(today, months)
    end = buckets[-1][1]
    tre = treasury(docs)
    confirmed, undated, notes = _invoices(docs, today)
    confirmed = [x for x in confirmed if dt.date.fromisoformat(x["date"]) <= end]
    estimated = _recurring(docs, confirmed, today, end)
    hist_out, hist_in = _history(docs, today, "out"), _history(docs, today, "in")

    currencies = {x["currency"] for x in confirmed + estimated + undated} | set(hist_out) | set(hist_in)
    if tre:
        currencies.add(tre["currency"])
    per_currency = []
    for cur in sorted(currencies, key=lambda c: (c == fc.NO_CURRENCY, c)):
        rel = reliability(hist_out.get(cur))
        avg_out = statistics.mean(hist_out[cur]) if rel["level"] != "insuffisante" else None
        rel_in = reliability(hist_in.get(cur))
        avg_in = statistics.mean(hist_in[cur]) if rel_in["level"] != "insuffisante" else None
        start = tre["amount"] if tre and tre["currency"] == cur else None
        timeline, running = [], 0.0
        totals = defaultdict(float)
        for b0, b1 in buckets:
            row = {"start": b0.isoformat(), "end": b1.isoformat()}
            for key, kind, nature in (
                ("inflow_confirmed", "encaissement", "confirme"),
                ("outflow_confirmed", "decaissement", "confirme"),
                ("outflow_recurring", "decaissement", "estime"),
            ):
                row[key] = sum(
                    x["amount"]
                    for x in confirmed + estimated
                    if x["currency"] == cur
                    and x["kind"] == kind
                    and x["nature"] == nature
                    and b0 <= dt.date.fromisoformat(x["date"]) <= b1
                )
            # Rythme moyen mensuel : seulement la part non couverte par les montants déjà connus de la période
            share = ((b1 - b0).days + 1) / 30.4 if unit == "week" else 1.0
            row["outflow_estimated"] = (
                max(0.0, avg_out * share - row["outflow_confirmed"] - row["outflow_recurring"])
                + row["outflow_recurring"]
                if avg_out is not None
                else row["outflow_recurring"]
            )
            row["inflow_estimated"] = max(0.0, avg_in * share - row["inflow_confirmed"]) if avg_in is not None else 0.0
            del row["outflow_recurring"]
            net = (
                row["inflow_confirmed"] + row["inflow_estimated"] - row["outflow_confirmed"] - row["outflow_estimated"]
            )
            running += net
            row["net"] = round(net, 2)
            row["cumulative"] = round(running, 2)
            row["balance"] = round(start + running, 2) if start is not None else None
            for k in ("inflow_confirmed", "inflow_estimated", "outflow_confirmed", "outflow_estimated"):
                row[k] = round(row[k], 2)
                totals[k] += row[k]
            timeline.append(row)
        soon = [
            x
            for x in confirmed
            if x["currency"] == cur
            and x["kind"] == "decaissement"
            and dt.date.fromisoformat(x["date"]) <= today + dt.timedelta(days=SOON_DAYS)
        ]
        receivables = [x for x in confirmed + undated if x["currency"] == cur and x["kind"] == "encaissement"]
        per_currency.append(
            {
                "currency": cur,
                "treasury": start,
                "balance_known": start is not None,
                "end_balance": timeline[-1]["balance"] if timeline else None,
                "kpis": {
                    "inflow_confirmed": round(totals["inflow_confirmed"], 2),
                    "inflow_estimated": round(totals["inflow_estimated"], 2),
                    "outflow_confirmed": round(totals["outflow_confirmed"], 2),
                    "outflow_estimated": round(totals["outflow_estimated"], 2),
                    "due_soon": {"count": len(soon), "amount": round(sum(x["amount"] for x in soon), 2)},
                    "receivables": {
                        "count": len(receivables),
                        "amount": round(sum(x["amount"] for x in receivables), 2),
                    },
                    "undated_outflows": round(
                        sum(x["amount"] for x in undated if x["currency"] == cur and x["kind"] == "decaissement"), 2
                    ),
                },
                "timeline": timeline,
                "reliability": rel,
                "reliability_inflows": rel_in if fc.own_names() else None,
            }
        )

    hypotheses = [
        "Montants confirmés : lus dans les documents (factures non réglées à leur échéance, ordres de virement à "
        "leur date d'exécution). Une facture échue non réglée est placée au début de la prévision (à régler).",
        "Une facture est considérée comme réglée si une date ou un montant de paiement est extrait, ou si un reçu "
        "cite son numéro.",
        f"Montants estimés : dépenses récurrentes d'un même fournisseur (au moins 3 factures à intervalle régulier) "
        f"et rythme moyen mensuel des dépenses des {HISTORY_MONTHS} derniers mois complets (au moins {MIN_MONTHS} "
        "mois actifs), diminué des montants déjà connus de la période.",
        "Le solde de départ est le solde final du dernier relevé bancaire importé ; il n'est combiné qu'aux flux de "
        "la même devise. Les devises ne sont jamais additionnées entre elles.",
        "Les documents signalés en double sont écartés.",
    ]
    if not fc.own_names():
        notes.append(
            "Encaissements : vos factures clients ne sont pas identifiables tant que le nom ou le NIF de votre "
            "organisation n'est pas renseigné (FINANCE_OWN_NAMES). Aucun encaissement n'est donc projeté."
        )
    if tre is None:
        notes.append(
            "Aucun relevé bancaire avec un solde final lisible : la trésorerie actuelle est inconnue, "
            "seule la variation de trésorerie est projetée."
        )
    elif tre["currency"] == fc.NO_CURRENCY:
        notes.append(
            "Le solde du dernier relevé n'a pas de devise lue : il ne peut pas être combiné aux flux en "
            "devise connue (variation projetée à part)."
        )
    if tre and not tre["validated"]:
        notes.append("Le relevé bancaire utilisé n'est pas encore validé par un humain.")
    if undated:
        notes.append(f"{len(undated)} facture(s) non réglée(s) sans échéance lisible : listées, hors calendrier.")
    insufficient = (
        not confirmed and not estimated and all(c["reliability"]["level"] == "insuffisante" for c in per_currency)
    )
    return {
        "today": today.isoformat(),
        "horizon_months": months,
        "unit": unit,
        "treasury": tre,
        "currencies": per_currency,
        "flows": sorted(confirmed + estimated, key=lambda x: (x["date"], x["kind"])),
        "undated": undated,
        "hypotheses": hypotheses,
        "notes": notes,
        "insufficient": insufficient,
    }
