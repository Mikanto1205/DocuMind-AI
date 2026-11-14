"""Lecture locale d'un CV, section par section, sans IA : les CV ne partent jamais vers Groq (llm_guard).

Le texte OCR est découpé selon les titres de section (CONTACT, EXPÉRIENCE, FORMATION, COMPÉTENCES, LANGUES…).
Chaque section a sa règle : toutes les occurrences sont gardées (expériences, formations, compétences…), et une
coordonnée est attribuée selon sa section (le téléphone de la section CONTACT est personnel ; celui d'une
entreprise citée dans les informations complémentaires ne l'est pas). Rien n'est déduit hors du texte : une
information absente reste vide, une information ambiguë n'est pas tranchée (prénom / nom de famille).

Sortie : `structure` (données détaillées, enregistrées dans Document.structured) et `fields` (champs plats
corrigeables, projetés depuis la structure, chacun recopiant le texte du document pour rester localisable)."""

import re
import unicodedata

from app.features.extraction.classification import field_name

# Confiance d'association (le pipeline la plafonne ensuite par la qualité de lecture OCR)
IN_SECTION = 0.85  # valeur lue dans la section attendue
OUTSIDE_SECTION = 0.6  # valeur trouvée ailleurs dans le texte, faute de section

SECTIONS = {
    "contact": ("contact", "coordonnees", "contacts", "informations personnelles"),
    "profil": ("profil", "a propos", "presentation", "resume", "objectif"),
    "experiences": (
        "experience professionnelle",
        "experiences professionnelles",
        "experiences",
        "experience",
        "parcours professionnel",
        "emplois",
    ),
    "formations": ("formation", "formations", "education", "diplomes", "etudes", "cursus", "parcours scolaire"),
    "competences": ("competences", "competence", "savoir faire", "aptitudes", "skills", "atouts", "qualites"),
    "langues": ("langues", "langue", "languages", "competences linguistiques"),
    "centres_interet": ("centres d interet", "centre d interet", "loisirs", "interets", "hobbies", "passions"),
    "certifications": ("certifications", "certificats", "habilitations"),
    "informations_complementaires": (
        "informations complementaires",
        "informations diverses",
        "divers",
        "autres informations",
        "complements",
    ),
    "references": ("references",),
}
_HEADINGS = {key: name for name, keys in SECTIONS.items() for key in keys}

MONTHS = {
    "janv": 1, "jan": 1, "fevr": 2, "fev": 2, "feb": 2, "mars": 3, "mar": 3, "avr": 4, "apr": 4, "mai": 5,
    "may": 5, "juin": 6, "jun": 6, "juil": 7, "jul": 7, "aout": 8, "aug": 8, "sept": 9, "sep": 9, "oct": 10,
    "nov": 11, "dec": 12,
}  # fmt: skip
_MONTH = r"(?:[A-Za-zÀ-ÿ]{3,9}\.?\s+)?"
PERIOD = re.compile(
    rf"(?P<start>{_MONTH}(?:19|20)\d{{2}})\s*[-–—à/]+\s*"
    rf"(?P<end>{_MONTH}(?:19|20)\d{{2}}|aujourd['’ ]?hui|pr[ée]sent|actuel(?:lement)?|en cours|ce jour|now|present)",
    re.I,
)
CURRENT = re.compile(r"aujourd|pr[ée]sent|actuel|en cours|ce jour|now", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(r"(?:https?://|www\.)?[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}/[^\s,;]+|(?:https?://|www\.)[^\s,;]+", re.I)
PHONE = re.compile(r"(?<![\w.,/-])(?:\+\d{1,3}[ .-]?\(?\d\)?|0\d{1,2})(?:[ .-]?\d{2,3}){3,4}(?![\w,/-])")
STREET = re.compile(
    r"^\d+[\s,]*(?:bis|ter)?\s*(?:rue|avenue|av\.|bd|boulevard|chemin|impasse|place|all[ée]e|route|lot)\b", re.I
)
POSTAL_CITY = re.compile(r"^(?P<cp>\d{4,5})\s+(?P<ville>[A-Za-zÀ-ÿ' -]{2,})$")
CEFR = re.compile(r"\b([ABC][12])\b")
LICENCE = re.compile(r"permis\s+(?:de\s+conduire\s+)?(?:cat[ée]gorie\s+)?([A-E]{1,2}\d?)\b", re.I)
ORGANISATION = re.compile(
    r"\b(?:SARL|SAS|SASU|SA|EURL|SNC|GIE|Entreprise|Soci[ée]t[ée]|Mairie|Lyc[ée]e|Universit[ée])\b"
)
SCHOOL = re.compile(r"lyc[ée]e|coll[èe]ge|universit|[ée]cole|institut|facult|iut|campus|acad[ée]mie", re.I)
# Puces et parasites de l'OCR en début de ligne (« e Voyages », « « Sport », « © LANGUES », « fin] linkedin »)
BULLET = re.compile(r"^(?:[^\w(«»*•·]*|[\s«»*•·٠\-–—>]+|(?:[eaoQ]|vw|[A-Za-z]{1,3}\])\s+)+(?=\S)")
NOISE = re.compile(r"[؀-ۿ‎‏]+")
NAME_LINE = re.compile(r"^[^\W\d_][^\W\d_'’\-]*(?:[ '’\-][^\W\d_]+){1,3}$")


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in decomposed if not unicodedata.combining(c)).lower()).strip()


