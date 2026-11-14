import datetime as dt
import re
import unicodedata

REQUIRED = {
    "facture": ["fournisseur", "numero_facture", "date_emission", "montant_ht", "tva", "montant_ttc"],
    "bon_commande": ["fournisseur", "numero_commande", "date", "montant_ttc"],
    "bon_livraison": ["fournisseur", "numero_livraison", "date"],
    "contrat": ["parties", "date_debut"],
    "cv": ["nom", "email"],
    "recu": ["date", "montant_ttc"],
    "releve_bancaire": ["banque", "solde_initial", "solde_final"],
    "formulaire": ["intitule"],
}
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%Y/%m/%d")
IBAN_TYPES = ("facture", "releve_bancaire")
OPS = {
    "gt": lambda a, b: a > b,
    "gte": lambda a, b: a >= b,
    "lt": lambda a, b: a < b,
    "lte": lambda a, b: a <= b,
    "eq": lambda a, b: abs(a - b) < 0.005,
}
OP_LABEL = {"gt": ">", "gte": "≥", "lt": "<", "lte": "≤", "eq": "="}


def to_number(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s or not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if len(s.split(",")[-1]) <= 2 else s.replace(",", "")
    elif s.count(".") > 1 or ("." in s and len(s.split(".")[-1]) == 3):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


MONTHS = {
    m: i % 12 + 1
    for i, m in enumerate(
        [
            "janvier",
            "fevrier",
            "mars",
            "avril",
            "mai",
            "juin",
            "juillet",
            "aout",
            "septembre",
            "octobre",
            "novembre",
            "decembre",
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ]
    )
}
TEXT_DATE = re.compile(r"(\d{1,2})(?:er)?\s+([^\W\d_]{3,9})\.?\s+(\d{4})")


def parse_date(v) -> dt.date | None:
    """Date en chiffres (27/10/2026, 2026-10-27…) ou en lettres (« 3 novembre 2017 », « 1er May 2026 »)."""
    if not v:
        return None
    s = str(v).strip()
    for fmt in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    m = TEXT_DATE.fullmatch(s)
    month = (
        MONTHS.get(unicodedata.normalize("NFKD", m.group(2).lower()).encode("ascii", "ignore").decode()) if m else None
    )
    if month:
        try:
            return dt.date(int(m.group(3)), month, int(m.group(1)))
        except ValueError:
            return None
    return None


def valid_iban(raw) -> bool:
    """Clé de contrôle IBAN (modulo 97)."""
    s = re.sub(r"\s", "", str(raw)).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", s):
        return False
    digits = "".join(str(int(c, 36)) for c in s[4:] + s[:4])
    return int(digits) % 97 == 1


def evaluate(doc_type: str, values: dict, rules: list) -> list[dict]:
    """Contrôles métier déterministes (jamais confiés au LLM)."""
    issues: list[dict] = []

    def add(kind, severity, message):
        issues.append({"kind": kind, "severity": severity, "message": message})

    for name in REQUIRED.get(doc_type, []):
        if not (values.get(name) or "").strip():
            add("champ_manquant", "haute", f"Champ obligatoire manquant : {name}")

    # Rien d'extrait : à signaler (sinon « aucune anomalie » laisserait croire que tout va bien)
    empty = [n for n, v in values.items() if not (v or "").strip()]
    if len(empty) == len(values):
        add(
            "extraction_vide",
            "moyenne",
            "Aucune information extraite : document sans texte exploitable "
            "(scan illisible, photo, page de garde) ou contenu non structuré. Proposition : vérifier la qualité "
            "du scan et retraiter, ou saisir les champs à la main.",
        )
    # Document non rempli (formulaire vierge…) : signalé, jamais complété par des valeurs inventées
    elif len(values) >= 4 and len(empty) * 100 >= len(values) * 60:
        listed = ", ".join(n.replace("_", " ") for n in empty[:8]) + ("…" if len(empty) > 8 else "")
        blank = len(empty) * 100 >= len(values) * 80
        add(
            "document_incomplet",
            "haute" if blank else "moyenne",
            f"{'Document non rempli' if blank else 'Document incomplet'} : {len(empty)} champ(s) vide(s) sur "
            f"{len(values)} ({listed}). Proposition : demander un document complété, ou le rejeter.",
        )

    if doc_type == "facture":
        ht, tva, ttc = (to_number(values.get(k)) for k in ("montant_ht", "tva", "montant_ttc"))
        if None not in (ht, tva, ttc) and abs(ht + tva - ttc) > 1:
            add("incoherence", "haute", f"Incohérence : HT ({ht:,.0f}) + TVA ({tva:,.0f}) ≠ TTC ({ttc:,.0f})")
    if doc_type in IBAN_TYPES and values.get("iban") and not valid_iban(values["iban"]):
        add("incoherence", "haute", "IBAN invalide (clé de contrôle incorrecte) : vérifiez-le sur le document")

    for key in ("date_emission", "date", "date_debut", "date_fin", "echeance"):
        raw = values.get(key)
        if not raw:
            continue
        d = parse_date(raw)
        if d is None:
            add("incoherence", "moyenne", f"Date invalide pour « {key} » : {raw}")
        elif key in ("date_emission", "date") and d > dt.date.today():
            add("incoherence", "moyenne", f"La date « {key} » est dans le futur : {raw}")
    d1, d2 = parse_date(values.get("date_debut")), parse_date(values.get("date_fin"))
    if d1 and d2 and d2 < d1:
        add("incoherence", "haute", "La date de fin est antérieure à la date de début")
    e1, e2 = parse_date(values.get("date_emission")), parse_date(values.get("echeance"))
    if e1 and e2 and e2 < e1:
        add("incoherence", "moyenne", "L'échéance est antérieure à la date d'émission")

    for r in rules:
        if not r.active or r.doc_type not in ("*", doc_type):
            continue
        raw = values.get(r.field)
        empty = raw is None or str(raw).strip() == ""
        if r.operator == "required":
            if empty:
                add("champ_manquant", r.severity, f"Règle « {r.name} » : {r.field} est requis")
            continue
        if empty:
            continue
        if r.operator == "regex":
            try:
                ok = re.fullmatch(r.value or "", str(raw)) is not None
            except re.error:  # une règle mal saisie ne doit jamais faire échouer le traitement
                add("incoherence", "info", f"Règle « {r.name} » ignorée : expression régulière invalide")
                continue
            if not ok:
                add("incoherence", r.severity, f"Règle « {r.name} » : {r.field} ne respecte pas le format attendu")
            continue
        a, b = to_number(raw), to_number(r.value)
        if a is None or b is None:
            continue
        if not OPS[r.operator](a, b):
            add(
                "incoherence",
                r.severity,
                f"Règle « {r.name} » non respectée : {r.field} doit être {OP_LABEL[r.operator]} {r.value} "
                f"(valeur : {raw})",
            )
    return issues
