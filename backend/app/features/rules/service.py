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
OP_LABEL = {"gt": ">", "gte": "≥", "lt": "<", "lte": "≤", "eq": "=", "neq": "≠"}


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
        if not r.active:
            continue
        issue = check_rule(r, doc_type, values)["issue"]
        if issue:
            add(*issue)
    return issues


# ============================================================
# Contrôle d'une règle : une seule logique pour le traitement des documents (evaluate) et pour la simulation
# (route /rules/test). Le résultat explique le contrôle en langage courant.
# ============================================================

NUMERIC_OPS = ("gt", "gte", "lt", "lte")
VALUE_OPS = ("gt", "gte", "lt", "lte", "eq", "neq", "contains", "regex")
OP_TEXT = {
    "gt": "supérieur à",
    "gte": "supérieur ou égal à",
    "lt": "inférieur à",
    "lte": "inférieur ou égal à",
    "eq": "égal à",
    "neq": "différent de",
    "contains": "contenir",
    "regex": "respecter le format",
    "required": "être renseigné",
    "empty": "être vide",
}
# Opérateurs proposés selon la nature du champ (le formulaire n'offre que ceux-là)
OPERATORS_BY_KIND = {
    "number": ["eq", "neq", "gt", "gte", "lt", "lte", "required", "empty"],
    "date": ["required", "empty", "eq", "neq", "regex"],
    "text": ["eq", "neq", "contains", "regex", "required", "empty"],
}
_NUMBER_FIELD = re.compile(r"montant|total|solde|prix|quantite|tva|^ht$|ttc|taux|remise|net_a_payer")
_DATE_FIELD = re.compile(r"date|echeance")


def field_kind(name: str) -> str:
    """Nature d'un champ d'après son nom : nombre, date ou texte."""
    if _DATE_FIELD.search(name):
        return "date"
    if _NUMBER_FIELD.search(name):
        return "number"
    return "text"


def _norm_text(v) -> str:
    s = unicodedata.normalize("NFKD", str(v)).encode("ascii", "ignore").decode().casefold()
    return " ".join(s.split())


def describe(rule) -> str:
    """Condition lisible : « montant_ttc doit être inférieur ou égal à 50000000 »."""
    op = OP_TEXT.get(rule.operator, rule.operator)
    if rule.operator in ("required", "empty"):
        return f"{rule.field} doit {op}"
    if rule.operator in ("contains", "regex"):
        return f"{rule.field} doit {op} « {rule.value} »"
    return f"{rule.field} doit être {op} {rule.value}"


def check_rule(rule, doc_type: str, values: dict) -> dict:
    """Applique une règle (active ou non) aux valeurs d'un document, sans rien modifier.

    outcome : respectee | non_respectee | champ_absent | donnees_insuffisantes | non_applicable | erreur_config.
    issue : (kind, severity, message) de l'anomalie à lever, ou None. Les messages sont ceux du traitement."""
    raw = values.get(rule.field)
    empty = raw is None or str(raw).strip() == ""
    out = {"field": rule.field, "found": None if empty else str(raw), "expected": describe(rule), "issue": None}
    name, field, sev = rule.name, rule.field, rule.severity

    def result(outcome: str, explanation: str, issue=None) -> dict:
        return {**out, "outcome": outcome, "explanation": explanation, "issue": issue}

    if rule.doc_type not in ("*", doc_type):
        return result("non_applicable", f"La règle ne concerne pas ce type de document ({doc_type}).")
    if rule.operator == "required":
        if empty:
            issue = ("champ_manquant", sev, f"Règle « {name} » : {field} est requis")
            return result("non_respectee", f"Le champ « {field} » est absent ou vide.", issue)
        return result("respectee", f"Le champ « {field} » est bien renseigné.")
    if rule.operator == "empty":
        if empty:
            return result("respectee", f"Le champ « {field} » est bien vide.")
        issue = ("incoherence", sev, f"Règle « {name} » : {field} doit être vide (valeur : {raw})")
        return result("non_respectee", f"Le champ « {field} » devrait être vide.", issue)
    if empty:
        return result(
            "champ_absent",
            f"Le champ « {field} » n'a pas été trouvé sur le document : le contrôle ne peut pas être fait "
            "(aucune anomalie levée).",
        )
    if rule.operator == "regex":
        try:
            ok = re.fullmatch(rule.value or "", str(raw)) is not None
        except re.error:  # une règle mal saisie ne doit jamais faire échouer le traitement
            issue = ("incoherence", "info", f"Règle « {name} » ignorée : expression régulière invalide")
            return result("erreur_config", "Le motif de la règle est invalide : la règle est ignorée.", issue)
        if ok:
            return result("respectee", "La valeur respecte le format attendu.")
        issue = ("incoherence", sev, f"Règle « {name} » : {field} ne respecte pas le format attendu")
        return result("non_respectee", "La valeur ne respecte pas le format attendu.", issue)
    if rule.operator == "contains":
        if _norm_text(rule.value or "") in _norm_text(raw):
            return result("respectee", f"La valeur contient bien « {rule.value} ».")
        msg = f"Règle « {name} » non respectée : {field} doit contenir « {rule.value} » (valeur : {raw})"
        return result("non_respectee", f"La valeur ne contient pas « {rule.value} ».", ("incoherence", sev, msg))
    a, b = to_number(raw), to_number(rule.value)
    if b is None and rule.operator in ("eq", "neq"):  # valeur attendue textuelle : comparaison de texte
        same = _norm_text(raw) == _norm_text(rule.value or "")
        ok = same if rule.operator == "eq" else not same
    elif a is None or b is None:
        return result(
            "donnees_insuffisantes",
            f"La valeur trouvée (« {raw} ») n'est pas un nombre : la comparaison est impossible "
            "(aucune anomalie levée).",
        )
    else:
        ok = not OPS["eq"](a, b) if rule.operator == "neq" else OPS[rule.operator](a, b)
    if ok:
        return result("respectee", f"La valeur {raw} satisfait la condition.")
    msg = f"Règle « {name} » non respectée : {field} doit être {OP_LABEL[rule.operator]} {rule.value} (valeur : {raw})"
    return result("non_respectee", f"La valeur {raw} ne satisfait pas la condition.", ("incoherence", sev, msg))


