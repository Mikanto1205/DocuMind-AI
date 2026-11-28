"""Rapprochement documentaire : dossiers d'achat (devis → commande → livraison → facture → avoir / paiement).

Liens automatiques uniquement sur des références écrites (numéro de commande, facture d'origine, devis ou bon de
livraison cité) — jamais sur un montant seul. Une décision humaine (associer / refuser) l'emporte toujours. Les
correspondances plausibles sans référence commune sont seulement proposées (même fournisseur, dates proches)."""

import difflib
import hashlib
import re
from dataclasses import dataclass, field

from app.features.contracts.text import fold
from app.features.purchases.documents import LABELS, Line, PurchaseDoc, alnum, supplier_key

TOL = 0.005
SUGGEST_DAYS = 45
COMPLEMENTARY = {
    frozenset({"devis", "bon_commande"}),
    frozenset({"bon_commande", "bon_livraison"}),
    frozenset({"bon_livraison", "facture"}),
    frozenset({"bon_commande", "facture"}),
    frozenset({"facture", "avoir"}),
    frozenset({"facture", "paiement"}),
    frozenset({"devis", "facture"}),
    frozenset({"demande_achat", "bon_commande"}),
    frozenset({"bon_livraison", "reception"}),
}


@dataclass
class Dossier:
    key: str
    members: list[PurchaseDoc]
    reasons: list[str]
    missing: list[str] = field(default_factory=list)
    items: list[dict] = field(default_factory=list)
    gaps: list[dict] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "ecart" if self.gaps else "incomplet" if self.missing else "conforme"


