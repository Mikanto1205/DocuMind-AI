"""Contrôle des achats : règles déterministes (aucun calcul confié à l'IA).

Doublons de facture, écarts de prix et de quantité (dossiers rapprochés), facture sans commande, commande sans
facture, livraison sans commande, facture d'origine absente, fournisseur non reconnu, NIF partagé. Chaque anomalie
a une clé stable (type + documents) qui porte son statut de traitement. Budget : non contrôlé sans budget saisi."""

import datetime as dt
import re
from collections import defaultdict

from app.features.contracts.text import fold
from app.features.purchases.documents import LABELS, PurchaseDoc, alnum
from app.features.purchases.matching import Dossier

TYPES = {
    "doublon": "Facture en double",
    "ecart_prix": "Écart de prix",
    "ecart_quantite": "Écart de quantité",
    "livraison_partielle": "Livraison partielle",
    "facture_sans_commande": "Facture sans bon de commande",
    "commande_sans_facture": "Commande sans facture",
    "livraison_sans_commande": "Livraison sans bon de commande",
    "facture_absente": "Facture d'origine non importée",
    "fournisseur_inconnu": "Fournisseur non reconnu",
    "nif_partage": "Même NIF pour plusieurs fournisseurs",
}
ORDER_WITHOUT_INVOICE_DAYS = 30


def _ref(d: PurchaseDoc) -> dict:
    return {"id": d.uuid, "filename": d.filename, "kind": LABELS[d.kind]}


def _anomaly(kind, level, title, description, docs, values=None, gap=None, supplier=None, recommendation=None):
    key = f"{kind}:{','.join(sorted(d.uuid for d in docs))}"[:200]
    detected = max((d.created_at for d in docs if d.created_at), default=None)
    return {
        "key": key,
        "type": kind,
        "type_label": TYPES[kind],
        "level": level,
        "title": title,
        "description": description,
        "documents": [_ref(d) for d in docs],
        "values": [{"label": k, "value": v} for k, v in (values or [])],
        "gap": gap,
        "supplier": supplier or next((d.supplier for d in docs if d.supplier), None),
        "detected_at": detected.isoformat() if detected else None,
        "recommendation": recommendation or "Comparer avec les documents originaux avant toute décision.",
    }


