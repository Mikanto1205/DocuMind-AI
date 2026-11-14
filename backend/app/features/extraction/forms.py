"""Lecture des formulaires d'après la mise en page (« Nom* : ____ ») : valeurs écrites, champs vides."""

import re

from app.features.extraction.classification import field_name
from app.features.rules.service import parse_date

# Fin d'un libellé de formulaire : « Nom* : », « Code postal * : », « E-mail * », « Motif : »
FORM_MARK = re.compile(r"\*\s*:|\*|:(?!//)")
# Cases à cocher / boutons radio tels que l'OCR les lit : ©, O, D, (_], )[, [ ], ☐, ○…
CHECKBOX = re.compile(r"^(?:[©®OD]|\(\S?\]?|\(\S?\)|\(_\]|\)\[|\[\s?\]|[☐□○◯●■▢◻◽])$")
# Pointillés et traits de remplissage, sans toucher aux tirets des valeurs (« FA-2026-112 »)
FILLER = re.compile(r"(?<!\S)[\-–—|.]+(?!\S)|_+|…+|\.{2,}")
OTHER = {"autre", "autres", "other"}
# « Déterminer la signature de : », « Montrer que φ : E → K » : des consignes, pas des libellés de champ
INSTRUCTIONS = frozenset(
    [
        "montrer",
        "determiner",
        "calculer",
        "resoudre",
        "soit",
        "soient",
        "justifier",
        "demontrer",
        "exprimer",
        "etablir",
        "donner",
        "trouver",
        "etudier",
        "deduire",
        "en",
        "observer",
        "prouver",
        "expliquer",
        "comparer",
        "citer",
        "decrire",
        "completer",
        "cocher",
        "lire",
        "repondre",
        "indiquer",
        "preciser",
        "remarque",
        "attention",
        "exemple",
        "note",
        "nb",
        "rappel",
    ]
)
TRAILING = frozenset(
    [
        "de",
        "du",
        "des",
        "la",
        "le",
        "les",
        "l",
        "d",
        "que",
        "qu",
        "a",
        "au",
        "aux",
        "en",
        "par",
        "pour",
        "sur",
        "avec",
        "et",
        "ou",
        "un",
        "une",
        "of",
        "the",
        "to",
        "and",
    ]
)


def _is_label(words: list[str]) -> bool:
    keys = field_name(" ".join(words)).split("_")
    # « Reçu de : », « Émis par : » sont des libellés ; « … la signature de : » (3 mots et plus) n'en est pas un
    first_ok = len(re.sub(r"[^\w]", "", words[0])) >= 2 or re.fullmatch(r"n[°º]\.?", words[0], re.I)  # « N° de reçu »
    return (
        bool(first_ok)
        and keys[0] not in INSTRUCTIONS
        and (keys[-1] not in TRAILING or len(keys) <= 2)
        and words[-1].lower() not in OTHER
    )


def _plausible(name: str, value: str) -> bool:
    """Valeur cohérente avec son libellé : « 5 dad » sous « Date de naissance » est du bruit d'OCR, pas une date."""
    if "date" in name or name in ("le", "du", "au"):
        return parse_date(value) is not None
    if "mail" in name:
        return "@" in value
    if re.search(r"t[eé]l|phone|mobile|fax", name):
        return len(re.sub(r"\D", "", value)) >= 6
    if "postal" in name:
        return re.fullmatch(r"\d{3,6}", value.replace(" ", "")) is not None
    if re.search(r"montant|prix|cotisation|total|solde", name) and "lettre" not in name:
        # « 2 500 000 MGA », « 1 200,00 € », « EUR 35 » ; pas une référence comme « FA-2025-012 »
        return (
            re.fullmatch(r"(?:[A-Za-z€$]{1,4}\s*)?-?\d[\d   .,]*(?:\s*(?:€|\$|[A-Za-z]{1,5}))?\.?", value.strip())
            is not None
        )
    return len(re.findall(r"\w", value)) >= 2


NO_PAIRING = ("signature", "visa", "cachet", "paraphe")  # une signature est une image : jamais la ligne voisine


def _label_name(words: list[str]) -> str:
    # « N° de reçu », « No client » → numero_recu, numero_client
    return re.sub(r"^(?:n|no|num|numero)_(?:de_|du_|d_)?(?=[a-z])", "numero_", field_name(" ".join(words)))


def _paired_value(name: str, line: str) -> bool:
    return not name.startswith(NO_PAIRING) and len(line) <= 80 and not line.endswith(":") and _plausible(name, line)


