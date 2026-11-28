"""Lecture des documents d'achat : type (10 types), fournisseur, références, montants, articles, catégorie.

Les articles sont lus dans le tableau du texte (en-tête « Désignation / Qté / Prix unitaire / Total ») ; à défaut,
dans les lignes extraites, en recollant les colonnes fusionnées seulement quand quantité × prix = total. Une ligne
qui ne se vérifie pas est écartée plutôt que devinée."""

import datetime as dt
import re
from dataclasses import dataclass, field

from app.features.assistant import filters as flt
from app.features.contracts.text import fold
from app.features.finance import classify as fc
from app.features.rules.service import parse_date, to_number

# (clé, libellé, principal, types enregistrés, motif de titre sur texte sans accents)
KINDS: list[tuple[str, str, bool, tuple[str, ...], str]] = [
    ("demande_achat", "Demande d'achat", True, (), r"demande d.achat|expression de besoin|demande d.approvisionnement"),
    ("devis", "Devis fournisseur", True, ("devis",), r"\bdevis\b|proposition commerciale|offre de prix"),
    ("bon_commande", "Bon de commande", True, ("bon_commande",), r"bon de commande|purchase order"),
    ("facture", "Facture fournisseur", True, ("facture",), r"\bfacture\b|invoice"),
    ("bon_livraison", "Bon de livraison", True, ("bon_livraison",), r"bon de livraison|bordereau de livraison"),
    ("avoir", "Avoir fournisseur", False, ("avoir",), r"\bavoir\b|note de credit"),
    (
        "paiement",
        "Reçu ou justificatif de paiement",
        False,
        ("recu", "autorisation_d_ordre_de_virement"),
        r"justificatif de paiement|recu de paiement|ordre de virement",
    ),
    ("contrat", "Contrat fournisseur", False, (), r"$^"),  # reconnu par l'analyse des contrats
    ("catalogue", "Catalogue ou grille tarifaire", False, (), r"catalogue|grille tarifaire|liste de prix|bareme"),
    (
        "reception",
        "Rapport de réception",
        False,
        (),
        r"rapport de reception|proces.verbal de reception|bon de reception",
    ),
]
LABELS = {k: label for k, label, _, _, _ in KINDS}
PRINCIPAL = {k: p for k, _, p, _, _ in KINDS}
SUPPLIER_CONTRACTS = {"achat", "prestation", "sous_traitance", "transport", "location", "commercial"}

CATEGORIES: list[tuple[str, str]] = [
    (
        "Matériel informatique",
        r"equipements? informatiques?|ordinateur|\bpc\b|portable|serveur|ecran|souris|clavier|"
        r"imprimante|logiciel|licence|"
        r"materiel informatique|reseau|routeur",
    ),
    ("Fournitures de bureau", r"papier|ramette|classeur|stylo|cartouche|toner|encre|fournitures|bureautique|enveloppe"),
    ("Matières premières", r"matiere|ciment|acier|bois|sable|farine|tissu|carburant|gasoil|plastique|metal"),
    (
        "Prestations de services",
        r"prestation|service|installation|maintenance|conseil|formation|transport|livraison|"
        r"nettoyage|gardiennage|telecom|telma|abonnement|loyer|location|immobilier",
    ),
]
HEADER_WORDS = re.compile(
    r"^(r[ée]f\.?|d[ée]signation|description|article|qt[ée]|quantit[ée]|prix unitaire|p\.?u\.?|"
    r"total|montant|unit[ée]|observation|tva)",
    re.I,
)
# Total TTC écrit dans le texte, suivi de sa devise (« TOTAL TTC\n8 424 000 MGA »)
TOTAL_TTC = re.compile(r"total\s+ttc[^\n\d]{0,30}\n?\s*(\d[\d   .,]*\d)\s*([A-Z€]{0,3})", re.I)
NOT_ITEM = re.compile(
    r"^(nif|stat|t[ée]l|banque|iban|total|sous.total|tva|net|montant|r[ée]f[ée]rence|date|page)\b", re.I
)
SUPPLIER_HEADING = re.compile(
    r"^\s*(?:[ée]metteur\s*/\s*fournisseur|fournisseur|prestataire|vendeur|[ée]metteur)\s*:?\s*$", re.I | re.M
)


@dataclass
class Line:
    ref: str | None
    description: str
    quantity: float | None
    unit_price: float | None
    total: float | None
    delivered: float | None = None  # quantité livrée (bon de livraison)


@dataclass
class PurchaseDoc:
    id: int
    uuid: str
    filename: str
    kind: str
    status: str
    supplier: str | None
    supplier_nif: str | None
    client: str | None
    refs: dict
    date: dt.date | None
    amount: float | None
    currency: str | None
    lines: list[Line]
    category: str
    created_at: dt.datetime | None
    text: str = ""
    values: dict = field(default_factory=dict)
    system_anomalies: list = field(default_factory=list)


