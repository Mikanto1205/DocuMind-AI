"""2. Clauses et obligations : découpage par articles, type de chaque clause, obligations de chaque partie.

Une clause est un passage réel du contrat (titre, extrait, position, page). Une clause « absente » signifie
qu'aucun passage ne la traite dans le texte lu : c'est signalé, jamais comblé."""

import re

from app.features.contracts import text as tx
from app.features.extraction.pipeline import page_of

CLAUSE_TYPES: list[tuple[str, str, str]] = [
    ("objet", "Objet", r"\bobjet\b"),
    ("duree", "Durée", r"\bduree\b|prend effet|periode d.essai|date d.effet"),
    (
        "paiement",
        "Conditions de paiement",
        r"paiement|\bprix\b|remuneration|salaire|loyer|acompte|facturation|honoraires",
    ),
    ("obligations", "Obligations", r"\bobligations?\b|s.engage"),
    ("confidentialite", "Confidentialité", r"confidential|secret professionnel|non[- ]divulgation"),
    ("responsabilite", "Responsabilité", r"responsabilit"),
    ("garanties", "Garanties", r"garantie"),
    ("resiliation", "Résiliation", r"resiliation|resilier|rupture|fin du contrat"),
    ("penalites", "Pénalités", r"penalit|interets de retard|indemnite (forfaitaire )?de retard|astreinte"),
    ("renouvellement", "Renouvellement", r"renouvel|reconduction|prorog"),
    ("litiges", "Règlement des différends", r"differend|litige|juridiction|tribunal|arbitrage"),
    ("force_majeure", "Force majeure", r"force majeure"),
    ("propriete", "Propriété intellectuelle", r"propriete intellectuelle|droits d.auteur"),
    ("exclusivite", "Exclusivité / non-concurrence", r"non[- ]concurrence|exclusivit"),
    ("particulieres", "Conditions particulières", r"conditions particulieres|dispositions particulieres"),
]
CLAUSE_LABELS = {k: label for k, label, _ in CLAUSE_TYPES}
HEADING = re.compile(r"^[ \t]*(?:article|art\.)\s*(\d+|premier|1er)\b[^\n]*", re.I | re.M)
OBLIGATION = re.compile(
    r"\b(l[ea]\s+|l['’]\s?)([A-Za-zÀ-ÿ-]{4,30})\s+(?:s['’]engage|est\s+tenue?|devra|doit|s['’]oblige|assure|garantit)",
    re.I,
)


def segments(text: str) -> list[tuple[int, int, str]]:
    """(début, fin, titre) de chaque article ; sans articles, chaque paragraphe (séparé par une ligne vide)."""
    heads = list(HEADING.finditer(text))
    if heads:
        stop = re.search(r"^\s*signatures?\b|^\s*fait\s+[àa]\b|^\s*lu et approuv", text[heads[-1].end() :], re.I | re.M)
        end_all = heads[-1].end() + stop.start() if stop else len(text)
        return [
            (h.start(), heads[i + 1].start() if i + 1 < len(heads) else end_all, h.group(0).strip())
            for i, h in enumerate(heads)
        ]
    out, pos = [], 0
    for block in re.split(r"\n\s*\n", text):
        start = text.find(block, pos)
        if len(block.strip()) > 40:
            out.append((start, start + len(block), block.strip().splitlines()[0][:80]))
        pos = start + len(block)
    return out


def classify_segment(title: str, body: str) -> list[str]:
    """Types d'une clause : ceux du titre d'abord ; à défaut, ceux du contenu (mots caractéristiques)."""
    t, b = tx.fold(title), tx.fold(body)
    head = [k for k, _, rx in CLAUSE_TYPES if re.search(rx, t)]
    if head:
        return head
    return [k for k, _, rx in CLAUSE_TYPES if re.search(rx, b)][:3]


def analyse(text: str, pages) -> dict:
    clauses = []
    for start, end, title in segments(text):
        body = text[start:end]
        kinds = classify_segment(title, body[len(title) :])
        content = re.sub(r"\s+", " ", body[len(title) :]).strip()
        clauses.append(
            {
                "title": re.sub(r"\s+", " ", title),
                "types": kinds,
                "labels": [CLAUSE_LABELS[k] for k in kinds],
                "excerpt": content[:450] + ("…" if len(content) > 450 else ""),
                "offset": start,
                "page": page_of(pages, start) if pages else 1,
            }
        )
    covered = {k for c in clauses for k in c["types"]}
    # Clauses traitées hors d'un article dédié (ex. confidentialité citée dans les obligations) : présence relevée
    plain = tx.fold(text)
    mentioned = {k for k, _, rx in CLAUSE_TYPES if k not in covered and re.search(rx, plain)}
    return {
        "clauses": clauses,
        "present": sorted(covered),
        "mentioned": sorted(mentioned),
        "obligations": obligations(text, pages),
    }


def obligations(text: str, pages) -> list[dict]:
    """Phrases d'engagement regroupées par partie (« Le Fournisseur s'engage à … »)."""
    by: dict[str, list[dict]] = {}
    for s, e in tx.sentences(text):
        sentence = text[s:e]
        m = OBLIGATION.search(sentence)
        if not m:
            continue
        party = m.group(2).capitalize()
        if party.lower() in ("presente", "present", "contrat", "partie", "parties"):
            continue
        clean = re.sub(r"\s+", " ", sentence).strip()
        by.setdefault(party, []).append(
            {"text": clean[:300], "offset": s + m.start(), "page": page_of(pages, s) if pages else 1}
        )
    return [{"party": p, "count": len(items), "items": items[:8]} for p, items in by.items()]