def _pair(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


def _ref_ok(r: str | None) -> str | None:
    s = alnum(r)
    return s if len(s) >= 4 else None


def auto_edges(docs: list[PurchaseDoc]) -> dict[tuple[int, int], str]:
    edges: dict[tuple[int, int], str] = {}
    flat = {d.id: alnum(d.text) for d in docs}

    def link(a: PurchaseDoc, b: PurchaseDoc, reason: str):
        if a.id != b.id:
            edges.setdefault(_pair(a.id, b.id), reason)

    by_order: dict[str, list[PurchaseDoc]] = {}
    for d in docs:
        if (o := _ref_ok(d.refs.get("order"))) and d.kind in ("bon_commande", "bon_livraison", "facture", "reception"):
            by_order.setdefault(o, []).append(d)
    for group in by_order.values():
        for x in group[1:]:
            link(group[0], x, f"Même numéro de commande ({group[0].refs['order']})")
    invoices = {r: d for d in docs if d.kind == "facture" and (r := _ref_ok(d.refs.get("invoice")))}
    for d in docs:
        if d.kind in ("avoir", "paiement"):
            cited = _ref_ok(d.refs.get("origin_invoice") or d.refs.get("invoice"))
            if cited and cited in invoices:
                link(d, invoices[cited], f"Facture citée ({invoices[cited].refs['invoice']})")
    for q in (d for d in docs if d.kind == "devis" and _ref_ok(d.refs.get("quote"))):
        num = alnum(q.refs["quote"])
        for d in docs:
            if (
                d.kind in ("bon_commande", "contrat", "facture", "demande_achat")
                and len(num) >= 6
                and num in flat[d.id]
            ):
                link(q, d, f"Devis cité ({q.refs['quote']})")
    for bl in (d for d in docs if d.kind == "bon_livraison" and _ref_ok(d.refs.get("delivery"))):
        num = alnum(bl.refs["delivery"])
        for d in docs:
            if d.kind in ("facture", "reception") and len(num) >= 6 and num in flat[d.id]:
                link(bl, d, f"Bon de livraison cité ({bl.refs['delivery']})")
    return edges


def build(docs: list[PurchaseDoc], decisions: dict[tuple[int, int], str]) -> list[Dossier]:
    edges = {p: r for p, r in auto_edges(docs).items() if decisions.get(p) != "refuse"}
    edges.update({p: "Associé à la main" for p, dec in decisions.items() if dec == "associe"})
    ids = {d.id for d in docs}
    parent = {i: i for i in ids}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in edges:
        if a in ids and b in ids:
            parent[root(a)] = root(b)
    groups: dict[int, list[PurchaseDoc]] = {}
    for d in docs:
        groups.setdefault(root(d.id), []).append(d)

    known_orders = {alnum(d.refs.get("order")) for d in docs if d.kind == "bon_commande"}
    known_invoices = {alnum(d.refs.get("invoice")) for d in docs if d.kind == "facture"}
    out = []
    for members in groups.values():
        member_ids = {d.id for d in members}
        reasons = sorted({r for (a, b), r in edges.items() if a in member_ids and b in member_ids})
        missing = []
        for d in members:
            o = _ref_ok(d.refs.get("order"))
            if d.kind in ("bon_livraison", "facture") and o and o not in known_orders:
                missing.append(f"Bon de commande {d.refs['order']} cité par {LABELS[d.kind].lower()} mais non importé.")
            inv = _ref_ok(d.refs.get("origin_invoice") or (d.refs.get("invoice") if d.kind == "paiement" else None))
            if d.kind in ("avoir", "paiement") and inv and inv not in known_invoices:
                cited = d.refs.get("origin_invoice") or d.refs.get("invoice")
                missing.append(f"Facture {cited} citée par {LABELS[d.kind].lower()} mais non importée.")
        if len(members) < 2 and not missing:
            continue
        key = hashlib.sha1(",".join(sorted(d.uuid for d in members)).encode()).hexdigest()[:16]
        dossier = Dossier(key, sorted(members, key=lambda d: list(LABELS).index(d.kind)), reasons, sorted(set(missing)))
        compare(dossier)
        out.append(dossier)
    return sorted(out, key=lambda x: ({"ecart": 0, "incomplet": 1, "conforme": 2}[x.status], x.key))


def _norm(s: str) -> str:
    words = [w for w in re.findall(r"[a-z0-9]+", fold(s)) if len(w) > 2 and w not in ("les", "des", "pour", "avec")]
    return " ".join(words[:5])


def _match(line: Line, rows: list[dict]) -> dict | None:
    for r in rows:
        if line.ref and r["ref"] and alnum(line.ref) == alnum(r["ref"]):
            return r
    best = max(
        rows, key=lambda r: difflib.SequenceMatcher(None, _norm(line.description), r["key"]).ratio(), default=None
    )
    if best and difflib.SequenceMatcher(None, _norm(line.description), best["key"]).ratio() >= 0.6:
        return best
    return None


def _differs(a, b) -> bool:
    return a is not None and b is not None and abs(a - b) > max(0.5, TOL * max(abs(a), abs(b)))


def _fmt(n) -> str:
    return (
        "—" if n is None else f"{n:,.0f}".replace(",", " ") if float(n).is_integer() else f"{n:,.2f}".replace(",", " ")
    )


def compare(d: Dossier) -> None:
    """Tableau article par article (quantités demandées, commandées, livrées, facturées ; prix) et écarts constatés."""
    rows: list[dict] = []
    cols = {
        "devis": ("q_quote", "p_quote"),
        "bon_commande": ("q_order", "p_order"),
        "facture": ("q_invoice", "p_invoice"),
        "avoir": ("q_credit", None),
    }
    for doc in d.members:
        for line in doc.lines:
            row = _match(line, rows)
            if row is None:
                row = {"ref": line.ref, "label": line.description, "key": _norm(line.description)}
                rows.append(row)
            if doc.kind == "bon_livraison":
                row["q_delivered"] = (row.get("q_delivered") or 0) + (
                    line.delivered if line.delivered is not None else 0
                )
                if line.quantity is not None and line.delivered is not None:
                    row["q_order_bl"] = (row.get("q_order_bl") or 0) + line.quantity
            elif doc.kind in cols:
                qk, pk = cols[doc.kind]
                row[qk] = (row.get(qk) or 0) + (line.quantity or 0)
                if pk and line.unit_price is not None:
                    row[pk] = line.unit_price
    docs_by_kind = {m.kind for m in d.members}
    for r in rows:
        ordered = r.get("q_order") if r.get("q_order") is not None else r.get("q_order_bl")
        delivered, invoiced = r.get("q_delivered"), r.get("q_invoice")
        label = r["label"]
        if invoiced is not None and delivered is not None and invoiced > delivered + 1e-9:
            d.gaps.append(
                {
                    "type": "ecart_quantite",
                    "level": "eleve",
                    "article": label,
                    "title": "Quantité facturée supérieure à la quantité livrée",
                    "values": [("Livrée", _fmt(delivered)), ("Facturée", _fmt(invoiced))],
                    "gap": f"{_fmt(invoiced - delivered)} unité(s) facturée(s) en trop",
                }
            )
        if invoiced is not None and ordered is not None and invoiced > ordered + 1e-9:
            d.gaps.append(
                {
                    "type": "ecart_quantite",
                    "level": "eleve",
                    "article": label,
                    "title": "Quantité facturée supérieure à la quantité commandée",
                    "values": [("Commandée", _fmt(ordered)), ("Facturée", _fmt(invoiced))],
                    "gap": f"{_fmt(invoiced - ordered)} unité(s) de plus que la commande",
                }
            )
        if delivered is not None and ordered is not None and delivered < ordered - 1e-9:
            d.gaps.append(
                {
                    "type": "livraison_partielle",
                    "level": "modere",
                    "article": label,
                    "title": "Livraison partielle",
                    "values": [("Commandée", _fmt(ordered)), ("Livrée", _fmt(delivered))],
                    "gap": f"{_fmt(ordered - delivered)} unité(s) restant à livrer",
                }
            )
        reference_price, ref_label = (
            (r.get("p_order"), "Commande") if r.get("p_order") is not None else (r.get("p_quote"), "Devis")
        )
        if _differs(r.get("p_invoice"), reference_price):
            d.gaps.append(
                {
                    "type": "ecart_prix",
                    "level": "eleve",
                    "article": label,
                    "title": f"Prix facturé différent du prix {('du devis' if ref_label == 'Devis' else 'commandé')}",
                    "values": [(ref_label, _fmt(reference_price)), ("Facture", _fmt(r["p_invoice"]))],
                    "gap": f"{_fmt(r['p_invoice'] - reference_price)} par unité",
                }
            )
        r.pop("key", None)
        r["ordered"] = ordered
    if "facture" in docs_by_kind and not rows:
        d.missing.append("Articles non lisibles sur les documents : comparaison des quantités et des prix impossible.")
    d.items = rows


def suggestions(docs: list[PurchaseDoc], dossiers: list[Dossier], decisions: dict) -> list[dict]:
    """Paires plausibles sans référence commune (même fournisseur, types complémentaires, dates proches)."""
    group = {m.id: k.key for k in dossiers for m in k.members}
    out = []
    for i, a in enumerate(docs):
        for b in docs[i + 1 :]:
            if frozenset({a.kind, b.kind}) not in COMPLEMENTARY or _pair(a.id, b.id) in decisions:
                continue
            if group.get(a.id) and group.get(a.id) == group.get(b.id):
                continue
            ka, kb = supplier_key(a), supplier_key(b)
            same_nif = a.supplier_nif and a.supplier_nif == b.supplier_nif
            if not ka or not (ka == kb or same_nif) or not a.date or not b.date:
                continue
            days = abs((a.date - b.date).days)
            if days <= SUGGEST_DAYS:
                out.append(
                    {
                        "a": a.uuid,
                        "b": b.uuid,
                        "a_label": f"{LABELS[a.kind]} {a.filename}",
                        "b_label": f"{LABELS[b.kind]} {b.filename}",
                        "supplier": a.supplier,
                        "reason": f"Même fournisseur, {days} jour(s) d'écart, aucune référence commune : à confirmer.",
                    }
                )
    return out[:20]
