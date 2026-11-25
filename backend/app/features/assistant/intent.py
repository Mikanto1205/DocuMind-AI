"""Analyse d'une question : intention, filtres et méthode de recherche — règles explicites, sans LLM.

Intentions :
- « calcul »      : total, nombre, moyenne, minimum, maximum (requêtes paramétrées, calcul côté serveur) ;
- « recherche »   : trouver / lister des documents (référence exacte, filtres type / période / fournisseur…) ;
- « extraction »  : une valeur précise d'un document (montant TTC, échéance, IBAN…) lue dans les données extraites ;
- « comparaison » : plusieurs documents ou fournisseurs mis côte à côte ;
- « resume »      : résumé ou explication d'un document ;
- « information » : question sur le contenu (conditions, délais, clauses…) → passages retrouvés puis réponse.

Chaque décision est notée dans `explain`, affiché à l'utilisateur (« Comment j'ai trouvé »)."""

import calendar
import dataclasses
import datetime as dt
import re
import unicodedata

DOC_TYPES = [
    ("bon_commande", r"\bbons? de commandes?\b|\bbc\b"),
    ("bon_livraison", r"\bbons? de livraison\b|\bbl\b"),
    ("facture", r"\bfactures?\b"),
    ("contrat", r"\bcontrats?\b"),
    ("cv", r"\bcv\b|\bcurriculum\b|\bcandidats?\b"),
    ("recu", r"\brecus?\b"),
    ("releve_bancaire", r"\breleves?( bancaires?| de compte)?\b"),
    ("formulaire", r"\bformulaires?\b"),
]
TYPE_LABELS = {
    "facture": "factures", "bon_commande": "bons de commande", "bon_livraison": "bons de livraison",
    "contrat": "contrats", "cv": "CV", "recu": "reçus", "releve_bancaire": "relevés bancaires",
    "formulaire": "formulaires",
}  # fmt: skip
MONTHS = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "aout": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12,
}  # fmt: skip
FIELD_TARGETS = [
    (r"montant (total )?ttc|total ttc|toutes taxes", ["montant_ttc"]),
    (r"montant ht|hors taxes?|\bht\b", ["montant_ht"]),
    (r"\btva\b|taxe", ["tva"]),
    (r"date (d.)?echeance|\becheance\b|date limite de (paiement|reglement)", ["echeance"]),
    (r"date (d.)?emission|date de (la )?facture|emise le", ["date_emission", "date"]),
    (r"numero de (la )?facture|n° de facture|reference de (la )?facture", ["numero_facture"]),
    (r"numero de (la )?commande|reference de (la )?commande", ["numero_commande"]),
    (r"numero de (la )?livraison|numero du bon", ["numero_livraison"]),
    (r"numero de compte|\biban\b|\brib\b|compte bancaire|coordonnees bancaires", ["iban", "numero_compte", "rib"]),
    (r"\btitulaire\b", ["titulaire"]),
    (r"\bbanque\b", ["banque"]),
    (r"solde (final|de cloture|actuel)|nouveau solde", ["solde_final"]),
    (r"solde (initial|d.ouverture|precedent)|ancien solde", ["solde_initial"]),
    (r"\bdevise\b|\bmonnaie\b", ["devise"]),
    (r"\bfournisseur\b|\bemetteur\b", ["fournisseur"]),
    (r"adresse (e-?mail|electronique)|\be-?mail\b|courriel", ["email"]),
    (r"\btelephone\b|\btel\b", ["telephone"]),
    (r"date de debut", ["date_debut"]),
    (r"date de fin", ["date_fin"]),
    (r"\bparties\b", ["parties"]),
    (r"\bobjet\b", ["objet"]),
    (r"\bcompetences\b", ["competences"]),
    (r"\bmontant\b", ["montant_ttc", "montant"]),
]
BASIS_LABELS = {
    "emission": "date d'émission",
    "echeance": "date d'échéance",
    "traitement": "date de traitement",
    "paiement": "date de paiement",
    "signature": "date de signature",
}
STOP = set(
    "le la les l de des du d un une et ou en au aux a ce ces cet cette que qu qui quel quelle quels quelles est sont "  # noqa: SIM905 - liste longue, plus lisible en une chaîne
    "pour par sur dans avec sans combien total somme montant ont fait faire donne moi tous toutes tout il elle ils "
    "elles y se sa son ses leur leurs nos notre votre vos mon ma mes je tu nous vous on ne pas plus moins tres "
    "trouve trouver affiche afficher liste lister montre montrer recherche rechercher cherche chercher document "
    "documents fichier fichiers concernant contenant contient mentionne mentionnes mentionnees indique indiques "
    "prevu prevue prevues prevus quoi comment dont ici la-dedans avoir etre ete etait expression reference "
    "references emis emise emises emission traite traitee traites traitees recue recues signe signes signee "
    "signees impaye impayee impayees payee payees reglee reglees semaine mois mois-ci annee trimestre aujourd "
    "hier dernier derniere passe passee avons-nous avons ont existe existent entre numero cours".split()
)  # fmt: skip
REFERENCE = re.compile(r"(?<![\w/])(?=[\w./-]*\d)(?=[\w./-]*[A-Za-z])[A-Za-z0-9][\w./-]{2,}[A-Za-z0-9](?![\w/])")
NUMBERED = re.compile(r"(?:n°|no\.?|numero|ref(?:erence)?)\s*:?\s*([A-Za-z0-9][\w./-]{2,})", re.I)
QUOTED = re.compile(r"[«\"“]\s*([^»\"”]{3,120}?)\s*[»\"”]")
DATE = r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})"