def _clean(line: str) -> str:
    line = NOISE.sub("", line).strip()
    return BULLET.sub("", line).strip()


def _heading(line: str) -> str | None:
    """Nom de la section si la ligne est un titre (« EXPÉRIENCE PROFESSIONNELLE », « Langues »)."""
    plain = _plain(_clean(line))
    if not plain or len(plain.split()) > 4:
        return None
    return _HEADINGS.get(plain)


def _date(value: str) -> str | None:
    """« Sept. 2021 » → « 2021-09 », « 2017 » → « 2017 » ; une date de fin « Aujourd'hui » → None."""
    if CURRENT.search(value):
        return None
    year = re.search(r"(?:19|20)\d{2}", value)
    if not year:
        return None
    month_word = re.match(r"([A-Za-zÀ-ÿ]{3,9})", _plain(value) or "")
    month = MONTHS.get(month_word.group(1)[:4], MONTHS.get(month_word.group(1)[:3])) if month_word else None
    return f"{year.group()}-{month:02d}" if month else year.group()


def _split_place(text: str) -> tuple[str, str | None]:
    """« ABC SARL - Paris » → (« ABC SARL », « Paris ») ; « Mairie de Paris (stage) » reste entier."""
    parts = [p.strip() for p in re.split(r"\s[-–—|]\s|,\s", text) if p.strip()]
    if len(parts) >= 2 and re.fullmatch(r"[A-Za-zÀ-ÿ' -]{2,30}", parts[-1]) and len(parts[-1].split()) <= 3:
        return " - ".join(parts[:-1]), parts[-1]
    return text.strip(), None


def _bullet_lines(raw: list[str], start: int) -> list[str]:
    """Missions : une ligne par puce ; une ligne qui commence en minuscule prolonge la précédente."""
    items: list[str] = []
    for line in raw[start:]:
        text = _clean(line)
        if not text:
            continue
        if items and (text[0].islower() or text.startswith("(")):
            items[-1] = f"{items[-1]} {text}"
        else:
            items.append(text)
    return items


def _entries(lines: list[str]) -> list[tuple[re.Match, list[str], list[str]]]:
    """Découpe une section en entrées, chacune ouverte par une période (« Sept. 2021 - Aujourd'hui … »)."""
    out: list[tuple[re.Match, list[str], list[str]]] = []
    for line in lines:
        m = PERIOD.search(line)
        if m:
            out.append((m, [line], []))
        elif out:
            out[-1][2].append(line)
    return out


def _experiences(lines: list[str]) -> list[dict]:
    items = []
    for m, (head,), rest in _entries(lines):
        after = _clean(head[m.end() :]) or (_clean(rest.pop(0)) if rest else "")
        entreprise, ville = _split_place(after)
        poste = _clean(rest.pop(0)) if rest and not PERIOD.search(rest[0]) else None
        stage = bool(re.search(r"\bstage\b|stagiaire|alternan|apprenti", f"{after} {poste or ''}", re.I))
        items.append(
            {
                "entreprise": entreprise or None,
                "ville": ville,
                "poste": poste,
                "date_debut": _date(m.group("start")),
                "date_fin": _date(m.group("end")),
                "actuel": bool(CURRENT.search(m.group("end"))),
                "type": "stage" if stage else None,
                "missions": _bullet_lines(rest, 0),
                "texte_source": "\n".join([head, *([poste] if poste else [])]),
            }
        )
    return items


def _formations(lines: list[str]) -> list[dict]:
    items = []
    for m, (head,), rest in _entries(lines):
        diplome = _clean(head[m.end() :]) or (_clean(rest.pop(0)) if rest else "")
        etablissement = ville = None
        if rest and SCHOOL.search(rest[0]):
            etablissement, ville = _split_place(_clean(rest.pop(0)))
        specialisation = re.search(r"\(([^)]+)\)", diplome)
        items.append(
            {
                "diplome": diplome or None,
                "specialisation": specialisation.group(1) if specialisation else None,
                "etablissement": etablissement,
                "ville": ville,
                "date_debut": _date(m.group("start")),
                "date_fin": _date(m.group("end")),
                "informations": _bullet_lines(rest, 0),
                "texte_source": "\n".join([head, *([lines[lines.index(head) + 1]] if etablissement else [])]),
            }
        )
    return items