def detect(docs: list[PurchaseDoc], dossiers: list[Dossier], today: dt.date | None = None) -> list[dict]:
    today = today or dt.date.today()
    out = []
    in_dossier = {m.id: k for k in dossiers for m in k.members}

    # A. Factures en double : même fournisseur et même numéro, ou copie signalée à l'import
    seen = defaultdict(list)
    for d in docs:
        if d.kind == "facture" and (num := alnum(d.refs.get("invoice"))) and len(num) >= 3:
            seen[(re.sub(r"[^a-z0-9]", "", fold(d.supplier or "")), num)].append(d)
    flagged = set()
    for group in seen.values():
        if len(group) > 1:
            flagged |= {d.id for d in group}
            out.append(
                _anomaly(
                    "doublon",
                    "eleve",
                    f"Facture {group[0].refs['invoice']} présente {len(group)} fois",
                    "Même fournisseur et même numéro de facture : risque de double paiement.",
                    group,
                    [("Montants", " / ".join(str(d.amount or "—") for d in group))],
                    recommendation="Ne payer qu'une fois ; écarter la copie après vérification.",
                )
            )
    for d in docs:
        if (
            d.id not in flagged
            and any(a.kind == "doublon" for a in d.system_anomalies)
            and d.kind in ("facture", "avoir")
        ):
            out.append(
                _anomaly(
                    "doublon",
                    "eleve",
                    f"{LABELS[d.kind]} importé(e) en double",
                    next(a.message for a in d.system_anomalies if a.kind == "doublon"),
                    [d],
                    recommendation="Ne payer qu'une fois ; écarter la copie après vérification.",
                )
            )

    # B/C. Écarts de prix et de quantité dans les dossiers rapprochés
    for k in dossiers:
        for g in k.gaps:
            out.append(
                _anomaly(
                    g["type"],
                    g["level"],
                    f"{g['title']} — {g['article']}",
                    f"{g['title']} pour « {g['article']} » : {g['gap']}.",
                    k.members,
                    g["values"],
                    g["gap"],
                    recommendation="Ne payer que ce qui a été livré au prix convenu ; demander un avoir ou "
                    "une facture rectificative si besoin.",
                )
            )

    # D/E. Factures sans commande, commandes sans facture (seulement si l'organisation utilise des bons de commande)
    orders = [d for d in docs if d.kind == "bon_commande"]
    if orders:
        for d in docs:
            k = in_dossier.get(d.id)
            kinds = {m.kind for m in k.members} if k else {d.kind}
            if d.kind == "facture" and "bon_commande" not in kinds:
                out.append(
                    _anomaly(
                        "facture_sans_commande",
                        "modere",
                        f"Facture {d.refs.get('invoice') or d.filename} sans commande",
                        "Aucun bon de commande correspondant n'a été retrouvé.",
                        [d],
                        recommendation="Retrouver la commande ou faire approuver la dépense.",
                    )
                )
            if (
                d.kind == "bon_commande"
                and "facture" not in kinds
                and d.date
                and (today - d.date).days > ORDER_WITHOUT_INVOICE_DAYS
            ):
                out.append(
                    _anomaly(
                        "commande_sans_facture",
                        "faible",
                        f"Commande {d.refs.get('order') or d.filename} sans facture",
                        f"Aucune facture associée {(today - d.date).days} jours après la commande.",
                        [d],
                        recommendation="Relancer le fournisseur ou clôturer la commande.",
                    )
                )
    for k in dossiers:
        for msg in k.missing:
            doc = k.members[0]
            if msg.startswith("Bon de commande"):
                out.append(
                    _anomaly(
                        "livraison_sans_commande",
                        "modere",
                        "Bon de commande lié introuvable",
                        msg,
                        k.members,
                        recommendation="Importer le bon de commande pour vérifier les quantités et les prix.",
                    )
                )
            elif msg.startswith("Facture"):
                out.append(
                    _anomaly(
                        "facture_absente",
                        "faible",
                        "Facture d'origine non importée",
                        msg,
                        [doc],
                        recommendation="Importer la facture d'origine pour suivre le solde dû.",
                    )
                )

    # F. Fournisseur non reconnu ou mal lu
    for d in docs:
        name = (d.supplier or "").strip()
        if d.kind in ("paiement", "contrat"):
            continue
        if not name and not d.supplier_nif:
            out.append(
                _anomaly(
                    "fournisseur_inconnu",
                    "modere",
                    f"Fournisseur non identifié — {LABELS[d.kind]}",
                    "Ni nom ni NIF du fournisseur n'ont été lus sur le document.",
                    [d],
                    recommendation="Compléter le fournisseur dans la page Validation.",
                )
            )
        elif name and (re.match(r"^\d", name) or re.match(r"^[^\wÀ-ÿ]", name)):
            out.append(
                _anomaly(
                    "fournisseur_inconnu",
                    "faible",
                    f"Nom de fournisseur mal lu — {LABELS[d.kind]}",
                    f"Le nom lu (« {name} ») ressemble à une adresse ou contient des caractères parasites.",
                    [d],
                    recommendation="Corriger le nom du fournisseur dans la page Validation.",
                )
            )

    # NIF identique lu pour des fournisseurs différents
    by_nif = defaultdict(set)
    nif_docs = defaultdict(list)
    for d in docs:
        if d.supplier_nif and d.supplier:
            by_nif[d.supplier_nif].add(re.sub(r"[^a-z0-9]", "", fold(d.supplier)))
            nif_docs[d.supplier_nif].append(d)
    for nif, names in by_nif.items():
        if len(names) > 1:
            group = nif_docs[nif]
            shown = sorted({d.supplier for d in group})
            out.append(
                _anomaly(
                    "nif_partage",
                    "modere",
                    f"NIF {nif} lu pour {len(names)} fournisseurs",
                    f"Fournisseurs concernés : {', '.join(shown[:6])}. Un NIF identifie une seule entreprise.",
                    group,
                    [("NIF", nif), ("Fournisseurs", str(len(names)))],
                    recommendation="Vérifier le NIF sur chaque facture (erreur de saisie ou de lecture).",
                )
            )
    return out
