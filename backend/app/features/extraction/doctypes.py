"""Types de documents du cahier (§1) absents du socle : relevé bancaire et formulaire.
Source unique des champs, de l'extraction par expressions régulières et du contrôle de cohérence."""

import re

from app.features.rules.service import parse_date

EXTRA_TYPES = {
    "releve_bancaire": [
        "banque",
        "titulaire",
        "iban",
        "date_debut",
        "date_fin",
        "solde_initial",
        "solde_final",
        "total_debits",
        "total_credits",
    ],
    "formulaire": ["intitule", "numero_dossier", "date", "nom", "email", "telephone"],
}
BALANCE_TOL = 0.5
AMOUNT = r"(-?\d[\d \t.,\u00a0\u202f]*\d)"
DATE = r"(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4})"


def num(v) -> float | None:
    """Nombre tolérant : « 1 344 000 », « 1.344.000,50 », « 1,344,000.50 », « -1 200,5 », « (200) »."""
    if v is None:
        return None
    raw = str(v).strip()
    neg = raw.startswith(("-", "(")) or raw.endswith("-")
    s = re.sub(r"[^\d,.]", "", raw)
    if not s:
        return None
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if dec == "," else ",", "").replace(dec, ".")
    elif "," in s:
        s = s.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", s) else s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        n = float(s)
    except ValueError:
        return None
    return -n if neg else n


def _val(doc, name: str):
    for f in doc.fields:
        if f.name == name:
            return f.value
    return None


def _fmt(n: float) -> str:
    return f"{n:,.2f}".replace(",", " ")


def statement_issues(doc) -> list[dict]:
    """Cohérence d'un relevé : solde initial - débits + crédits = solde final.
    L'ordre des dates de la période est déjà contrôlé par rules_service.evaluate."""
    out: list[dict] = []
    ini, fin = num(_val(doc, "solde_initial")), num(_val(doc, "solde_final"))
    deb, cre = num(_val(doc, "total_debits")), num(_val(doc, "total_credits"))
    if None not in (ini, fin, deb, cre):
        expected = ini - abs(deb) + abs(cre)
        if abs(expected - fin) > BALANCE_TOL:
            out.append(
                {
                    "kind": "incoherence",
                    "severity": "moyenne",
                    "related": None,
                    "message": (
                        f"Solde incohérent : {_fmt(ini)} - débits {_fmt(abs(deb))} + crédits {_fmt(abs(cre))} "
                        f"= {_fmt(expected)}, "
                        f"mais le solde final lu est {_fmt(fin)}. Proposition : relire les montants sur le document "
                        "(erreur de lecture probable)."
                    ),
                }
            )
    return out


def _grab(text: str, pattern: str, flags: int = re.I) -> str | None:
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else None


def heuristic(doc_type: str, text: str) -> dict:
    """Extraction sans IA pour les types supplémentaires. Retourne {champ: {value, confidence}}."""
    fields: dict = {}

    def put(name: str, value, conf: float = 0.6):
        if value:
            fields[name] = {"value": value, "confidence": conf}

    def iso(v: str) -> str:
        d = parse_date(v)
        return d.isoformat() if d else v

    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    if doc_type == "releve_bancaire":
        m = re.search(r"(?:du|from)\s+" + DATE + r"\s+(?:au|to)\s+" + DATE, text, re.I)
        if m:
            put("date_debut", iso(m.group(1)))
            put("date_fin", iso(m.group(2)))
        put(
            "solde_initial",
            _grab(
                text,
                r"(?:solde\s+(?:initial|pr[ée]c[ée]dent|d['’]ouverture)|opening\s+balance|ancien\s+solde)\s*[:\-]?\s*"
                + AMOUNT,
            ),
        )
        put(
            "solde_final",
            _grab(
                text,
                r"(?:solde\s+(?:final|de\s+cl[ôo]ture|de\s+fin)|closing\s+balance|nouveau\s+solde)\s*[:\-]?\s*"
                + AMOUNT,
            ),
        )
        put("total_debits", _grab(text, r"total\s+(?:des\s+)?d[ée]bits?\s*[:\-]?\s*" + AMOUNT))
        put("total_credits", _grab(text, r"total\s+(?:des\s+)?cr[ée]dits?\s*[:\-]?\s*" + AMOUNT))
        put("iban", _grab(text, r"\b([A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,4})?)", flags=0))
        put(
            "titulaire",
            (_grab(text, r"(?:titulaire(?:\s+du\s+compte)?|account\s+holder)\s*[:\-]\s*([^\n]+)") or "")[:120],
        )
        bank = _grab(text, r"(?:banque|bank)\s*[:\-]\s*([^\n]+)")
        put("banque", (bank or ("" if re.search(r"relev|statement", first, re.I) else first))[:120], 0.5)
    elif doc_type == "formulaire":
        put("intitule", first[:120], 0.5)
        put(
            "numero_dossier",
            _grab(text, r"\b(?:r[ée]f[ée]rence|r[ée]f\.?|dossier|n[°o])\s*[:\-]?\s*([A-Z0-9][\w\-/]*\d[\w\-/]*)"),
        )
        put("date", (lambda v: iso(v) if v else None)(_grab(text, DATE)))
        put("nom", (_grab(text, r"\b(?:nom(?:\s+et\s+pr[ée]noms?)?|name)\s*[:\-]\s*([^\n]+)") or "")[:120])
        put("email", _grab(text, r"([\w.+\-]+@[\w\-]+\.[\w.\-]+)"), 0.8)
        put("telephone", _grab(text, r"(?:t[ée]l[ée]?phone|t[ée]l\.?|phone)\s*[:\-]?\s*(\+?\d[\d .\-]{6,})"))
    return fields
