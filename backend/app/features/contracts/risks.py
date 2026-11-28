"""3. Risques contractuels : règles explicites, chacune justifiée par un passage du contrat (ou par une absence).

Niveaux : faible, modere, eleve. Chaque risque porte une explication simple, le passage en cause (extrait, page)
et une recommandation de vérification. Ce sont des signaux d'aide à la relecture, pas un avis juridique."""

import re

from app.features.contracts import text as tx
from app.features.contracts.clauses import CLAUSE_LABELS
from app.features.extraction.pipeline import page_of
from app.features.rules.service import parse_date

LEVELS = {"faible": 1, "modere": 2, "eleve": 3}
LEVEL_LABELS = {"faible": "Faible", "modere": "Modéré", "eleve": "Élevé"}
FAMILIES = {
    "absence": "Clause importante absente",
    "renouvellement": "Renouvellement et résiliation",
    "penalites": "Pénalités",
    "defavorable": "Clause potentiellement défavorable",
    "inhabituel": "Clause inhabituelle",
    "ambigu": "Formulation ambiguë",
    "desequilibre": "Obligations déséquilibrées",
    "contradiction": "Informations contradictoires",
    "identification": "Identification et signatures",
}
ESSENTIAL = {
    "travail": ["paiement", "duree", "resiliation"],
    "confidentialite": ["confidentialite", "duree"],
    "assurance": ["paiement", "garanties", "resiliation"],
    "financement": ["paiement", "duree", "resiliation", "penalites"],
}
DEFAULT_ESSENTIAL = ["paiement", "duree", "resiliation", "responsabilite"]
COMMERCIAL = {"commercial", "prestation", "achat", "location", "sous_traitance", "transport", "indetermine"}
ESSENTIAL_HELP = {
    "paiement": "les conditions de paiement (montant, échéances, modalités)",
    "duree": "la durée ou la date d'effet",
    "resiliation": "les conditions de résiliation",
    "responsabilite": "la répartition des responsabilités",
    "confidentialite": "l'obligation de confidentialité",
    "garanties": "les garanties accordées",
    "penalites": "les pénalités ou intérêts de retard",
}
AUTO_RENEWAL = "|".join(
    (
        r"tacite\s+reconduction",
        r"reconduit\s+tacitement",
        r"renouvel[ée]\s+automatiquement",
        r"reconduction\s+automatique",
        r"renouvellement\s+automatique",
    )
)
NOTICE = re.compile(
    r"pr[ée]avis\s+(?:d.au\s+moins\s+|minimum\s+de\s+|de\s+)?([a-zéû-]+|\d+)\s*(?:\((\d+)\))?\s*(jours?|mois)", re.I
)
AMBIGUOUS = [
    r"dans un d[ée]lai raisonnable",
    r"le cas [ée]ch[ée]ant",
    r"[àa] d[ée]finir",
    r"[àa] d[ée]terminer",
    r"dans les meilleurs d[ée]lais",
    r"selon les r[èe]gles applicables",
    r"sauf accord contraire",
    r"si n[ée]cessaire",
    r"[ée]ventuellement",
    r"dans la mesure du possible",
]


def _risk(code, level, family, title, explanation, recommendation, text="", pages=None, start=None, end=None):
    r = {
        "code": code,
        "level": level,
        "level_label": LEVEL_LABELS[level],
        "family": family,
        "family_label": FAMILIES[family],
        "title": title,
        "explanation": explanation,
        "recommendation": recommendation,
        "excerpt": None,
        "offset": None,
        "page": None,
    }
    if start is not None:
        r.update(
            excerpt=tx.excerpt(text, start, end or start), offset=start, page=page_of(pages, start) if pages else 1
        )
    return r


def notice(text: str) -> tuple[re.Match, int, str] | None:
    """Préavis : (correspondance, durée en jours, libellé)."""
    m = NOTICE.search(text)
    if not m:
        return None
    n = int(m.group(2)) if m.group(2) else tx.number_word(m.group(1))
    if not n:
        return None
    days = n * 30 if tx.fold(m.group(3)).startswith("mois") else n
    return m, days, f"{n} {m.group(3)}"


