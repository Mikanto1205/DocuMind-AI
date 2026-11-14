from sqlalchemy import func
from sqlalchemy.orm import Session

from app.features.documents.models import Document, ExtractionField
from app.features.rules.service import to_number

LINKED = ("facture", "bon_commande", "bon_livraison")
TOL = 0.01


def field_value(doc: Document, name: str):
    for f in doc.fields:
        if f.name == name:
            return f.value
    return None


def _ref(doc: Document) -> str:
    return (field_value(doc, "numero_commande") or "").strip().lower()


def _sup(doc: Document) -> str:
    return (field_value(doc, "fournisseur") or "").strip().lower()


def _n(doc: Document, name: str):
    return to_number(field_value(doc, name))


def _fmt(n: float) -> str:
    s = f"{n:,.0f}" if abs(n - round(n)) < 0.005 else f"{n:,.2f}"
    return s.replace(",", " ")


def _differs(a, b) -> bool:
    return a is not None and b is not None and abs(a - b) > max(0.005, TOL * max(abs(a), abs(b)))


def related_documents(db: Session, doc: Document) -> list[Document]:
    ref = _ref(doc)
    if not ref or doc.doc_type not in LINKED:
        return []
    return (
        db.query(Document)
        .join(ExtractionField, ExtractionField.document_id == Document.id)
        .filter(
            Document.id != doc.id,
            Document.tenant_id == doc.tenant_id,
            Document.status != "rejete",
            Document.doc_type.in_(LINKED),
            ExtractionField.name == "numero_commande",
            func.lower(func.trim(ExtractionField.value)) == ref,
        )
        .all()
    )


def _lines(doc: Document, po: Document, dl: Document | None, add) -> None:
    qi, pi = _n(doc, "quantite"), _n(doc, "prix_unitaire")
    qp, pp = _n(po, "quantite"), _n(po, "prix_unitaire")
    if _differs(pi, pp):
        add(
            "haute",
            f"Prix unitaire facturé ({_fmt(pi)}) différent du bon de commande ({_fmt(pp)}). "
            "Proposition : demander une facture rectificative ou un avoir.",
            po.id,
        )
    if qi is not None and qp is not None and qi > qp * (1 + TOL):
        add(
            "haute",
            f"Quantité facturée ({_fmt(qi)}) supérieure à la quantité commandée ({_fmt(qp)}). "
            "Proposition : refuser l'excédent ou faire régulariser le bon de commande.",
            po.id,
        )
    if dl is not None:
        ql = _n(dl, "quantite")
        if qi is not None and ql is not None and qi > ql * (1 + TOL):
            add(
                "haute",
                f"Quantité facturée ({_fmt(qi)}) supérieure à la quantité livrée ({_fmt(ql)}). "
                "Proposition : ne payer que la quantité livrée ou demander un avoir.",
                dl.id,
            )


def _lines_multiline(db: Session, doc: Document, po: Document, add) -> None:
    """Compare les lignes d'article ligne par ligne (tableaux multi-lignes)."""
    from app.features.documents.models import DocumentLine

    inv_lines = (
        db.query(DocumentLine)
        .filter(DocumentLine.document_id == doc.id, DocumentLine.tenant_id == doc.tenant_id)
        .order_by(DocumentLine.line_no)
        .all()
    )
    po_lines = (
        db.query(DocumentLine)
        .filter(DocumentLine.document_id == po.id, DocumentLine.tenant_id == doc.tenant_id)
        .order_by(DocumentLine.line_no)
        .all()
    )
    if not inv_lines or not po_lines:
        return
    by_desc = {line.description: line for line in po_lines if line.description}
    for inv in inv_lines:
        po_line = by_desc.get(inv.description)
        if not po_line:
            add("moyenne", f"Article « {inv.description} » absent du bon de commande.", po.id)
            continue
        if _differs(inv.unit_price, po_line.unit_price):
            add(
                "haute",
                f"Prix unitaire de « {inv.description} » ({_fmt(inv.unit_price)}) "
                f"≠ bon de commande ({_fmt(po_line.unit_price)}).",
                po.id,
            )
        if inv.quantity and po_line.quantity and inv.quantity > po_line.quantity * (1 + TOL):
            add(
                "haute",
                f"Quantité de « {inv.description} » ({_fmt(inv.quantity)}) > commandée ({_fmt(po_line.quantity)}).",
                po.id,
            )


