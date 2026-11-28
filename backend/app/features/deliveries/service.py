"""Analyse des livraisons : une vue calculée à partir des documents de livraison réellement présents.

Sources : bons de livraison et rapports de réception lus par l'Analyse des achats (mêmes articles, mêmes dossiers
de rapprochement, mêmes anomalies), plus les bons d'expédition, lettres de voiture et preuves de livraison
reconnus à leur titre. Sens du flux : sortante quand l'émetteur est l'organisation (FINANCE_OWN_NAMES), entrante
sinon. Une date prévue n'est jamais supposée : sans elle, ni retard ni taux de ponctualité ne sont calculés."""

import datetime as dt
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from sqlalchemy.orm import Session, selectinload

from app.features.assistant import filters as flt
from app.features.contracts.text import date_after, fold
from app.features.documents.models import Document
from app.features.finance import classify as fc
from app.features.purchases import documents as pd
from app.features.purchases import service as purchases
from app.features.rules.service import parse_date

DELIVERY_KINDS = ("bon_livraison", "reception")
EXTRA_KINDS = {  # documents de transport reconnus à leur titre (non couverts par l'Analyse des achats)
    "expedition": ("Bon d'expédition", r"bon d.expedition|avis d.expedition|packing list"),
    "lettre_voiture": ("Lettre de voiture", r"lettre de voiture|\bcmr\b|connaissement|bill of lading"),
    "preuve_livraison": ("Preuve de livraison", r"preuve de livraison|proof of delivery|accuse de reception"),
    "controle": ("Rapport de contrôle", r"rapport de controle|controle qualite|rapport d.inspection"),
}
KIND_LABELS = {"bon_livraison": "Bon de livraison", "reception": "Bon de réception"} | {
    k: v[0] for k, v in EXTRA_KINDS.items()
}
# Chaîne documentaire d'une livraison, dans l'ordre du processus
CHAIN = ("bon_commande", "expedition", "bon_livraison", "reception", "lettre_voiture", "preuve_livraison", "controle")
CHAIN_LABELS = {"bon_commande": "Bon de commande"} | KIND_LABELS
STATUSES = {
    "livree": "Livrée",
    "en_cours": "En cours",
    "partielle": "Partiellement livrée",
    "en_retard": "En retard",
    "annulee": "Annulée",
}
PLANNED_FIELDS = (
    "date_livraison_prevue",
    "date_de_livraison_prevue",
    "date_prevue",
    "livraison_prevue",
    "delai_livraison",
)
SHIPPED_FIELDS = ("date_d_expedition", "date_expedition", "date_d_envoi")
ACTUAL_FIELDS = ("date_de_livraison", "date_livraison", "date_de_reception", "date_reception", "date")
DAMAGE = re.compile(r"(?<!sans )(?<!aucun )(?<!non )\b(endommag\w*|abime\w*|casse\w*|deterior\w*|defectueu\w*)")
LEVEL_RANK = {"eleve": 3, "modere": 2, "faible": 1}


@dataclass
class Delivery:
    doc: pd.PurchaseDoc
    kind: str
    flow: str  # « entrante » ou « sortante »
    party: str | None
    reference: str
    carrier: str | None
    shipped: dt.date | None
    actual: dt.date | None
    planned: dt.date | None
    remainder_due: dt.date | None  # reliquat à livrer « au plus tard le … »
    lines: list[pd.Line]
    explicit_actual: bool = False
    chain: set[str] = field(default_factory=set)  # types de documents présents pour cette livraison
    status: str = "livree"
    late_days: int | None = None
    flags: list[str] = field(default_factory=list)


def _date(v: dict, names) -> dt.date | None:
    return next((d for n in names if v.get(n) and (d := parse_date(v[n]))), None)