def _langues(lines: list[str]) -> list[dict]:
    items = []
    for line in _bullet_lines(lines, 0):
        nom, _, niveau = line.partition(":") if ":" in line else re.split(r"\s[-–]\s", line, maxsplit=1) + [""] * 0
        nom, niveau = nom.strip(), niveau.strip()
        if not nom:
            continue
        cefr = CEFR.search(niveau)
        items.append(
            {
                "nom": nom,
                "niveau": niveau or None,
                "cecrl": cefr.group(1) if cefr else None,
                "maternelle": bool(re.search(r"maternelle|natale|native", niveau, re.I)),
                "texte_source": line,
            }
        )
    return items


def _person_name(lines: list[str], email: str | None) -> int | None:
    """Index de la ligne qui porte le nom, de préférence celle que confirme l'adresse e-mail."""
    local = field_name(email.split("@")[0]) if email else ""
    candidates = []
    for i, raw in enumerate(lines):
        line = _clean(raw)
        words = field_name(line).split("_")
        capitalized = all(w[0].isupper() for w in re.split(r"[ '’\-]", line) if len(w) > 2)
        if NAME_LINE.match(line) and capitalized and not _heading(line) and _plain(line) not in _HEADINGS:
            if local and all(w in local for w in words):
                return i
            candidates.append(i)
    return candidates[0] if candidates and not local else (candidates[0] if candidates else None)


def _contact(lines: list[str], personal: dict, conf: float) -> None:
    for i, raw in enumerate(lines):
        line = _clean(raw)
        if (m := EMAIL.search(line)) and "email" not in personal:
            personal["email"] = (m.group(), conf)
        elif (m := URL.search(line)) and "linkedin" in line.lower() and "linkedin" not in personal:
            personal["linkedin"] = (m.group().rstrip("."), conf)
        elif m := URL.search(line):
            personal.setdefault("liens", ([], conf))[0].append(m.group().rstrip("."))
        elif (m := PHONE.search(line)) and "telephone" not in personal:
            personal["telephone"] = (m.group(), conf)
        elif STREET.match(line) and "adresse" not in personal:
            personal["adresse"] = (line, conf)
            nxt = _clean(lines[i + 1]) if i + 1 < len(lines) else ""
            if pc := POSTAL_CITY.match(nxt):
                personal["code_postal"] = (pc.group("cp"), conf)
                personal["ville"] = (pc.group("ville").strip(), conf)
        elif (pc := POSTAL_CITY.match(line)) and "code_postal" not in personal:
            personal["code_postal"] = (pc.group("cp"), conf)
            personal["ville"] = (pc.group("ville").strip(), conf)


def _complements(lines: list[str]) -> dict:
    out: dict = {"permis": None, "mobilite": None, "disponibilite": None, "coordonnees_tierces": [], "autres": []}
    clean = [_clean(line) for line in lines if _clean(line)]
    i = 0
    while i < len(clean):
        line = clean[i]
        used = False
        if m := LICENCE.search(line):
            out["permis"], used = m.group(1).upper(), True
        if re.search(r"v[ée]hicul[ée]|mobilit[ée]|d[ée]m[ée]nag", line, re.I):
            out["mobilite"] = re.search(r"[^-–,]*(?:v[ée]hicul[ée]|mobilit[ée]|d[ée]m[ée]nag)[^-–,]*", line, re.I)
            out["mobilite"], used = out["mobilite"].group().strip(), True
        if re.search(r"disponib", line, re.I):
            out["disponibilite"], used = line, True
        # Une organisation nommée, pas le mot seul (« Entreprise » sous une signature)
        if not used and ORGANISATION.search(line) and len(ORGANISATION.sub("", line).split()) >= 1:
            # Coordonnées d'un tiers (entreprise, référence) : leur téléphone n'est pas celui du candidat
            entry = {"texte": line, "telephone": None}
            if i + 1 < len(clean) and (p := PHONE.search(clean[i + 1])):
                entry["telephone"], i = p.group(), i + 1
            elif p := PHONE.search(line):
                entry["telephone"] = p.group()
            out["coordonnees_tierces"].append(entry)
            used = True
        if not used:
            out["autres"].append(line)
        i += 1
    return out


