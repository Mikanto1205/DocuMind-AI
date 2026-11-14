"""Extraction sans IA : dates, titre, structure, informations générales et champs par expressions
régulières (repli quand Groq est indisponible, complément de la réponse de l'IA)."""

import re

from app.features.extraction import doctypes
from app.features.extraction.classification import DOC_NOUNS, KEY_VALUE, TITLE, _guess_type, field_name, title_type
from app.features.extraction.cv import parse_cv
from app.features.extraction.forms import INSTRUCTIONS, form_fields
from app.features.rules.service import TEXT_DATE, parse_date

URL = re.compile(r"\b(?:https?://|www\.)[^\s\]\)>,;]+", re.I)
EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
NUM_DATE = re.compile(r"\b\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}\b")
FR_MONTHS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]


def find_date(text: str) -> str | None:
    """Première date du texte, en chiffres (03/11/2017) ou en lettres (« 3 novembre 2017 »), au format ISO."""
    hits = []
    if (m := NUM_DATE.search(text)) and (d := parse_date(m.group())):
        hits.append((m.start(), d))
    for m in TEXT_DATE.finditer(text):
        if d := parse_date(m.group()):
            hits.append((m.start(), d))
            break
    return min(hits)[1].isoformat() if hits else None


def heading(text: str) -> str | None:
    """Titre d'un document rédigé : premier intitulé court en tête de page (« Déterminants »), en sautant
    l'en-tête technique (liens, dates, numéros de page) et la ligne qui donne le type (« Enoncés »)."""
    for line in [ln.strip() for ln in text.splitlines() if ln.strip()][:15]:
        words = field_name(line).split("_")
        letters = len(re.findall(r"[^\W\d_]", line))
        if (
            4 <= len(line) <= 80
            and line[0].isupper()
            and letters >= 0.7 * len(line.replace(" ", ""))
            and not URL.search(line)
            and not EMAIL.search(line)
            and words[0] not in DOC_NOUNS
            and not line.endswith((".", ":", ","))
            and not KEY_VALUE.match(line)
        ):
            return line
    return None


NUMBERED = re.compile(r"^(exercice|question|article|chapitre|partie|section|probl[eè]me)\s+(\d+)\b", re.I)