def read(p: pd.PurchaseDoc, kind: str, today: dt.date) -> Delivery:
    v, text = p.values, p.text
    plain = fold(text)
    supplier = p.supplier
    if supplier and re.match(r"^\d", supplier):  # adresse lue à la place du nom : le titre « Fournisseur » fait foi
        supplier = pd.supplier_from_text(text) or supplier
    outgoing = fc.is_own(supplier)
    carrier = v.get("transporteur")
    if not carrier and (m := re.search(r"(?i:transporteur)[ \t]*:?[ \t]*\n?[ \t]*([A-Z][^\n:]{2,40})\n", text)):
        carrier = m.group(1).strip()
    shipped = _date(v, SHIPPED_FIELDS) or ((h := date_after(text, r"date d.exp[ée]dition\s*:?", 30)) and h[3])
    actual = _date(v, ACTUAL_FIELDS) if kind != "expedition" else None
    explicit = _date(v, ACTUAL_FIELDS[:-1]) is not None  # date de livraison écrite (pas seulement la date du document)
    planned = _date(v, PLANNED_FIELDS) or (
        (h := date_after(text, r"livraison pr[ée]vue\s+(?:le|pour le)?\s*:?|date pr[ée]vue\s*:?", 30)) and h[3]
    )
    due = None
    if re.search(r"reste a livrer|livraison complementaire|reliquat", plain):
        h = date_after(text, r"au plus tard le", 30)
        due = h[3] if h else None
    d = Delivery(
        p,
        kind,
        "sortante" if outgoing else "entrante",
        p.client if outgoing else supplier,
        p.refs.get("delivery") or p.refs.get("reference") or p.filename,
        carrier,
        shipped or None,
        actual,
        planned or None,
        due,
        p.lines,
        explicit,
    )
    partial = any(ln.delivered is not None and ln.quantity is not None and ln.delivered < ln.quantity for ln in p.lines)
    partial = partial or "partiel" in fold(v.get("etat_livraison") or "")
    if re.search(r"\bannul", plain):
        d.status = "annulee"
    elif kind == "expedition" and actual is None:
        d.status = "en_cours"
    elif planned and actual and actual > planned:
        d.status, d.late_days = "en_retard", (actual - planned).days
    elif partial:
        d.status = "partielle"
    if due and due < today and d.status == "partielle":
        d.late_days = (today - due).days  # reliquat non livré à l'échéance annoncée sur le document
    if (hit := DAMAGE.search(plain)) and "bon etat" not in plain[max(0, hit.start() - 40) : hit.start()]:
        d.flags.append("endommage")  # seulement si le document le signale (formulations négatives écartées)
    if re.search(r"non conforme", plain):
        d.flags.append("non_conforme")
    if v.get("reserve") or re.search(r"\breserves?\s*:", plain):
        d.flags.append("reserve")
    return d


def _extras(db: Session, tid: int, known: set[int]) -> list[pd.PurchaseDoc]:
    """Bons d'expédition, lettres de voiture, preuves de livraison : reconnus au titre, lus avec les mêmes outils."""
    out = []
    rows = (
        db.query(Document)
        .options(selectinload(Document.fields), selectinload(Document.anomalies))
        .filter(Document.tenant_id == tid, Document.status.in_(flt.PROCESSED), Document.id.notin_(known or {0}))
        .all()
    )
    for d in rows:
        title = fold(
            "\n".join(ln for ln in (d.ocr_text or "").splitlines()[:8] if ln.strip()) + " " + (d.doc_type or "")
        )
        kind = next((k for k, (_, rx) in EXTRA_KINDS.items() if re.search(rx, title)), None)
        if kind:
            v = flt.values(d)
            p = pd.PurchaseDoc(
                d.id,
                str(d.uuid),
                d.filename,
                "bon_livraison",
                d.status,
                v.get("expediteur") or v.get("fournisseur") or pd.supplier_from_text(d.ocr_text or ""),
                None,
                v.get("destinataire") or v.get("client"),
                pd.refs_of(v, d.ocr_text or ""),
                _date(v, ("date", "date_d_expedition")) or (d.created_at.date() if d.created_at else None),
                None,
                None,
                pd.table_lines(d.ocr_text or ""),
                "Autres",
                d.created_at,
                d.ocr_text or "",
                v,
                [a for a in d.anomalies if not a.resolved],
            )
            p.kind = kind  # type de transport (hors rapprochement des achats)
            out.append(p)
    return out


def _keys(p: pd.PurchaseDoc) -> set[str]:
    refs = (p.refs.get("delivery"), p.refs.get("order"), p.refs.get("reference"))
    return {k for r in refs if r and len(k := pd.alnum(r)) >= 5}


def chain_of(every: list[Delivery], snap) -> dict[int, tuple[set[str], set[int]]]:
    """Pour chaque livraison : types de documents présents et identifiants des pièces liées.

    Liens retenus : même dossier de rapprochement des achats (références, décisions manuelles) ou même numéro de
    livraison / de commande écrit sur un document de transport. Jamais sur le seul montant ou la seule date."""
    dossier = {m.id: k for k in snap.dossiers for m in k.members}
    out = {}
    for x in every:
        kinds, ids = {x.kind}, set()
        if k := dossier.get(x.doc.id):
            kinds |= {m.kind for m in k.members}
            ids |= {m.id for m in k.members}
        mine = _keys(x.doc)
        for y in every:
            if y is not x and y.kind in EXTRA_KINDS and mine & _keys(y.doc):
                kinds.add(y.kind)
                ids.add(y.doc.id)
        out[x.doc.id] = (kinds & set(CHAIN), ids - {x.doc.id})
    return out