def form_fields(text: str) -> dict[str, str | None]:
    """Champs du document lus d'après sa mise en page : {nom_de_champ: valeur}.
    - valeur écrite : sur la même ligne (« Motif : Loyer »), ou sur une ligne voisine quand le libellé est seul
      sur sa ligne (valeur dessous, ou colonne de valeurs lue par l'OCR avant la colonne des libellés) ;
    - "" : vide CERTAIN (pointillés, options à cocher non cochées, champ obligatoire « * » de formulaire sans
      valeur, ou valeur incohérente avec le libellé) ;
    - None : libellé sans valeur visible, sans certitude (la valeur peut être ailleurs dans la mise en page).
    Sans IA : rien n'est inventé, un formulaire vierge donne des champs vides."""
    lines = text.splitlines()
    entries: list[dict] = []  # {line, name, value, alone}
    labelled: set[int] = set()
    for li, line in enumerate(lines):
        marks = list(FORM_MARK.finditer(line))
        found: list[tuple[int, int, str, bool]] = []  # (début du libellé, fin de la marque, nom, obligatoire *)
        seg_start = 0
        for m in marks:
            tokens = list(re.finditer(r"[^\s|]+", line[seg_start : m.start()]))
            words: list[str] = []
            start = None
            for i in range(len(tokens) - 1, -1, -1):
                tok = tokens[i].group()
                if CHECKBOX.match(tok) or not re.search(r"[^\W\d_]", tok) or len(words) == 4:
                    break
                if i > 0 and CHECKBOX.match(tokens[i - 1].group()):
                    break  # mot précédé d'une case : c'est une option (« © Autre »), pas un libellé
                if words and "  " in line[seg_start + tokens[i].end() : start]:
                    break  # deux espaces : séparation de colonnes
                words.insert(0, tok)
                start = seg_start + tokens[i].start()
            if seg_start and any(w[0].isupper() for w in words):
                # Deuxième champ de la ligne (« Nom : Rakoto Prénom : ») : le libellé part du dernier mot en
                # majuscule, ce qui précède est la valeur du champ précédent
                j = max(k for k, w in enumerate(words) if w[0].isupper())
                words, start = words[j:], None
            while words and not words[0][0].isupper():  # un libellé commence par une majuscule
                words.pop(0)
                start = None
            if words and _is_label(words):
                if start is None:
                    start = line.rfind(words[0], seg_start, m.start())
                found.append((start, m.end(), _label_name(words), "*" in m.group()))
                seg_start = m.end()
        if found:
            labelled.add(li)
        for i, (start, end, name, required) in enumerate(found):
            raw = line[end : found[i + 1][0] if i + 1 < len(found) else len(line)]
            tokens = FILLER.sub(" ", raw).split()
            if any(CHECKBOX.match(t) for t in tokens):
                value = ""  # options à cocher : aucune lisiblement cochée
            elif tokens:
                value = " ".join(tokens)
                value = value if _plausible(name, value) else ""
            elif required or re.search(r"_{2,}|\.{3,}|…", raw):
                value = ""  # champ obligatoire de formulaire ou pointillés, laissé vide
            else:
                value = None
            alone = len(found) == 1 and not line[:start].strip(" |\t")
            entries.append({"line": li, "name": name, "value": value, "alone": alone})

    # Libellés seuls sur leur ligne et sans valeur : valeur sur une ligne voisine
    used: set[int] = set()

    def free(i: int) -> bool:
        return 0 <= i < len(lines) and i not in labelled and i not in used and bool(lines[i].strip())

    pending = [e for e in entries if e["value"] is None and e["alone"]]
    runs: list[list[dict]] = []
    for e in pending:
        if runs and runs[-1][-1]["line"] == e["line"] - 1:
            runs[-1].append(e)
        else:
            runs.append([e])

    def pair(labels: list[dict], block: range) -> bool:
        if not all(free(i) and _paired_value(e["name"], lines[i].strip()) for i, e in zip(block, labels, strict=False)):
            return False
        for i, e in zip(block, labels, strict=False):
            e["value"] = lines[i].strip()
            used.add(i)
        return True

    for run in runs:
        first, last = run[0]["line"], run[-1]["line"]
        if pair(run, range(last + 1, last + 1 + len(run))):  # valeurs dessous, dans l'ordre
            continue
        rest = run
        for k in range(len(run), 0, -1):  # colonne des valeurs lue juste avant celle des libellés
            if pair(run[:k], range(first - k, first)):
                rest = run[k:]
                break
        # le reste : valeurs dessous, ou au moins le dernier libellé (« Mode de paiement :\nVirement bancaire »)
        if rest and not pair(rest, range(last + 1, last + 1 + len(rest))):
            pair(rest[-1:], range(last + 1, last + 2))

    out: dict[str, str | None] = {}
    for e in entries:  # même libellé plusieurs fois : une valeur écrite l'emporte sur un vide, un vide sur l'inconnu
        cur = out.get(e["name"])
        if e["name"] and (e["name"] not in out or (not cur and e["value"]) or (cur is None and e["value"] == "")):
            out[e["name"]] = e["value"]
    return out


def key_values(text: str) -> dict:
    """Toutes les informations « Libellé : valeur » renseignées (sans IA) : {nom_de_champ: {value, confidence}}."""
    return {n: {"value": v, "confidence": 0.7} for n, v in form_fields(text).items() if v}