def structure(text: str) -> tuple[list[str], dict[str, int]]:
    """Intitulés de sections (ligne courte juste avant « Exercice 1 », « Chapitre 2 »…) et nombre d'éléments
    numérotés par sorte : (["Groupe symétrique", …], {"exercice": 18})."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    sections: list[str] = []
    numbers: dict[str, set[str]] = {}
    for i, line in enumerate(lines):
        if m := NUMBERED.match(line):
            kind = field_name(m.group(1))
            numbers.setdefault(kind, set()).add(m.group(2))
            prev = lines[i - 1] if i else ""
            words = field_name(prev).split("_")
            if (
                4 <= len(prev) <= 70
                and prev[0].isupper()
                and len(words) <= 8
                and words[0] not in INSTRUCTIONS
                and not NUMBERED.match(prev)
                and not re.search(r"[()\[\]=≥≤∈◦→:;.?!]|\d", prev)
                and prev not in sections
            ):
                sections.append(prev)
    return sections, {k: len(v) for k, v in numbers.items()}


def general_info(text: str) -> dict:
    """Informations de tout document, même rédigé sans « Libellé : valeur » (cours, lettre, rapport…)."""
    out: dict = {}
    title = heading(text)
    if title:
        out["titre"] = {"value": title[:120], "confidence": 0.7}
    sections, counts = structure(text)
    sections = [s for s in sections if s != title]
    if sections:
        out["sujet"] = {"value": ", ".join(sections[:6])[:300], "confidence": 0.7}
    for kind, n in counts.items():
        if n >= 2:
            out[f"nombre_{kind}s"] = {"value": str(n), "confidence": 0.9, "derived": True}  # compté, pas lu
    if m := URL.search(text):
        out["source"] = {"value": m.group().rstrip(".")[:120], "confidence": 0.8}
    if m := EMAIL.search(text):
        out["email"] = {"value": m.group(), "confidence": 0.8}
    if m := re.search(r"(?:t[ée]l[ée]?phone|t[ée]l\.?|phone|mobile)\s*[:\-]?\s*(\+?\d[\d .\-]{6,}\d)", text, re.I):
        out["telephone"] = {"value": m.group(1), "confidence": 0.7}
    if d := find_date(text):
        out["date"] = {"value": d, "confidence": 0.6}
    return out


SUPPLIER_LABEL = re.compile(
    r"^[ \t]*(?:fournisseur|vendeur|[ée]metteur|soci[ée]t[ée]|supplier|vendor)[ \t]*[:\-][ \t]*(\S[^\n]*)$", re.I | re.M
)
ADDRESS = re.compile(r"^\d|\b(?:rue|avenue|av\.|boulevard|bd|lot|bp|cedex|impasse|route)\b", re.I)
MIN_SUPPLIER_LETTERS = 3
MAX_SUPPLIER_DIGITS = 0.3


def supplier_name(text: str) -> tuple[str, float] | None:
    """(fournisseur, confiance) : la valeur d'un libellé « Fournisseur : … », sinon la première ligne qui peut être
    un nom de société, jamais une date, une adresse, un contact, un intitulé ou une ligne « Libellé : valeur »."""
    if m := SUPPLIER_LABEL.search(text):
        return m.group(1).strip(), 0.6
    for line in (ln.strip() for ln in text.splitlines()):
        name = re.sub(r"^[^\w]+", "", line)  # symbole parasite de l'OCR devant un logo : « $ Le Petit Café »
        letters = len(re.findall(r"[^\W\d_]", name))
        digits = sum(c.isdigit() for c in name)
        if (
            letters >= MIN_SUPPLIER_LETTERS
            and digits <= MAX_SUPPLIER_DIGITS * len(name)
            and not ADDRESS.search(name)
            and not (TITLE.search(name) or KEY_VALUE.match(name))
            and not (URL.search(name) or EMAIL.search(name))
        ):
            return name, 0.4
    return None


NAME_LINE = re.compile(r"^[^\W\d_][^\W\d_'’\-]*(?:[ '’\-][^\W\d_]+){1,3}$")
NOT_A_NAME = frozenset(
    {
        "assistant",
        "assistante",
        "centres",
        "competences",
        "contact",
        "curriculum",
        "experience",
        "experiences",
        "formation",
        "gestion",
        "informations",
        "langues",
        "profil",
        "projets",
    }
)


def person_name(text: str) -> str | None:
    """Nom sur un CV : une ligne de 2 à 4 mots capitalisés, de préférence celle que confirme l'adresse e-mail
    (« Julie Martin » et julie.martin@…), car la colonne de contact peut être lue avant le nom."""
    candidates = []
    for line in (ln.strip() for ln in text.splitlines()):
        words = field_name(line).split("_")
        capitalized = all(w[0].isupper() for w in re.split(r"[ '’\-]", line) if len(w) > 2)
        if NAME_LINE.match(line) and capitalized and not set(words) & NOT_A_NAME:
            candidates.append((line, words))
    if m := EMAIL.search(text):
        local = field_name(m.group().split("@")[0])
        for line, words in candidates:
            if all(w in local for w in words):
                return line
    return candidates[0][0] if candidates else None


def heuristic_extract(text: str) -> dict:
    """Plan B sans IA (ou complément) : détection par expressions régulières."""
    doc_type = _guess_type(text)
    fields: dict = {}
    structured: dict | None = None  # données détaillées (listes d'expériences…), quand le type en a
    amount = r"(\d[\d \t.,\u00a0\u202f]*\d)"
    ref = r"\s*(?:n[°o]|num[eé]ro|no\.?|#)?\s*[:\-]?\s*([A-Z0-9][\w\-/]*\d[\w\-/]*)"
    date = r"(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4})"
    qty = r"(?:quantit[ée]|qt[ée]|qty|quantity)\s*[:\-]?\s*(\d+(?:[.,]\d+)?)"
    unit = r"(?:prix\s+unitaire|\bP\.?U\.?|unit\s+price)\s*(?:HT)?\s*[:\-]?\s*" + amount

    def iso(v: str) -> str:
        d = parse_date(v)
        return d.isoformat() if d else v

    def grab(name: str, pattern: str, conf: float = 0.6, flags: int = re.I, fn=lambda v: v):
        m = re.search(pattern, text, flags)
        if m:
            fields[name] = {"value": fn(m.group(1).strip()), "confidence": conf}

    # Fournisseur uniquement pour les factures/commandes/livraisons
    if doc_type in ("facture", "bon_commande", "bon_livraison") and (supplier := supplier_name(text)):
        fields["fournisseur"] = {"value": supplier[0][:120], "confidence": supplier[1]}

    if doc_type == "facture":
        grab("numero_facture", r"(?:facture|invoice)" + ref)
        grab("montant_ht", r"HT\s*[:\-]?\s*" + amount)
        grab("tva", r"TVA(?:\s*\(?\d+\s*%\)?)?\s*[:\-]?\s*" + amount)
        grab("montant_ttc", r"TTC\s*[:\-]?\s*" + amount)
        grab("echeance", r"(?:[ée]ch[ée]ance|due\s+date)\s*[:\-]?\s*" + date, fn=iso)
        grab("numero_commande", r"(?:bon\s+de\s+commande|purchase\s+order|commande)" + ref)
        grab("iban", r"\b([A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,4})?)", flags=0)
        grab("date_emission", date, fn=iso)
        grab("quantite", qty)
        grab("prix_unitaire", unit)
    elif doc_type == "bon_commande":
        grab("numero_commande", r"(?:bon\s+de\s+commande|purchase\s+order|commande)" + ref)
        grab("montant_ttc", r"TTC\s*[:\-]?\s*" + amount)
        grab("date", date, fn=iso)
        grab("quantite", qty)
        grab("prix_unitaire", unit)
    elif doc_type == "bon_livraison":
        grab("numero_livraison", r"(?:livraison|delivery)" + ref)
        grab("numero_commande", r"(?:bon\s+de\s+commande|purchase\s+order|commande)" + ref)
        grab("date", date, fn=iso)
        grab("quantite", qty)
    elif doc_type == "recu":
        grab("montant_ttc", r"(?:TTC|total)\s*[:\-]?\s*" + amount)
        if "montant_ttc" not in fields:  # sinon : le montant suivi d'une devise qui revient le plus souvent
            amounts = re.findall(r"(\d[\d   .,]*\d)\s*(?:€|eur\b|euros?\b|ar\b|mga\b|\$|usd\b)", text, re.I)
            if amounts:
                fields["montant_ttc"] = {"value": max(set(amounts), key=amounts.count).strip(), "confidence": 0.6}
        grab("date", date, fn=iso)
    elif doc_type == "cv":
        # CV organisé en sections : lecture complète et structurée (extraction/cv.py)
        if parsed := parse_cv(text):
            structured = parsed["structure"]
            fields.update(parsed["fields"])
        else:  # CV sans titres de section : repli sur les informations sûres
            if name := person_name(text):
                fields["nom"] = {"value": name[:120], "confidence": 0.6}
            grab("email", r"([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", conf=0.8, flags=0)

    elif doc_type == "contrat":
        # 1. Objet du contrat
        grab("objet", r"(?:objet|object|mission)\s*[:\-]?\s*([^\n]+)", conf=0.7)

        # 2. Les parties (souvent "Entre X et Y" ou "Entre les soussignés")
        grab("parties", r"(?:entre|between)\s+([^\n]+(?:et|and)[^\n]+)", conf=0.6)

        # 3. Dates (recherche large de dates au format JJ/MM/AAAA)
        dates = re.findall(date, text)
        if len(dates) >= 2:
            # On suppose que la première date est le début, la seconde la fin
            fields["date_debut"] = {"value": iso(dates[0]), "confidence": 0.5}
            fields["date_fin"] = {"value": iso(dates[1]), "confidence": 0.5}
        elif len(dates) == 1:
            fields["date_debut"] = {"value": iso(dates[0]), "confidence": 0.5}

        # 4. Montant (recherche d'un montant global)
        grab(
            "montant", r"(?:montant|amount|prix|r[ée]mun[ée]ration)\s*(?:total|global)?\s*[:\-]?\s*" + amount, conf=0.6
        )

    fields.update(doctypes.heuristic(doc_type, text))  # relevé bancaire, formulaire
    # Document lu par sections : les « Libellé : valeur » sont déjà rangés dans leur section (le « Tél. » d'une
    # entreprise citée ne doit pas devenir un champ téléphone de plus)
    form = {} if structured else form_fields(text)
    for name, value in form.items():  # toutes les autres informations « Libellé : valeur » renseignées
        if value:
            fields.setdefault(name, {"value": value, "confidence": 0.7})
    if not structured and sum(1 for v in form.values() if v) < 3:  # document rédigé : titre, source, date…
        for name, item in general_info(text).items():
            fields.setdefault(name, item)
    title = title_type(text)
    label = title[1] if title and title[0] == doc_type else None
    if doc_type == "formulaire" and label:
        fields["intitule"] = {"value": label, "confidence": 0.8}  # le titre, pas la première ligne (en-tête)
    return {
        "doc_type": doc_type,
        "doc_type_label": label,
        "language": "fr",
        "fields": fields,
        "form": form,
        "from_title": bool(title and title[0] == doc_type),
        "structured": structured,
    }