def reconciliation(deliveries: list[Delivery], used: set[str], snap) -> dict:
    """Pièces présentes / manquantes par type. Un type jamais importé n'est pas compté comme manquant : il est
    signalé « aucun document importé » (l'organisation ne l'utilise peut-être pas)."""
    n = len(deliveries)
    cited = sum(1 for x in deliveries if x.doc.refs.get("order") and "bon_commande" not in x.chain)
    used = used | ({"bon_commande"} if cited else set())  # commande citée mais non importée : pièce manquante
    types = []
    for k in CHAIN:
        present = sum(k in x.chain for x in deliveries)
        in_use = k in used
        types.append(
            {
                "key": k,
                "label": CHAIN_LABELS[k],
                "present": present,
                "missing": n - present if in_use else None,
                "in_use": in_use,
                "cited_not_imported": cited if k == "bon_commande" else None,
            }
        )
    ids = {x.doc.id for x in deliveries}
    dossiers = [k for k in snap.dossiers if any(m.id in ids for m in k.members)]
    status = Counter(k.status for k in dossiers)
    complete = sum(all(k in x.chain for k in CHAIN if k in used) for x in deliveries)
    return {
        "deliveries": n,
        "complete": complete,
        "types": types,
        "dossiers": len(dossiers),
        "conformes": status["conforme"],
        "ecarts": status["ecart"],
        "incomplets": status["incomplet"],
        "items": [purchases.dossier_view(k) for k in dossiers],
    }


def _on_time(xs: list[Delivery]) -> float | None:
    """Part des livraisons arrivées au plus tard à la date prévue ; None sans date prévue et réelle."""
    timed = [x for x in xs if x.planned and x.actual]
    return round(100 * sum(x.actual <= x.planned for x in timed) / len(timed), 1) if timed else None


def _bucket(d: dt.date, unit: str) -> dt.date:
    return d if unit == "day" else d - dt.timedelta(days=d.weekday()) if unit == "week" else d.replace(day=1)


def _when(x: Delivery) -> dt.date | None:
    return x.actual or x.shipped or x.doc.date


def _anomaly(kind, label, level, x: Delivery, description, values=None, docs=None):
    return {
        "type": kind,
        "type_label": label,
        "level": level,
        "reference": x.reference,
        "party": x.party,
        "flow": x.flow,
        "date": (_when(x) or dt.date.min).isoformat() if _when(x) else None,
        "description": description,
        "values": [{"label": a, "value": b} for a, b in (values or [])],
        "documents": docs or [{"id": x.doc.uuid, "filename": x.doc.filename, "kind": KIND_LABELS[x.kind]}],
    }


def anomalies_of(deliveries: list[Delivery], snap, today: dt.date) -> list[dict]:
    out = []
    by_doc = {x.doc.uuid: x for x in deliveries}
    for a in snap.anomalies:  # anomalies des achats qui concernent une livraison (partielle, sans commande, doublon…)
        x = next((by_doc[d["id"]] for d in a["documents"] if d["id"] in by_doc), None)
        if x and a["status"] in purchases.OPEN:
            out.append(
                {
                    **_anomaly(
                        a["type"],
                        a["type_label"],
                        a["level"],
                        x,
                        a["description"],
                        [(v["label"], v["value"]) for v in a["values"]],
                        a["documents"],
                    ),
                    "gap": a.get("gap"),
                }
            )
    for x in deliveries:
        for ln in x.lines:
            if ln.delivered is not None and ln.quantity is not None and ln.delivered > ln.quantity:
                out.append(
                    _anomaly(
                        "livraison_excedentaire",
                        "Quantité livrée supérieure à la commande",
                        "modere",
                        x,
                        f"« {ln.description} » : {ln.delivered:g} livré(s) pour {ln.quantity:g} commandé(s).",
                        [("Commandée", f"{ln.quantity:g}"), ("Livrée", f"{ln.delivered:g}")],
                    )
                )
        if x.status == "en_retard":
            out.append(
                _anomaly(
                    "retard",
                    "Livraison en retard",
                    "modere",
                    x,
                    f"Livrée le {x.actual:%d/%m/%Y} pour une date prévue le {x.planned:%d/%m/%Y}.",
                    [
                        ("Prévue", f"{x.planned:%d/%m/%Y}"),
                        ("Réelle", f"{x.actual:%d/%m/%Y}"),
                        ("Retard", f"{x.late_days} jour(s)"),
                    ],
                )
            )
        if x.remainder_due and x.remainder_due < today and x.status == "partielle":
            out.append(
                _anomaly(
                    "retard",
                    "Reliquat non livré à l'échéance",
                    "modere",
                    x,
                    f"Le document annonce le reste de la livraison au plus tard le {x.remainder_due:%d/%m/%Y} ; "
                    "aucune livraison complémentaire n'a été importée depuis.",
                    [("Échéance", f"{x.remainder_due:%d/%m/%Y}"), ("Dépassée de", f"{x.late_days} jour(s)")],
                )
            )
        if "endommage" in x.flags:
            out.append(
                _anomaly(
                    "endommage",
                    "Marchandises endommagées",
                    "eleve",
                    x,
                    "Le document signale des marchandises endommagées ou défectueuses.",
                )
            )
        if "non_conforme" in x.flags:
            out.append(
                _anomaly(
                    "non_conforme",
                    "Réception non conforme",
                    "modere",
                    x,
                    "Le document mentionne une réception non conforme.",
                )
            )
        elif "reserve" in x.flags:
            text = x.doc.values.get("reserve") or "réserves inscrites à la réception"
            out.append(_anomaly("reserve", "Réception avec réserves", "faible", x, f"Réserve : {text}."))
    return sorted(out, key=lambda a: (-LEVEL_RANK.get(a["level"], 0), a["date"] or ""), reverse=False)