def parse_cv(text: str) -> dict | None:
    """Structure du CV et champs plats ; None si aucune section n'est reconnue (le texte n'est pas organisé
    en sections : l'extraction générale prend le relais)."""
    lines = [ln for ln in (raw.strip() for raw in text.splitlines()) if ln]
    sections: dict[str, list[str]] = {}
    current: str | None = None
    loose: list[str] = []  # lignes hors section : identité, profil
    for line in lines:
        if name := _heading(line):
            current = name
            sections.setdefault(name, [])
        elif current:
            sections[current].append(line)
        else:
            loose.append(line)
    if len(sections) < 2:
        return None

    email_hit = EMAIL.search(text)
    # Bloc d'identité : le nom peut être lu après une section (mise en page en colonnes) ; ce qui le suit
    # jusqu'au titre suivant (profession, présentation) est retiré de cette section
    identity: list[str] = []
    for content in [loose, *sections.values()]:
        idx = _person_name(content, email_hit.group() if email_hit else None)
        if idx is not None:
            identity = content[idx:]
            del content[idx:]
            break

    personal: dict[str, tuple] = {}
    _contact(sections.get("contact", []), personal, IN_SECTION)
    if "email" not in personal and email_hit:
        personal["email"] = (email_hit.group(), OUTSIDE_SECTION)

    nom_complet = _clean(identity[0]) if identity else None
    profession = presentation = None
    rest = [_clean(line) for line in identity[1:]]
    if rest and len(rest[0].split()) <= 6 and not rest[0].endswith("."):
        profession = rest.pop(0)
    if rest:
        presentation = " ".join(rest)
    if not presentation and sections.get("profil"):
        presentation = " ".join(_clean(line) for line in sections["profil"])
    tokens = (nom_complet or "").split()
    upper = [t for t in tokens if t.isupper() and len(t) > 1]
    prenom = nom_famille = None
    if len(tokens) >= 2 and len(upper) == 1:  # « Julie MARTIN » : le nom de famille est en capitales
        nom_famille = upper[0]
        prenom = " ".join(t for t in tokens if t != nom_famille)

    complements = _complements(sections.get("informations_complementaires", []))
    competences = _bullet_lines(sections.get("competences", []), 0)
    structure = {
        "type": "cv",
        "identite": {
            "nom_complet": nom_complet,
            "prenom": prenom,
            "nom_famille": nom_famille,
            "profession": profession,
            "presentation": presentation,
        },
        "contact": {
            key: personal[key][0] if key in personal else None
            for key in ("telephone", "email", "adresse", "code_postal", "ville", "linkedin", "liens")
        },
        "experiences": _experiences(sections.get("experiences", [])),
        "formations": _formations(sections.get("formations", [])),
        "competences": competences,
        "langues": _langues(sections.get("langues", [])),
        "certifications": _bullet_lines(sections.get("certifications", []), 0),
        "informations_complementaires": {
            **complements,
            "centres_interet": _bullet_lines(sections.get("centres_interet", []), 0),
            "references": _bullet_lines(sections.get("references", []), 0),
        },
        "sections_lues": sorted(sections),
    }
    structure["contact"]["liens"] = structure["contact"]["liens"] or []
    return {"structure": structure, "fields": _flat(structure, personal, identity, sections)}


def _flat(structure: dict, personal: dict, identity: list[str], sections: dict) -> dict:
    """Champs plats corrigeables. Chaque valeur recopie le texte du document (vérifiable et localisable)."""
    fields: dict[str, dict] = {}

    def put(name: str, value, conf: float = IN_SECTION) -> None:
        if value:
            fields[name] = {"value": value, "confidence": conf}

    ident = structure["identite"]
    put("nom", ident["nom_complet"], IN_SECTION if identity else OUTSIDE_SECTION)
    put("prenom", ident["prenom"])
    put("nom_famille", ident["nom_famille"])
    put("profession", ident["profession"])
    put("presentation", ident["presentation"])
    for key in ("telephone", "email", "adresse", "code_postal", "ville", "linkedin"):
        if key in personal:
            put(key, personal[key][0], personal[key][1])
    if links := structure["contact"]["liens"]:
        put("autres_liens", ", ".join(links))
    for n, exp in enumerate(structure["experiences"], 1):
        put(f"experience_{n}", exp["texte_source"])
    for n, form in enumerate(structure["formations"], 1):
        put(f"formation_{n}", form["texte_source"])
    put("competences", ", ".join(structure["competences"]))
    put("langues", ", ".join(lang["texte_source"] for lang in structure["langues"]))
    info = structure["informations_complementaires"]
    put("centres_interet", ", ".join(info["centres_interet"]))
    put("certifications", ", ".join(structure["certifications"]))
    put("permis", info["permis"])
    put("mobilite", info["mobilite"])
    put("disponibilite", info["disponibilite"])
    for n, other in enumerate(info["coordonnees_tierces"], 1):
        suffix = "" if n == 1 else f"_{n}"
        put(f"coordonnees_tierces{suffix}", other["texte"])
        put(f"telephone_tiers{suffix}", other["telephone"])
    return fields