def detect(text: str, pages, category: str, ident: dict, clauses: dict) -> list[dict]:
    out: list[dict] = []
    plain = tx.fold(text)
    present = set(clauses["present"]) | set(clauses["mentioned"])

    # Renouvellement automatique et préavis
    if m := re.search(AUTO_RENEWAL, plain):
        pre = notice(text)
        if pre:
            out.append(
                _risk(
                    "renouvellement_auto",
                    "modere",
                    "renouvellement",
                    "Renouvellement automatique",
                    f"Le contrat se renouvelle automatiquement ; préavis de {pre[2]} pour l'éviter.",
                    "Inscrire la date limite de dénonciation dans le suivi et décider à temps.",
                    text,
                    pages,
                    m.start(),
                    m.end(),
                )
            )
        else:
            out.append(
                _risk(
                    "renouvellement_sans_preavis",
                    "eleve",
                    "renouvellement",
                    "Renouvellement automatique sans préavis identifié",
                    "Le contrat se renouvelle automatiquement, mais aucun délai de préavis n'a été trouvé : "
                    "la date limite pour l'arrêter est inconnue.",
                    "Vérifier sur le document la durée de préavis et la forme de la dénonciation.",
                    text,
                    pages,
                    m.start(),
                    m.end(),
                )
            )

    # Résiliation unilatérale, sans préavis ni indemnité
    for m in re.finditer(
        r"resili\w*[^.]{0,120}?(a tout moment|sans preavis|sans indemnite|unilateralement)"
        r"|(a tout moment|sans preavis|unilateralement)[^.]{0,120}?resili",
        plain,
    ):
        out.append(
            _risk(
                "resiliation_unilaterale",
                "eleve",
                "defavorable",
                "Résiliation sans préavis ou unilatérale",
                "Une partie peut mettre fin au contrat à tout moment ou sans préavis : forte insécurité.",
                "Vérifier quelle partie bénéficie de cette faculté et négocier un préavis raisonnable.",
                text,
                pages,
                m.start(),
                m.end(),
            )
        )
        break

    # Responsabilité
    if m := re.search(r"responsabilite\s+illimitee", plain):
        out.append(
            _risk(
                "responsabilite_illimitee",
                "eleve",
                "defavorable",
                "Responsabilité illimitée",
                "Une responsabilité sans plafond expose à des montants non maîtrisés.",
                "Faire vérifier l'étendue de la responsabilité et prévoir un plafond.",
                text,
                pages,
                m.start(),
                m.end(),
            )
        )
    elif m := re.search(
        r"exclut toute responsabilite|ne saurait etre tenue? (pour )?responsable|decline toute "
        r"responsabilite|aucune responsabilite",
        plain,
    ):
        out.append(
            _risk(
                "exclusion_responsabilite",
                "modere",
                "defavorable",
                "Exclusion de responsabilité",
                "Une partie écarte sa responsabilité : l'autre supporte les risques correspondants.",
                "Vérifier le périmètre de l'exclusion (faute lourde, dommages directs…).",
                text,
                pages,
                m.start(),
                m.end(),
            )
        )

    # Pénalités
    if m := re.search(r"penalit[^.]{0,160}?(sans plafond|illimit)", plain):
        out.append(
            _risk(
                "penalites_sans_plafond",
                "eleve",
                "penalites",
                "Pénalités sans plafond",
                "Les pénalités ne sont pas plafonnées : leur montant peut devenir disproportionné.",
                "Prévoir un plafond (par exemple un pourcentage du montant du contrat).",
                text,
                pages,
                m.start(),
                m.end(),
            )
        )
    elif m := re.search(r"penalit[^.]{0,160}?(\d{2,3})\s*%", plain):
        if int(m.group(1)) >= 10:
            out.append(
                _risk(
                    "penalites_elevees",
                    "modere",
                    "penalites",
                    f"Pénalités de {m.group(1)} %",
                    "Le taux de pénalité est élevé par rapport aux usages courants.",
                    "Vérifier l'assiette, la fréquence et le plafond des pénalités.",
                    text,
                    pages,
                    m.start(),
                    m.end(),
                )
            )
    elif m := re.search(r"penalit[^.]{0,120}?par jour de retard", plain):
        out.append(
            _risk(
                "penalites_journalieres",
                "modere",
                "penalites",
                "Pénalités journalières",
                "Des pénalités s'appliquent par jour de retard : elles peuvent s'accumuler vite.",
                "Vérifier le taux journalier et l'existence d'un plafond.",
                text,
                pages,
                m.start(),
                m.end(),
            )
        )
    if "penalites" not in present and "paiement" in present and category in COMMERCIAL:
        out.append(
            _risk(
                "penalites_absentes",
                "faible",
                "absence",
                "Pas de pénalités de retard",
                "Aucune pénalité ni intérêt de retard n'est prévu en cas de retard de paiement ou d'exécution.",
                "Vérifier si des pénalités de retard doivent être précisées.",
            )
        )

    # Clauses inhabituelles
    if m := re.search(r"non[- ]concurrence|exclusivite", plain):
        out.append(
            _risk(
                "exclusivite",
                "modere",
                "inhabituel",
                "Exclusivité ou non-concurrence",
                "Le contrat limite la liberté d'une partie de travailler avec d'autres.",
                "Vérifier la durée, le territoire et la contrepartie de cette restriction.",
                text,
                pages,
                m.start(),
                m.end(),
            )
        )

    # Formulations ambiguës (regroupées)
    hits = [m for rx in AMBIGUOUS for m in re.finditer(rx, plain)]
    if hits:
        hits.sort(key=lambda m: m.start())
        words = sorted({text[m.start() : m.end()].strip() for m in hits})
        out.append(
            _risk(
                "ambiguite",
                "faible",
                "ambigu",
                "Formulations imprécises",
                f"{len(hits)} expression(s) imprécise(s) : « {' », « '.join(words[:4])} ». Leur portée peut "
                "prêter à interprétation.",
                "Préciser les délais, montants ou règles visés.",
                text,
                pages,
                hits[0].start(),
                hits[0].end(),
            )
        )

    # Clauses essentielles absentes
    for key in ESSENTIAL.get(category, DEFAULT_ESSENTIAL):
        if key not in present:
            out.append(
                _risk(
                    f"absence_{key}",
                    "modere",
                    "absence",
                    f"Clause absente : {CLAUSE_LABELS[key].lower()}",
                    f"Aucun passage du contrat ne traite {ESSENTIAL_HELP[key]}.",
                    "Vérifier le document original (pages illisibles, annexe) et compléter si besoin.",
                )
            )

    # Contradictions
    for key, label in (
        ("reference", "la référence"),
        ("signature_date", "la date de signature"),
        ("start_date", "la date de début"),
        ("end_date", "la date de fin"),
        ("amount", "le montant"),
    ):
        ev = ident.get(key) or {}
        if (ev.get("note") or "").startswith("Contradiction"):
            out.append(
                _risk(
                    f"contradiction_{key}",
                    "eleve",
                    "contradiction",
                    f"Contradiction sur {label}",
                    ev["note"],
                    "Comparer avec le document original et corriger la valeur dans Validation.",
                    text,
                    pages,
                    ev.get("offset"),
                    ev.get("offset"),
                )
            )
    start, end = parse_date(ident["start_date"].get("value")), parse_date(ident["end_date"].get("value"))
    if start and end and end < start:
        out.append(
            _risk(
                "dates_incoherentes",
                "eleve",
                "contradiction",
                "Date de fin antérieure au début",
                f"Le contrat finit le {end:%d/%m/%Y}, avant de commencer le {start:%d/%m/%Y}.",
                "Vérifier les dates sur le document original.",
            )
        )
    elif start and end and ident.get("duration_months"):
        months = (end.year - start.year) * 12 + end.month - start.month + (1 if end.day >= start.day - 1 else 0)
        if abs(months - ident["duration_months"]) > 1:
            out.append(
                _risk(
                    "duree_incoherente",
                    "modere",
                    "contradiction",
                    "Durée et dates incohérentes",
                    f"Durée annoncée : {ident['duration']['value']} ; dates : {start:%d/%m/%Y} → {end:%d/%m/%Y}"
                    f" (environ {months} mois).",
                    "Vérifier quelle durée s'applique.",
                )
            )

    # Parties et signatures
    if len(ident["parties"]) < 2:
        out.append(
            _risk(
                "parties_incompletes",
                "eleve",
                "identification",
                "Parties mal identifiées",
                f"{len(ident['parties'])} partie(s) identifiée(s) : un contrat en engage au moins deux.",
                "Vérifier l'identité complète des parties (raison sociale, représentant).",
            )
        )
    if not re.search(r"\bsignatures?\b|lu et approuve|\bsigne\b", plain):
        out.append(
            _risk(
                "signatures_absentes",
                "modere",
                "identification",
                "Aucune zone de signature",
                "Le texte lu ne contient ni signatures ni mention « lu et approuvé ».",
                "Vérifier que la version signée a bien été importée.",
            )
        )

    # Obligations déséquilibrées
    obl = sorted(clauses["obligations"], key=lambda o: -o["count"])
    if len(obl) >= 2 and obl[0]["count"] >= 3 and obl[0]["count"] >= 3 * obl[-1]["count"]:
        out.append(
            _risk(
                "desequilibre",
                "modere",
                "desequilibre",
                "Obligations déséquilibrées",
                f"{obl[0]['party']} : {obl[0]['count']} engagements, {obl[-1]['party']} : {obl[-1]['count']}.",
                "Vérifier que les engagements de chaque partie sont équilibrés.",
            )
        )
    return sorted(out, key=lambda r: -LEVELS[r["level"]])


def overall(risks: list[dict]) -> str:
    return max((r["level"] for r in risks), key=lambda x: LEVELS[x], default="faible")