def overview(
    db: Session, tid: int, start: dt.date | None, end: dt.date | None, flow: str, today: dt.date | None = None
) -> dict:
    today = today or dt.date.today()
    snap = purchases.snapshot(db, tid)
    copies = {d.id for d in snap.docs if any(a.kind == "doublon" for a in d.system_anomalies)}
    docs = [d for d in snap.docs if d.kind in DELIVERY_KINDS and d.id not in copies]
    extras = _extras(db, tid, {d.id for d in snap.docs})
    every = [read(d, d.kind, today) for d in docs + extras]
    chains = chain_of(every, snap)
    # Une livraison = un bon de livraison (ou, à défaut, le document de transport seul) ; la réception, la lettre
    # de voiture ou la preuve rattachées à un bon de livraison sont des pièces de cette livraison, pas une de plus.
    attached = {
        x.doc.id
        for x in every
        if x.kind != "bon_livraison"
        and any(y.kind == "bon_livraison" and x.doc.id in chains[y.doc.id][1] for y in every)
    }
    all_deliveries = [x for x in every if x.doc.id not in attached]
    for x in all_deliveries:
        x.chain = chains[x.doc.id][0]

    def keep(x: Delivery, s, e) -> bool:
        w = _when(x)
        in_period = (not s or (w and w >= s)) and (not e or (w and w <= e))
        return bool(in_period) and (flow == "toutes" or x.flow == flow.rstrip("s"))

    deliveries = [x for x in all_deliveries if keep(x, start, end)]
    previous = None
    if start and end:
        span = end - start
        prev = [x for x in all_deliveries if keep(x, start - span - dt.timedelta(days=1), start - dt.timedelta(days=1))]
        previous = {
            "done": sum(x.status in ("livree", "partielle", "en_retard") for x in prev),
            "ongoing": sum(x.status == "en_cours" for x in prev),
            "late": sum(x.late_days is not None for x in prev),
            "total": len(prev),
            "anomalies": len(anomalies_of(prev, snap, today)),
            "on_time_rate": _on_time(prev),
        }
    anomalies = anomalies_of(deliveries, snap, today)

    # Délais : seulement quand les deux dates existent
    lead = [
        (x.actual - x.shipped).days
        for x in deliveries
        if x.explicit_actual and x.actual and x.shipped and x.actual >= x.shipped
    ]
    timed = [x for x in deliveries if x.planned and x.actual]
    on_time = [x for x in timed if x.actual <= x.planned]
    late = [x for x in deliveries if x.late_days is not None]
    ranking = defaultdict(lambda: [0, 0])
    for x in timed:
        r = ranking[x.party or "Non identifié"]
        r[0] += 1
        r[1] += x.actual <= x.planned

    # Évolution : jour, semaine ou mois selon la durée affichée
    dates = [w for x in deliveries if (w := _when(x))]
    unit, series = "month", []
    if dates:
        lo, hi = start or min(dates), end or max(dates)
        unit = "day" if (hi - lo).days <= 31 else "week" if (hi - lo).days <= 120 else "month"
        counts: dict[dt.date, Counter] = defaultdict(Counter)
        for x in deliveries:
            if w := _when(x):
                counts[_bucket(w, unit)][x.flow] += 1
        b = _bucket(lo, unit)
        while b <= hi and len(series) < 400:
            series.append(
                {"period": b.isoformat(), "entrantes": counts[b]["entrante"], "sortantes": counts[b]["sortante"]}
            )
            b = (
                b + dt.timedelta(days=1)
                if unit == "day"
                else b + dt.timedelta(days=7)
                if unit == "week"
                else (b.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
            )

    # Rapprochement : types de pièces importés au moins une fois (sinon non comptés comme manquants)
    used = {d.kind for d in snap.docs} | {d.kind for d in extras}

    notes = []
    if not fc.own_names():
        notes.append(
            "Sens des livraisons : sans le réglage FINANCE_OWN_NAMES (nom ou NIF de votre organisation), "
            "toutes les livraisons sont comptées comme entrantes."
        )
    if not timed:
        notes.append(
            "Aucune date de livraison prévue sur les documents : taux de ponctualité et classement des "
            "fournisseurs non calculables."
        )
    if copies & {d.id for d in snap.docs if d.kind in DELIVERY_KINDS}:
        notes.append("Les copies importées en double sont écartées des livraisons (elles restent signalées).")

    return {
        "kpis": {
            "done": sum(x.status in ("livree", "partielle", "en_retard") for x in deliveries),
            "ongoing": sum(x.status == "en_cours" for x in deliveries),
            "late": len(late),
            "anomalies": len(anomalies),
            "previous": previous,
        },
        "evolution": {"unit": unit, "series": series},
        "statuses": [
            {"key": k, "label": v, "count": sum(x.status == k for x in deliveries)} for k, v in STATUSES.items()
        ],
        "delays": {
            "measured": len(lead),
            "lead_time": round(statistics.mean(lead), 1) if lead else None,
            "planned": len(timed),
            "on_time_rate": round(100 * len(on_time) / len(timed), 1) if timed else None,
            "late": len(late),
            "late_average": round(statistics.mean(x.late_days for x in late), 1) if late else None,
            "comparison": [
                {
                    "reference": x.reference,
                    "party": x.party,
                    "planned": x.planned.isoformat(),
                    "actual": x.actual.isoformat(),
                    "gap": (x.actual - x.planned).days,
                }
                for x in timed
            ][:8],
            "remainders": [
                {
                    "reference": x.reference,
                    "party": x.party,
                    "due": x.remainder_due.isoformat(),
                    "late_days": x.late_days,
                }
                for x in deliveries
                if x.remainder_due
            ],
            "ranking": sorted(
                (
                    {"party": k, "deliveries": n, "on_time_rate": round(100 * ok / n, 1)}
                    for k, (n, ok) in ranking.items()
                ),
                key=lambda r: -r["on_time_rate"],
            ),
        },
        "anomalies": anomalies,
        "reconciliation": reconciliation(deliveries, used, snap),
        "rows": [row(x, anomalies) for x in sorted(deliveries, key=lambda x: _when(x) or dt.date.min, reverse=True)],
        "own_hint": snap.own_hint,
        "notes": notes,
    }


def row(x: Delivery, anomalies: list[dict]) -> dict:
    mine = [a for a in anomalies if any(d["id"] == x.doc.uuid for d in a["documents"])]
    control = (
        "ecart"
        if any(a["level"] in ("eleve", "modere") for a in mine)
        else "a_verifier"
        if mine or not x.lines
        else "conforme"
    )
    return {
        "id": x.doc.uuid,
        "filename": x.doc.filename,
        "kind": x.kind,
        "kind_label": KIND_LABELS[x.kind],
        "reference": x.reference,
        "flow": x.flow,
        "party": x.party,
        "carrier": x.carrier,
        "planned": x.planned.isoformat() if x.planned else None,
        "actual": x.actual.isoformat() if x.actual and x.explicit_actual else None,
        "document_date": _when(x).isoformat() if _when(x) else None,
        "shipped": x.shipped.isoformat() if x.shipped else None,
        "remainder_due": x.remainder_due.isoformat() if x.remainder_due else None,
        "status": x.status,
        "status_label": STATUSES[x.status],
        "late_days": x.late_days,
        "control": control,
        "order": x.doc.refs.get("order"),
        "lines": [
            {"ref": ln.ref, "description": ln.description, "ordered": ln.quantity, "delivered": ln.delivered}
            for ln in x.lines
        ],
        "anomalies": mine,
        "doc_status": x.doc.status,
        "chain": [{"key": k, "label": CHAIN_LABELS[k], "present": k in x.chain} for k in CHAIN],
    }