def reconcile(db: Session, doc: Document) -> list[dict]:
    ref = _ref(doc)
    if doc.doc_type not in LINKED or not ref:
        return []
    group = [doc] + related_documents(db, doc)
    pos = [d for d in group if d.doc_type == "bon_commande"]
    invs = [d for d in group if d.doc_type == "facture"]
    dels = [d for d in group if d.doc_type == "bon_livraison"]
    out: list[dict] = []
    label = ref.upper()

    def add(severity: str, message: str, related: int | None = None):
        out.append({"kind": "reconciliation", "severity": severity, "message": message, "related": related})

    if doc.doc_type != "bon_commande" and not pos:
        add(
            "moyenne",
            f"Aucun bon de commande n°{label} trouvé. "
            "Proposition : importer le bon de commande ou corriger la référence.",
        )
        return out

    po = pos[0]
    po_amt = to_number(field_value(po, "montant_ttc"))
    total_inv = sum(a for a in (to_number(field_value(d, "montant_ttc")) for d in invs) if a)
    over = bool(po_amt and total_inv > po_amt * (1 + TOL) + 0.5)

    if doc.doc_type == "facture":
        if _sup(po) and _sup(doc) and _sup(po) != _sup(doc):
            add(
                "haute",
                f"Fournisseur différent du bon de commande n°{label} ({field_value(po, 'fournisseur')}). "
                "Proposition : vérifier l'émetteur ou la référence.",
                po.id,
            )
        if over:
            add(
                "haute",
                f"Montant facturé ({_fmt(total_inv)}) supérieur au bon de commande ({_fmt(po_amt)}). "
                "Proposition : demander un avoir ou faire corriger le bon de commande.",
                po.id,
            )
        if not dels:
            add("info", "Aucun bon de livraison rapproché. Proposition : attendre la livraison avant paiement.", po.id)
        else:
            dl = dels[0]
            if _sup(dl) and _sup(doc) and _sup(dl) != _sup(doc):
                add(
                    "moyenne",
                    "Fournisseur différent du bon de livraison. Proposition : contrôler les deux documents.",
                    dl.id,
                )
            da, ia = to_number(field_value(dl, "montant_ttc")), to_number(field_value(doc, "montant_ttc"))
            if da and ia and abs(da - ia) > max(1, TOL * ia):
                add(
                    "moyenne",
                    f"Écart entre la facture ({_fmt(ia)}) et le bon de livraison ({_fmt(da)}). "
                    "Proposition : demander une facture rectificative.",
                    dl.id,
                )
        _lines(doc, po, dels[0] if dels else None, add)
        _lines_multiline(db, doc, po, add)
    elif doc.doc_type == "bon_commande":
        if over:
            add(
                "haute",
                f"Les factures liées ({_fmt(total_inv)}) dépassent ce bon de commande ({_fmt(po_amt)}). "
                "Proposition : bloquer le paiement du surplus.",
                invs[0].id if invs else None,
            )
        for d in invs:
            if _sup(d) and _sup(doc) and _sup(d) != _sup(doc):
                add(
                    "moyenne",
                    "Une facture liée provient d'un autre fournisseur. Proposition : vérifier la référence.",
                    d.id,
                )
                break
    else:  # bon_livraison
        if _sup(po) and _sup(doc) and _sup(po) != _sup(doc):
            add(
                "haute",
                f"Fournisseur différent du bon de commande n°{label}. Proposition : vérifier la livraison.",
                po.id,
            )
        ql, qp = _n(doc, "quantite"), _n(po, "quantite")
        if ql is not None and qp is not None:
            if ql > qp * (1 + TOL):
                add(
                    "moyenne",
                    f"Quantité livrée ({_fmt(ql)}) supérieure à la quantité commandée ({_fmt(qp)}). "
                    "Proposition : refuser l'excédent ou régulariser la commande.",
                    po.id,
                )
            elif ql < qp * (1 - TOL):
                add(
                    "info",
                    f"Livraison partielle : {_fmt(ql)} livrés sur {_fmt(qp)} commandés. "
                    "Proposition : suivre le reliquat avant de solder le paiement.",
                    po.id,
                )
    return out
