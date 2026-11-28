"""Outils de lecture du texte contractuel : positions, extraits, pages, dates et montants écrits en toutes lettres.

Toute valeur trouvée garde sa position dans le texte d'origine : l'extrait et la page sont toujours vérifiables."""

import datetime as dt
import re
import unicodedata
from dataclasses import asdict, dataclass

from app.features.extraction.pipeline import page_of
from app.features.integrations.transform import CURRENCIES
from app.features.rules.service import parse_date, to_number

MONTHS = {
    "janvier": 1,
    "fevrier": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "decembre": 12,
}
NUMBER_WORDS = {
    "un": 1,
    "une": 1,
    "deux": 2,
    "trois": 3,
    "quatre": 4,
    "cinq": 5,
    "six": 6,
    "sept": 7,
    "huit": 8,
    "neuf": 9,
    "dix": 10,
    "onze": 11,
    "douze": 12,
    "quinze": 15,
    "vingt": 20,
    "trente": 30,
    "quarante": 40,
    "soixante": 60,
    "quatre-vingt-dix": 90,
}
DATE_TEXT = re.compile(
    r"\b(\d{1,2})(?:er)?\s+(janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|"
    r"d[ée]cembre)\s+(\d{4})\b",
    re.I,
)
DATE_NUM = re.compile(r"\b(\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|\d{4}-\d{2}-\d{2})\b")
AMOUNT = re.compile(
    r"(\d{1,3}(?:[   .]\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?)\s*"
    r"(MGA|Ariary|Ar|EUR|euros?|€|USD|\$|XOF|FCFA|CHF)\b",
    re.I,
)
DURATION = re.compile(
    r"dur[ée]e\s+(?:initiale\s+|d[ée]termin[ée]e\s+)?(?:de\s+)?([a-zéèû-]+|\d+)\s*(?:\((\d+)\))?\s*(mois|ans?|ann[ée]es?|jours?)",
    re.I,
)
INDEFINITE = re.compile(r"dur[ée]e\s+ind[ée]termin[ée]e|\bCDI\b", re.I)


def fold(text: str) -> str:
    """Minuscules sans accents, même longueur que le texte d'origine (les positions restent valables)."""
    out = []
    for ch in text:
        base = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode().lower()
        out.append(base[:1] if base else ("'" if ch in "’‘" else " " if not ch.isalnum() else ch.lower()))
    return "".join(out)


@dataclass
class Evidence:
    """Une information et sa preuve : valeur, origine (champ extrait / texte), extrait, position, page, statut."""

    value: str | None
    source: str  # "champ" (valeur extraite par le traitement), "texte" (lue dans le contrat), "absent"
    status: str  # "trouve", "a_verifier" (incertain ou contradictoire), "non_detecte"
    excerpt: str | None = None
    offset: int | None = None
    page: int | None = None
    confidence: float | None = None
    note: str | None = None

    def dict(self) -> dict:
        return asdict(self)


def excerpt(text: str, start: int, end: int, margin: int = 90) -> str:
    a = max(0, text.rfind("\n", 0, max(0, start - margin)) + 1, start - margin)
    b = min(len(text), end + margin)
    nl = text.find("\n", end)
    if 0 <= nl < b and nl - end > 20:
        b = nl
    s = re.sub(r"\s+", " ", text[a:b]).strip()
    return ("…" if a > 0 else "") + s + ("…" if b < len(text) else "")


def found(text: str, pages: list[int] | None, start: int, end: int, value: str, confidence: float, note=None):
    return Evidence(
        value=value,
        source="texte",
        status="trouve",
        excerpt=excerpt(text, start, end),
        offset=start,
        page=page_of(pages, start) if pages else 1,
        confidence=confidence,
        note=note,
    )


def missing(note: str) -> Evidence:
    return Evidence(value=None, source="absent", status="non_detecte", note=note)


def text_date(m: re.Match) -> dt.date | None:
    """Date d'une correspondance DATE_TEXT (« 16 novembre 2026 ») ou DATE_NUM (« 16/11/2026 »)."""
    if m.re is DATE_TEXT:
        month = MONTHS.get(fold(m.group(2)).strip())
        try:
            return dt.date(int(m.group(3)), month, int(m.group(1))) if month else None
        except ValueError:
            return None
    return parse_date(m.group(1))


def dates_in(text: str) -> list[tuple[int, int, dt.date]]:
    out = []
    for rx in (DATE_TEXT, DATE_NUM):
        for m in rx.finditer(text):
            d = text_date(m)
            if d:
                out.append((m.start(), m.end(), d))
    return sorted(out)


def date_after(text: str, pattern: str, window: int = 80) -> tuple[re.Match, int, int, dt.date] | None:
    """Première date écrite juste après une expression (« prend effet le », « jusqu'au »)."""
    for m in re.finditer(pattern, text, re.I):
        for s, e, d in dates_in(text[m.end() : m.end() + window]):
            return m, m.end() + s, m.end() + e, d
    return None


def amount_of(m: re.Match) -> tuple[float | None, str]:
    cur = m.group(2)
    code = CURRENCIES.get(cur.lower().rstrip("s"), CURRENCIES.get(cur.lower(), cur.upper()))
    return to_number(m.group(1)), code


def number_word(token: str) -> int | None:
    t = fold(token).strip()
    return int(t) if t.isdigit() else NUMBER_WORDS.get(t)


def duration_months(m: re.Match) -> int | None:
    n = int(m.group(2)) if m.group(2) else number_word(m.group(1))
    if n is None:
        return None
    unit = fold(m.group(3))
    return n * 12 if unit.startswith("an") else n if unit.startswith("mois") else None


def sentences(text: str) -> list[tuple[int, int]]:
    """Positions des phrases (coupure sur . ; ou fin de ligne suivie d'une majuscule / d'un numéro)."""
    out, start = [], 0
    for m in re.finditer(r"[.;:](?=\s+[A-ZÀ-Ý«\d])|\n(?=\s*(?:Article|ARTICLE|\d+[.)]|[A-ZÀ-Ý]{4,}))", text):
        if m.end() - start > 3:
            out.append((start, m.end()))
        start = m.end()
    if len(text) - start > 3:
        out.append((start, len(text)))
    return out
