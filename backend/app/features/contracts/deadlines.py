"""4. Échéances : début, fin, renouvellement, préavis, période d'essai, paiements.

Une alerte n'est levée que pour une date réellement identifiée (lue dans le texte ou extraite) ; une condition
sans date (« à la livraison ») est listée sans alerte. Les dates calculées (fin − préavis) le disent."""

import datetime as dt
import re

from app.features.contracts import risks as rk
from app.features.contracts import text as tx
from app.features.rules.service import parse_date

ALERT_DAYS = 60
TRIAL = re.compile(r"p[ée]riode\s+d.essai\s+(?:de\s+)?([a-zéû-]+|\d+)\s*(?:\((\d+)\))?\s*(jours?|mois)", re.I)
MONTHLY = re.compile(r"\ble\s+(\d{1,2})\s+(?:de\s+)?chaque\s+mois|payable\s+mensuellement|mensuellement", re.I)
CONDITION = re.compile(
    r"(acompte[^.;]{0,80}|solde[^.;]{0,80}|[àa]\s+la\s+(?:commande|livraison|signature|"
    r"r[ée]ception)[^.;]{0,60})",
    re.I,
)


def _item(kind, label, date, today, note, excerpt=None, page=None, computed=False):
    days = (date - today).days if date else None
    status = None if date is None else "passee" if days < 0 else "proche" if days <= ALERT_DAYS else "a_venir"
    return {
        "kind": kind,
        "label": label,
        "date": date.isoformat() if date else None,
        "days_left": days,
        "status": status,
        "alert": status == "proche",
        "computed": computed,
        "note": note,
        "excerpt": excerpt,
        "page": page,
    }


def _add_months(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    last = (dt.date(d.year + y + (m + 1) // 12, (m + 1) % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(d.year + y, m + 1, min(d.day, last))


def track(text: str, pages, ident: dict, today: dt.date) -> dict:
    items = []
    start = parse_date(ident["start_date"].get("value"))
    end = parse_date(ident["end_date"].get("value"))
    sev = ident["start_date"]
    if start:
        items.append(
            _item("debut", "Début du contrat", start, today, sev.get("note"), sev.get("excerpt"), sev.get("page"))
        )
    eev = ident["end_date"]
    if end:
        items.append(_item("fin", "Fin du contrat", end, today, eev.get("note"), eev.get("excerpt"), eev.get("page")))
    elif ident.get("indefinite"):
        items.append(_item("fin", "Fin du contrat", None, today, "Durée indéterminée : pas de date de fin."))

    plain = tx.fold(text)
    renewal = re.search(rk.AUTO_RENEWAL, plain)
    pre = rk.notice(text)
    auto = bool(renewal)
    if renewal and end:
        items.append(
            _item(
                "renouvellement",
                "Renouvellement automatique",
                end + dt.timedelta(days=1),
                today,
                "Le contrat se renouvelle automatiquement à son terme.",
                tx.excerpt(text, renewal.start(), renewal.end()),
                None,
                computed=True,
            )
        )
    elif renewal:
        items.append(
            _item(
                "renouvellement",
                "Renouvellement automatique",
                None,
                today,
                "Renouvellement automatique prévu, mais la date de fin n'est pas identifiée : pas d'alerte.",
            )
        )
    if pre and end:
        limit = end - dt.timedelta(days=pre[1])
        items.append(
            _item(
                "preavis",
                f"Date limite de préavis ({pre[2]})",
                limit,
                today,
                f"Calculée : fin du contrat − préavis de {pre[2]}.",
                tx.excerpt(text, pre[0].start(), pre[0].end()),
                None,
                computed=True,
            )
        )
    elif pre:
        items.append(
            _item(
                "preavis",
                f"Préavis de {pre[2]}",
                None,
                today,
                "Délai de préavis identifié, sans date de fin : date limite non calculable.",
            )
        )

    if (trial := TRIAL.search(text)) and start:
        n = int(trial.group(2)) if trial.group(2) else tx.number_word(trial.group(1))
        if n:
            unit = tx.fold(trial.group(3))
            stop = _add_months(start, n) if unit.startswith("mois") else start + dt.timedelta(days=n)
            items.append(
                _item(
                    "essai",
                    "Fin de la période d'essai",
                    stop,
                    today,
                    f"Calculée : début + {n} {trial.group(3)}.",
                    tx.excerpt(text, trial.start(), trial.end()),
                    None,
                    computed=True,
                )
            )

    payments = []
    if m := MONTHLY.search(text):
        day = int(m.group(1)) if m.group(1) else None
        nxt = None
        if day and 1 <= day <= 28:
            nxt = today.replace(day=day) if today.day <= day else _add_months(today.replace(day=day), 1)
            if end and nxt > end:
                nxt = None
        payments.append(
            _item(
                "paiement",
                "Paiement mensuel",
                nxt,
                today,
                f"Le {day} de chaque mois." if day else "Paiement mensuel (jour non précisé).",
                tx.excerpt(text, m.start(), m.end()),
                None,
                computed=bool(nxt),
            )
        )
    for m in CONDITION.finditer(text):
        payments.append(
            _item(
                "paiement",
                "Paiement à une étape",
                None,
                today,
                re.sub(r"\s+", " ", m.group(1)).strip()[:140],
                tx.excerpt(text, m.start(), m.end()),
            )
        )
        if len(payments) >= 4:
            break

    lifecycle = "inconnu"
    if start and start > today:
        lifecycle = "a_venir"
    elif end and end < today:
        lifecycle = "expire"
    elif start or ident.get("indefinite"):
        lifecycle = "actif"
    alerts = [i for i in items + payments if i["alert"]]
    return {
        "items": items,
        "payments": payments,
        "alerts": alerts,
        "auto_renewal": auto,
        "lifecycle": lifecycle,
        "next": min(
            (i for i in items + payments if i["date"] and i["days_left"] >= 0),
            key=lambda i: i["days_left"],
            default=None,
        ),
    }