# ============================================================
# Diagnostic de configuration : erreurs (la règle ne peut pas fonctionner) et points à vérifier
# (champ jamais extrait, doublon, conflit entre règles actives).
# ============================================================


def config_errors(rule) -> list[str]:
    errors = []
    if rule.operator in VALUE_OPS and not (rule.value or "").strip():
        errors.append("Valeur attendue manquante.")
    elif rule.operator in NUMERIC_OPS and to_number(rule.value) is None:
        errors.append(f"La valeur « {rule.value} » n'est pas un nombre : la comparaison ne peut jamais se faire.")
    if rule.operator == "regex" and (rule.value or "").strip():
        try:
            re.compile(rule.value)
        except re.error:
            errors.append("Motif (expression régulière) invalide : la règle est ignorée.")
    return errors


_BOUNDS = {  # (borne basse, incluse ?, borne haute, incluse ?)
    "gt": lambda v: (v, False, None, True),
    "gte": lambda v: (v, True, None, True),
    "lt": lambda v: (None, True, v, False),
    "lte": lambda v: (None, True, v, True),
    "eq": lambda v: (v, True, v, True),
}


def _bounds(rule):
    v = to_number(rule.value)
    return _BOUNDS[rule.operator](v) if v is not None and rule.operator in _BOUNDS else None


def _incompatible(r, o) -> str | None:
    """Raison pour laquelle deux règles actives sur le même champ ne peuvent pas coexister, ou None."""
    if (r.operator, (r.value or "").strip()) == (o.operator, (o.value or "").strip()):
        return "Doublon : une autre règle active contrôle exactement la même condition"
    if {r.operator, o.operator} == {"required", "empty"}:
        return "Conflit : une règle exige ce champ, une autre exige qu'il soit vide"
    b1, b2 = _bounds(r), _bounds(o)
    if not (b1 and b2):
        return None
    lows = [(b[0], b[1]) for b in (b1, b2) if b[0] is not None]
    highs = [(b[2], b[3]) for b in (b1, b2) if b[2] is not None]
    if not lows or not highs:
        return None
    low, low_inc = max(lows, key=lambda x: (x[0], not x[1]))
    high, high_inc = min(highs, key=lambda x: (x[0], x[1]))
    if low < high or (low == high and low_inc and high_inc):
        return None
    return "Conflit : aucune valeur ne peut satisfaire à la fois cette règle et une autre règle active"


def diagnose(rules: list, known_fields: dict[str, set[str]]) -> dict[int, list[dict]]:
    """Problèmes par règle (clé : id interne), niveau « erreur » ou « avertissement »."""
    problems: dict[int, list[dict]] = {r.id: [] for r in rules}
    every_field = set().union(*known_fields.values()) if known_fields else set()
    for r in rules:
        for msg in config_errors(r):
            problems[r.id].append({"niveau": "erreur", "message": msg})
        if r.doc_type == "*":
            fields = every_field
        else:
            fields = known_fields.get(r.doc_type, set()) | set(REQUIRED.get(r.doc_type, []))
        if fields and r.field not in fields:
            problems[r.id].append(
                {
                    "niveau": "avertissement",
                    "message": f"Le champ « {r.field} » n'a jamais été extrait pour ce type de document : "
                    "la règle risque de ne jamais s'appliquer.",
                }
            )
    active = [r for r in rules if r.active]
    for i, r in enumerate(active):
        for o in active[i + 1 :]:
            if r.field != o.field or not (r.doc_type == o.doc_type or "*" in (r.doc_type, o.doc_type)):
                continue
            msg = _incompatible(r, o)
            if msg:
                problems[r.id].append({"niveau": "avertissement", "message": f"{msg} (« {o.name} »)."})
                problems[o.id].append({"niveau": "avertissement", "message": f"{msg} (« {r.name} »)."})
    return problems