def alnum(s: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", fold(s or "").upper())


def kind_of(doc_type: str | None, label: str | None, text: str, contract_category: str | None) -> str | None:
    if contract_category in SUPPLIER_CONTRACTS:
        return "contrat"
    for key, _, _, types, _ in KINDS:
        if doc_type in types:
            return key
    title = fold("\n".join(ln for ln in (text or "").splitlines()[:8] if ln.strip()) + " " + (label or ""))
    for key, _, _, _, pattern in KINDS:
        if key not in ("facture", "avoir") and re.search(pattern, title):
            return key
    return None


def _num(s: str) -> float | None:
    s = re.sub(r"(MGA|Ar|EUR|€|\(.*?\))", "", s or "", flags=re.I).strip()
    return to_number(s) if re.fullmatch(r"-?[\d\s  .,]+", s or "") else None


def _column(col: dict[str, int], *keys: str) -> int | None:
    """Position de la première colonne dont l'en-tête contient l'un des mots donnés."""
    return next((k for h, k in col.items() if any(x in h for x in keys)), None)


def table_lines(text: str) -> list[Line]:
    """Tableau d'articles écrit une cellule par ligne (sortie OCR) : en-têtes puis rangées de même largeur."""
    rows = [ln.strip() for ln in (text or "").splitlines()]
    for i in range(len(rows)):
        heads = []
        j = i
        while j < len(rows) and HEADER_WORDS.match(rows[j]) and len(rows[j]) < 30:
            heads.append(fold(rows[j]))
            j += 1
        names = " ".join(heads)
        if (
            len(heads) < 3
            or not re.search(r"designation|description|article", names)
            or not re.search(r"qt|quantit", names)
        ):
            continue
        col = {h: k for k, h in enumerate(heads)}
        c_ref, c_desc = _column(col, "ref"), _column(col, "designation", "description", "article")
        c_qty = (
            _column(col, "qte commandee", "quantite commandee")
            if _column(col, "livree") is not None
            else _column(col, "qt", "quantit")
        )
        c_del, c_price, c_total = (
            _column(col, "livree"),
            _column(col, "prix", "p.u", "pu"),
            _column(col, "total", "montant"),
        )
        out, k, n = [], j, len(heads)
        while k + n <= len(rows):
            cells = rows[k : k + n]
            if NOT_ITEM.match(cells[0]) or not re.search(r"[A-Za-zÀ-ÿ]{3,}", cells[c_desc] or ""):
                break
            vals = {c: _num(cells[c]) for c in (c_qty, c_del, c_price, c_total) if c is not None}
            if c_qty is not None and vals.get(c_qty) is None:
                break
            out.append(
                Line(
                    cells[c_ref] if c_ref is not None else None,
                    cells[c_desc],
                    vals.get(c_qty),
                    vals.get(c_price),
                    vals.get(c_total),
                    vals.get(c_del),
                )
            )
            k += n
        if out:
            return out
    return []


def repaired_lines(db_lines) -> list[Line]:
    """Lignes extraites : prix et total fusionnés (« 32000006400 » = 3 200 000 | 6 400 000) recollés seulement si
    quantité × prix = total ; libellés techniques (NIF, STAT, banque…) écartés."""
    out = []
    for ln in db_lines:
        desc = (ln.description or "").strip()
        if not re.search(r"[A-Za-zÀ-ÿ]{3,}", desc) or NOT_ITEM.match(desc) or ln.quantity in (None, 0):
            continue
        q, p, t = ln.quantity, ln.unit_price, ln.total
        if p and t and abs(q * p - t) <= max(1, 0.005 * t):
            out.append(Line(None, desc, q, p, t))
            continue
        digits = str(int(p)) if p and float(p).is_integer() else ""
        # Découpages possibles : le total ne commence pas par 0 et vérifie quantité × prix ; un seul accepté
        splits = [
            (int(digits[:cut]), int(digits[cut:]))
            for cut in range(1, len(digits))
            if digits[cut] != "0" and int(digits[:cut]) and abs(q * int(digits[:cut]) - int(digits[cut:])) <= 0.5
        ]
        if len(splits) == 1:
            out.append(Line(None, desc, q, float(splits[0][0]), float(splits[0][1])))
    return out


def supplier_from_text(text: str) -> str | None:
    m = SUPPLIER_HEADING.search(text or "")
    if m:
        nxt = next((ln.strip() for ln in text[m.end() :].splitlines() if ln.strip()), None)
        if nxt and re.search(r"[A-Za-z]{3,}", nxt) and not re.match(r"^\d", nxt):
            return nxt[:80]
    return None


def refs_of(v: dict, text: str) -> dict:
    """Références utiles au rapprochement (numéros de facture, commande, livraison, devis, avoir, facture d'origine)."""

    def grab(pattern):
        m = re.search(pattern, text or "", re.I)
        return m.group(1).strip() if m else None

    return {
        "invoice": v.get("numero_facture"),
        "order": v.get("numero_commande")
        or grab(r"bon de commande(?: li[ée])?\s*:?\s*\n?\s*([A-Z]{1,5}-?\d[\w/-]{3,})"),
        "delivery": v.get("numero_livraison") or grab(r"bon de livraison\s*:\s*([A-Z]{1,5}-?\d[\w/-]{3,})"),
        "quote": v.get("numero_devis") or grab(r"num[ée]ro du devis\s*:?\s*([A-Z]{1,5}-?\d[\w/-]{3,})"),
        "credit": v.get("numero_avoir") or grab(r"n[°o] d.avoir\s*\n?\s*([A-Z]{1,5}-?\d[\w/-]{3,})"),
        "origin_invoice": grab(r"facture d.origine\s*:?\s*\n?\s*([A-Z]{1,5}-?\d[\w/-]{3,})"),
        "quote_cited": grab(r"devis\s+(?:n[°o]\s*)?([A-Z]{2,5}-\d{4}-\d{2,6})"),
        "reference": v.get("reference") or v.get("numero_recu"),
    }


def category_of(lines: list[Line], text: str, supplier: str | None) -> str:
    """Catégorie de dépense : article le plus coûteux, sinon objet / nom du fournisseur ; « Autres » à défaut."""
    candidates = sorted(lines, key=lambda ln: -(ln.total or 0))
    zones = [fold(ln.description) for ln in candidates] + [fold(supplier or ""), fold((text or "")[:1500])]
    for zone in zones:
        for label, pattern in CATEGORIES:
            if re.search(pattern, zone):
                return label
    return "Autres"


def read(d, db_lines, contract_category: str | None = None) -> PurchaseDoc | None:
    kind = kind_of(d.doc_type, d.doc_type_label, d.ocr_text or "", contract_category)
    if kind is None:
        return None
    v = flt.values(d)
    text = d.ocr_text or ""
    supplier = fc.first(
        v,
        (
            "fournisseur",
            "emetteur",
            "commercant",
            "prestataire",
            "emis_par",
            "recu_de",
            "beneficiaire",
            "le_fournisseur",
        ),
    )
    supplier = (supplier or supplier_from_text(text) or "").split(",")[0].strip() or None
    if kind == "facture" and fc.is_own(supplier):
        return None  # facture émise par l'organisation : une vente, pas un achat
    nif = v.get("nif_fournisseur") or v.get("nif_commercant") or (v.get("nif") if kind != "paiement" else None)
    raw = fc.first(v, ("montant_ttc", "total_ttc", "montant", "net_a_payer"))
    amount = to_number(raw) if raw else None
    if not amount and (m := TOTAL_TTC.search(text)):
        amount, raw = to_number(m.group(1)), f"{m.group(1)} {m.group(2)}"  # devise lue juste après le total
    amount = amount or None  # un total à zéro n'est pas un montant
    lines = table_lines(text) or repaired_lines(db_lines)
    when = parse_date(
        fc.first(
            v,
            (
                "date_emission",
                "date_d_emission",
                "date_demission",
                "date_de_livraison",
                "date",
                "date_paiement",
                "date_d_execution",
            ),
        )
    )
    return PurchaseDoc(
        id=d.id,
        uuid=str(d.uuid),
        filename=d.filename,
        kind=kind,
        status=d.status,
        supplier=supplier,
        supplier_nif=re.sub(r"\D", "", nif) if nif else None,
        client=v.get("client") or v.get("le_client"),
        refs=refs_of(v, text),
        date=when or (d.created_at.date() if d.created_at else None),
        amount=amount,
        currency=fc.amount_currency(v, raw) if amount is not None else None,
        lines=lines,
        category=category_of(lines, text, supplier),
        created_at=d.created_at,
        text=text,
        values=v,
        system_anomalies=[a for a in d.anomalies if not a.resolved],
    )


def supplier_key(p: PurchaseDoc) -> str | None:
    """Un fournisseur = son nom (sans accents ni ponctuation) ; le NIF seul quand aucun nom n'est lu. Le NIF ne sert
    pas de clé principale : un même NIF lu pour plusieurs fournisseurs est une incohérence, pas une fusion."""
    name = re.sub(r"[^a-z0-9]", "", fold(p.supplier or ""))
    if len(name) >= 3:
        return f"nom:{name}"
    return f"nif:{p.supplier_nif}" if p.supplier_nif and len(p.supplier_nif) >= 6 else None