@dataclasses.dataclass
class Period:
    start: dt.date
    end: dt.date
    label: str


@dataclasses.dataclass
class Plan:
    intent: str
    doc_types: list[str]
    references: list[str]
    phrases: list[str]
    keywords: list[str]
    supplier: str | None = None
    period: Period | None = None
    date_basis: str | None = None
    payment: str | None = None
    metric: str | None = None
    amount_field: str = "montant_ttc"
    fields: list[str] = dataclasses.field(default_factory=list)
    deictic: bool = False
    explain: list[str] = dataclasses.field(default_factory=list)

    def out(self) -> dict:
        d = dataclasses.asdict(self)
        if self.period:
            d["period"] = {"start": self.period.start.isoformat(), "end": self.period.end.isoformat(),
                           "label": self.period.label}  # fmt: skip
        return d


def norm(text: str) -> str:
    """Minuscules sans accents (comparaisons et règles) ; apostrophes typographiques unifiées."""
    s = unicodedata.normalize("NFKD", text.replace("’", "'")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def _month_range(year: int, month: int) -> tuple[dt.date, dt.date]:
    return dt.date(year, month, 1), dt.date(year, month, calendar.monthrange(year, month)[1])


def parse_period(t: str, today: dt.date | None = None) -> Period | None:
    """Période exprimée dans la question normalisée (bornes incluses)."""
    today = today or dt.date.today()
    if m := re.search(r"(?:entre le|du) " + DATE + r" (?:et le|au) " + DATE, t):
        a, b = dt.date(int(m[3]), int(m[2]), int(m[1])), dt.date(int(m[6]), int(m[5]), int(m[4]))
        return Period(min(a, b), max(a, b), f"du {a:%d/%m/%Y} au {b:%d/%m/%Y}")
    if m := re.search(r"depuis le " + DATE, t):
        a = dt.date(int(m[3]), int(m[2]), int(m[1]))
        return Period(a, today, f"depuis le {a:%d/%m/%Y}")
    if "aujourd'hui" in t or "aujourdhui" in t:
        return Period(today, today, "aujourd'hui")
    if re.search(r"\bhier\b", t):
        y = today - dt.timedelta(days=1)
        return Period(y, y, "hier")
    if re.search(r"semaine (derniere|precedente|passee)", t):
        start = today - dt.timedelta(days=today.weekday() + 7)
        return Period(start, start + dt.timedelta(days=6), "la semaine dernière")
    if re.search(r"(cette|la) semaine|semaine en cours", t):
        return Period(today - dt.timedelta(days=today.weekday()), today, "cette semaine")
    if re.search(r"mois (dernier|precedent|passe)", t):
        first = today.replace(day=1) - dt.timedelta(days=1)
        a, b = _month_range(first.year, first.month)
        return Period(a, b, "le mois dernier")
    if re.search(r"trimestre (dernier|precedent|passe)", t):
        q = (today.month - 1) // 3
        year, q = (today.year, q - 1) if q else (today.year - 1, 3)
        a = dt.date(year, 3 * q + 1, 1)
        return Period(a, _month_range(year, 3 * q + 3)[1], "le trimestre dernier")
    if re.search(r"(ce|du) trimestre|trimestre en cours", t):
        return Period(dt.date(today.year, 3 * ((today.month - 1) // 3) + 1, 1), today, "ce trimestre")
    if re.search(r"annee (derniere|precedente|passee)|l'an (dernier|passe)", t):
        return Period(dt.date(today.year - 1, 1, 1), dt.date(today.year - 1, 12, 31), "l'année dernière")
    names = "|".join(MONTHS)
    m = re.search(rf"\b({names})(?: (\d{{4}}))?\b", t)
    # « mai » n'est un mois qu'en contexte de date (« en mai », « mai 2026 »)
    if m and (m[1] != "mai" or m[2] or re.search(r"\b(en|de|du|d') mai\b", t)):
        year = int(m[2]) if m[2] else today.year
        a, b = _month_range(year, MONTHS[m[1]])
        return Period(a, b, f"{m[1]} {year}")
    if re.search(r"(ce|du|le) mois|mois(-| )ci|mois en cours", t):
        return Period(today.replace(day=1), today, "ce mois")
    if re.search(r"(cette|l') ?annee|annee en cours", t):
        return Period(dt.date(today.year, 1, 1), today, "cette année")
    if m := re.search(r"\b(?:en|annee|depuis) (20\d{2})\b", t):
        y = int(m[1])
        return Period(dt.date(y, 1, 1), dt.date(y, 12, 31), f"en {y}")
    return None


def _references(question: str) -> list[str]:
    refs = [m.group(1) for m in NUMBERED.finditer(question)]
    for m in REFERENCE.finditer(question):
        token = m.group(0)
        if re.fullmatch(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}", token):
            continue  # date
        if not any(token in r or r in token for r in refs):
            refs.append(token)
    return refs[:5]


def match_supplier(t: str, suppliers: list[str]) -> str | None:
    """Fournisseur cité : le nom connu le plus long présent dans la question (comparaison sans accents)."""
    found = [s for s in suppliers if len(norm(s)) >= 3 and re.search(rf"(?<!\w){re.escape(norm(s))}(?!\w)", t)]
    return max(found, key=len) if found else None


def classify(question: str, suppliers: list[str] | None = None, today: dt.date | None = None) -> Plan:
    t = norm(question)
    explain: list[str] = []
    doc_types = [k for k, rx in DOC_TYPES if re.search(rx, t)]
    if "bon_commande" in doc_types or "bon_livraison" in doc_types:
        doc_types = [d for d in doc_types if d != "facture" or re.search(r"\bfactures?\b", t.replace("bon", ""))]
    references = _references(question)
    phrases = [p.strip() for p in QUOTED.findall(question)]
    supplier = match_supplier(t, suppliers or [])
    if not supplier and (m := re.search(r"fournisseurs? ([a-z0-9][\w&.-]*(?: [a-z0-9][\w&.-]*){0,3})", t)):
        cand = m[1].split(" ")
        stop = {"et", "de", "du", "en", "pour", "a", "qui", "proposent", "les", "le", "la", "ce", "cette", "dont"}
        words = []
        for w in cand:
            if w in stop:
                break
            words.append(w)
        if words and words[0] not in ("proposent", "qui"):
            supplier = " ".join(words)
    period = parse_period(t, today)
    deictic = bool(re.search(r"\b(ce|cet|cette|ces) (document|facture|contrat|cv|bon|recu|releve|dossier|fichier)s?\b"
                             r"|\b(sa|son|ses|leur)\b", t))  # fmt: skip

    payment = None
    if not doc_types or "facture" in doc_types:
        if re.search(r"\bimpayees?\b|non (payee|reglee)s?|pas (encore )?(ete )?(payee|reglee)s?|reste a payer"
                     r"|en attente de (paiement|reglement)", t):  # fmt: skip
            payment = "impaye"
        elif re.search(r"\b(en retard|echues?|depassees?)\b", t) and ("facture" in doc_types or "paie" in t):
            payment = "en_retard"
        elif re.search(r"partiellement (payee|reglee)s?|paiement partiel", t):
            payment = "partiel"
        elif re.search(r"(?<!non )\b(payees?|reglees?)\b", t):
            payment = "paye"
        if payment and "facture" not in doc_types:
            doc_types = ["facture"]

    if re.search(r"\becheances?\b|echues?|arrivent a (echeance|terme)", t) and period:
        basis = "echeance"
    elif re.search(r"\bemi(s|ses|se)\b|\bemission\b|datees? (du|de)", t):
        basis = "emission"
    elif re.search(r"\b(traite|traitee|traites|traitees|recues?|importee?s?|ajoutee?s?|scannee?s?|deposee?s?)\b", t):
        basis = "traitement"
    elif re.search(r"\b(signes?|signees?|signature)\b", t):
        basis = "signature"
    elif payment == "paye" and period:
        basis = "paiement"
    else:
        basis = None

    metric = None
    if re.search(r"\bmoyenne\b|\bmoyens?\b", t):
        metric = "avg"
    elif re.search(r"plus (eleve|gros|important|cher)e?s?\b|\bmaximum\b|\bmax\b", t):
        metric = "max"
    elif re.search(r"plus (faible|petit|bas)e?s?\b|\bminimum\b|\bmin\b", t):
        metric = "min"
    elif re.search(r"\bcombien\b|\bnombre de\b", t) and not re.search(
        r"combien (vaut|coute|fait|represente|de temps|de jours|de mois|d'annees|de semaines)|combien d'argent", t
    ):
        metric = "count"
    if re.search(r"montant total|\btotal\b|\bsomme\b|\bcumul|combien (vaut|coute|fait|represente)", t):
        metric = "sum" if metric in (None, "count") or "montant total" in t else metric
    if re.search(r"\bht\b|hors taxe", t):
        amount_field = "montant_ht"
    elif re.search(r"\btva\b", t) and "ttc" not in t:
        amount_field = "tva"
    else:
        amount_field = "montant" if doc_types == ["contrat"] else "montant_ttc"
    fields = []
    for rx, names in FIELD_TARGETS:
        if re.search(rx, t) and not set(names) & set(fields):
            fields += names

    plural = bool(
        re.search(r"\b(les|des|toutes|tous|ces)\b.*\b(factures|documents|contrats|bons|recus|releves|cv)\b", t)
    )
    summary = (
        r"\bresum|\bsynthese|\bexplique|points (importants|cles)|principales informations|de quoi (parle|traite)"
        r"|que contient|contenu (de|du)"
    )
    if re.search(summary, t):
        intent = "resume"
    elif re.search(
        r"\bcompar|\bdifferences?\b|\bversus\b|\bvs\b|les plus (longs?|courts?|eleve|faible)|\bclassement\b", t
    ):
        intent = "comparaison"
    elif (
        metric
        and (doc_types or payment or period or re.search(r"montant|facture|document", t))
        and (plural or metric in ("count", "avg") or not deictic)
        and not (fields and deictic and metric == "sum" and not plural)
    ):
        intent = "calcul"
    elif re.search(r"^(quel(le)?s?|les) (documents|factures|contrats|bons|recus|releves|cv|fichiers)\b", t):
        intent = "recherche"  # « Quels documents mentionnent… » : une liste de documents, pas une valeur
    elif (
        fields
        and (deictic or references or not plural)
        and re.search(r"^(quel|quelle|quels|quelles|donne|indique|c'est quoi|a combien)|\bquel(le)?s? (est|sont)\b", t)
    ):
        intent = "extraction"
    elif (
        re.search(r"^(trouve|affiche|liste|montre|recherche|cherche|donne|retrouve|ou est|existe)", t)
        or (references and not re.search(r"\b(que|quoi|comment|pourquoi)\b", t))
        or re.search(r"^quel(le)?s? (sont|est) les? (factures|documents|contrats|bons|recus|releves|cv)\b", t)
    ):
        intent = "recherche"
    else:
        intent = "information"

    if intent == "calcul" and not doc_types:
        doc_types = ["facture"]
    if intent == "calcul" and basis is None and period:
        basis = "emission" if doc_types == ["facture"] else "traitement"

    # Mots de contenu : on retire ce qui est déjà devenu un filtre (types, références, expressions, période…)
    rest = t
    for _, rx in DOC_TYPES:
        rest = re.sub(rx, " ", rest)
    for r in references + phrases:
        rest = rest.replace(norm(r), " ")
    rest = re.sub(r"\b[a-z]+'", " ", rest)  # élisions : l'expression → expression
    keywords = []
    for w in re.findall(r"[a-z0-9][a-z0-9-]{2,}", rest):
        w = w.strip("'-")
        if w in STOP or w in MONTHS or re.fullmatch(r"\d+", w) or any(re.search(rx, w) for _, rx in DOC_TYPES):
            continue
        if supplier and w in norm(supplier).split():
            continue
        if w not in keywords:
            keywords.append(w)

    labels = {"calcul": "calcul sur les données", "recherche": "recherche de documents", "extraction":
              "lecture d'une valeur extraite", "comparaison": "comparaison", "resume": "résumé",
              "information": "recherche d'information dans le contenu"}  # fmt: skip
    explain.append(f"Type de question : {labels[intent]}.")
    if doc_types:
        explain.append("Documents visés : " + ", ".join(TYPE_LABELS.get(d, d) for d in doc_types) + ".")
    if references:
        explain.append("Référence exacte recherchée : " + ", ".join(references) + ".")
    if phrases:
        explain.append("Expression exacte : " + ", ".join(f"« {p} »" for p in phrases) + ".")
    if supplier:
        explain.append(f"Fournisseur : {supplier}.")
    if period:
        basis_txt = BASIS_LABELS.get(basis or "", "date du document")
        explain.append(f"Période : {period.label} ({basis_txt}).")
    if payment:
        explain.append("Statut de paiement : " + {"impaye": "impayées", "paye": "payées", "en_retard": "en retard",
                                                  "partiel": "partiellement payées"}[payment] + ".")  # fmt: skip
    return Plan(intent=intent, doc_types=doc_types, references=references, phrases=phrases, keywords=keywords[:8],
                supplier=supplier, period=period, date_basis=basis, payment=payment, metric=metric,
                amount_field=amount_field, fields=fields, deictic=deictic, explain=explain)  # fmt: skip


def merge_follow_up(plan: Plan, previous: Plan) -> Plan:
    """Question de suivi courte (« et le mois dernier ? ») : le sujet vient de la question précédente,
    ce que précise la nouvelle question l'emporte."""
    if plan.intent == "information" and previous.intent in ("calcul", "recherche"):
        plan.intent = previous.intent
    plan.doc_types = plan.doc_types or previous.doc_types
    plan.supplier = plan.supplier or previous.supplier
    plan.payment = plan.payment or previous.payment
    plan.metric = plan.metric or previous.metric
    plan.date_basis = plan.date_basis or previous.date_basis
    if plan.amount_field == "montant_ttc":
        plan.amount_field = previous.amount_field
    plan.fields = plan.fields or previous.fields
    plan.explain.insert(0, "Question de suivi : sujet repris de la question précédente.")
    return plan
