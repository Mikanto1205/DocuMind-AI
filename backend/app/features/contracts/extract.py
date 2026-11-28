"""1. Extraction et identification : référence, signature, parties, objet, montant, dates, durée, paiement.

Deux sources, jamais confondues : le champ extrait par le traitement (validé ou non par un humain) et le texte du
contrat (avec extrait et page). Quand elles divergent, l'information passe « à vérifier » et l'écart est expliqué :
une valeur validée par un humain est retenue, sinon celle du texte, qui reste la source."""

import datetime as dt
import re

from app.features.contracts import text as tx
from app.features.contracts.text import Evidence
from app.features.rules.service import parse_date, to_number

FIELD_NAMES = {
    "reference": ("reference", "reference_du_contrat", "numero_contrat", "numero_du_contrat", "ref", "numero"),
    "signature": ("date_de_signature", "date_signature", "signe_le", "fait_le"),
    "objet": ("objet", "objet_du_contrat"),
    "montant": ("montant", "montant_total", "prix", "montant_ttc", "loyer", "salaire", "remuneration"),
    "debut": ("date_debut", "date_de_debut", "date_d_effet", "date_effet", "prise_d_effet"),
    "fin": ("date_fin", "date_de_fin", "date_d_expiration", "echeance"),
}
ROLE_FIELD = re.compile(
    r"^(?:le|la|l)_?(fournisseur|client|prestataire|employeur|salarie|bailleur|preneur|locataire|"
    r"vendeur|acheteur|acquereur|preteur|emprunteur|assureur|assure|transporteur|donneur_d_ordre|"
    r"sous_traitant|mandant|mandataire|partenaire|distributeur|cedant|cessionnaire)$"
)
REFERENCE = re.compile(
    r"(?:r[ée]f[ée]rence(?:\s+du\s+contrat)?|contrat\s+n[°o]|n[°o]\s+(?:de|du)\s+contrat|r[ée]f\.)\s*[:#]?\s*"
    r"([A-Z0-9][A-Z0-9/_.-]{3,30}\d)",
    re.I,
)
SIGNATURE = r"date\s+de\s+signature\s*:?|sign[ée]\s+le|fait\s+[àa]\s+[^,\n]{2,40},?\s+le"
START = "|".join(
    (
        r"prend\s+effet\s+(?:le|[àa]\s+compter\s+du)",
        r"[àa]\s+compter\s+du",
        r"date\s+de\s+d[ée]but[^:\n]{0,30}:?",
        r"entre\s+en\s+vigueur\s+le",
        r"commence(?:ra)?\s+le",
        r"fix[ée]e\s+au",
    )
)
END = "|".join(
    (
        r"jusqu.au",
        r"prend(?:ra)?\s+fin\s+le",
        r"date\s+de\s+fin[^:\n]{0,20}:?",
        r"expire(?:ra)?\s+le",
        r"se\s+terminera\s+le",
        r"[ée]ch[ée]ance\s+du\s+contrat\s*:?",
    )
)
PAYMENT = re.compile(
    r"paiement|payable|acompte|r[èe]glement\s+(?:des|du|de\s+la)|versement|factur[ée]|loyer\s+mensuel|"
    r"mensuellement|[àa]\s+\d+\s+jours",
    re.I,
)
AMOUNT_CONTEXT = re.compile(
    r"montant\s+total|prix|r[ée]mun[ée]ration|salaire|loyer|redevance|honoraires|forfait|"
    r"co[uû]t\s+total|somme\s+de",
    re.I,
)
PARTY_LINE = re.compile(r"^\s*(?:\d[.)]\s*)?((?:L[ea]|L['’])\s?[A-Za-zÀ-ÿ’' -]{3,30}?)\s*:\s*([^,\n]{3,90})", re.M)
DESIGNATED = re.compile(
    r"ci[- ]apr[èe]s\s+(?:d[ée]nomm[ée]e?s?|d[ée]sign[ée]e?s?)?\s*[«\"“]\s*([^»\"”]{2,40})\s*[»\"”]", re.I
)


def _field(values: dict, key: str) -> tuple[str, str] | None:
    for name in FIELD_NAMES[key]:
        if values.get(name):
            return name, values[name]
    return None


def _same_date(a: str | None, b: dt.date | None) -> bool:
    return bool(a and b and parse_date(a) == b)


def _merge(field: tuple[str, str] | None, text_ev: Evidence | None, validated: bool, same) -> Evidence:
    """Combine champ extrait et texte. `same(champ, texte)` dit si les deux valeurs concordent."""
    if field and text_ev and text_ev.value is not None:
        if same(field[1], text_ev):
            text_ev.note = f"Concorde avec le champ extrait « {field[0]} »."
            return text_ev
        keep = field[1] if validated else text_ev.value
        return Evidence(
            value=keep,
            source="champ" if validated else "texte",
            status="a_verifier",
            excerpt=text_ev.excerpt,
            offset=text_ev.offset,
            page=text_ev.page,
            confidence=0.5,
            note=f"Contradiction : champ extrait « {field[1]} », texte du contrat « {text_ev.value} ». "
            + ("Valeur validée par un humain conservée." if validated else "Valeur du texte retenue."),
        )
    if field:
        return Evidence(
            value=field[1],
            source="champ",
            status="trouve" if validated else "a_verifier",
            confidence=0.9 if validated else 0.6,
            note="Champ extrait"
            + (
                " et validé par un humain."
                if validated
                else ", non encore validé ; aucun passage du texte ne le confirme."
            ),
        )
    return text_ev


def reference(text: str, pages, values: dict, validated: bool) -> Evidence:
    m = REFERENCE.search(text)
    ev = tx.found(text, pages, m.start(), m.end(), m.group(1), 0.85) if m else None
    merged = _merge(
        _field(values, "reference"),
        ev,
        validated,
        lambda a, e: re.sub(r"\W", "", a).upper() == re.sub(r"\W", "", e.value).upper(),
    )
    return merged or tx.missing("Aucune référence (« Référence : », « Contrat n° ») dans le document.")


def _date_ev(text, pages, pattern, label) -> Evidence | None:
    hit = tx.date_after(text, pattern)
    if not hit:
        return None
    m, s, e, d = hit
    return tx.found(text, pages, m.start(), e, d.isoformat(), 0.8, note=f"{label} : « {text[m.start() : e].strip()} »")


def signature_date(text, pages, values, validated) -> Evidence:
    ev = _date_ev(text, pages, SIGNATURE, "Date de signature")
    if ev is None:  # date portée dans le bloc des signatures (« SIGNATURES … Date : 12/11/2026 »)
        block = re.search(r"^\s*signatures?\b", text, re.I | re.M)
        if block and (hit := tx.date_after(text[block.start() :], r"\bdate\s*:", 40)):
            m, s, e, d = hit
            ev = tx.found(
                text,
                pages,
                block.start() + m.start(),
                block.start() + e,
                d.isoformat(),
                0.75,
                note="Date portée dans le bloc des signatures.",
            )
    merged = _merge(_field(values, "signature"), ev, validated, lambda a, e: _same_date(a, parse_date(e.value)))
    return merged or tx.missing(
        "Aucune date de signature explicite (« signé le », « fait à …, le », « Date de signature »)."
    )


def start_date(text, pages, values, validated) -> Evidence:
    ev = _date_ev(text, pages, START, "Prise d'effet")
    merged = _merge(_field(values, "debut"), ev, validated, lambda a, e: _same_date(a, parse_date(e.value)))
    return merged or tx.missing("Aucune date de début (« prend effet le », « à compter du ») dans le document.")


def end_date(text, pages, values, validated, indefinite: bool) -> Evidence:
    ev = _date_ev(text, pages, END, "Fin")
    if indefinite and not ev:
        return Evidence(
            value=None, source="texte", status="trouve", note="Contrat à durée indéterminée : pas de date de fin."
        )
    field = _field(values, "fin")
    if indefinite and field and not ev:
        field = None  # une « date de fin » extraite d'un CDI est une erreur d'extraction, pas une échéance
    merged = _merge(field, ev, validated, lambda a, e: _same_date(a, parse_date(e.value)))
    return merged or tx.missing("Aucune date de fin (« jusqu'au », « prend fin le ») dans le document.")


def duration(text, pages) -> tuple[Evidence, int | None, bool]:
    if m := tx.INDEFINITE.search(text):
        return tx.found(text, pages, m.start(), m.end(), "Durée indéterminée", 0.9), None, True
    if m := tx.DURATION.search(text):
        months = tx.duration_months(m)
        if months:
            label = f"{months // 12} an(s)" if months % 12 == 0 else f"{months} mois"
            return tx.found(text, pages, m.start(), m.end(), label, 0.85), months, False
    return tx.missing("Aucune durée explicite dans le document."), None, False


def parties(text: str, pages, values: dict) -> list[dict]:
    """Parties lues dans le bloc « Entre les soussignés » (rôle : nom) ; à défaut, champs extraits par rôle."""
    end = re.search(r"il a [ée]t[ée] convenu|article\s+(1|premier)\b|pr[ée]ambule", text, re.I)
    block_end = end.start() if end else min(len(text), 1500)
    found = []
    for m in PARTY_LINE.finditer(text[:block_end]):
        role = re.sub(r"\s+", " ", m.group(1)).strip()
        if re.search(r"r[ée]f[ée]rence|date|objet|page|signature", role, re.I):
            continue
        name = m.group(2).strip()
        ev = tx.found(text, pages, m.start(2), m.end(2), name, 0.85)
        found.append({"role": role.replace("’", "'"), "name": name, "evidence": ev.dict()})
    if found:
        return found
    for k, v in values.items():
        r = ROLE_FIELD.match(k)
        if r and v:
            name = v.split(",")[0].strip()
            found.append(
                {
                    "role": r.group(1).replace("_", " ").capitalize(),
                    "name": name,
                    "evidence": Evidence(
                        value=name, source="champ", status="a_verifier", confidence=0.6, note=f"Champ extrait « {k} »"
                    ).dict(),
                }
            )
    if not found and (raw := values.get("parties")):
        found.append(
            {
                "role": "Parties",
                "name": raw,
                "evidence": Evidence(
                    value=raw, source="champ", status="a_verifier", confidence=0.5, note="Champ extrait « parties »"
                ).dict(),
            }
        )
    return found


def subject(text, pages, values, validated) -> Evidence:
    heading = r"objet|engagement(?:\s+et\s+fonction)?|mission|d[ée]signation"
    m = re.search(
        rf"article\s+(?:\d+|premier)\s*[—–:-]?\s*(?:{heading})\b[^\n]*\n(.{{20,400}}?)(?:\.\s|\n\s*article)",
        text,
        re.I | re.S,
    )
    if not m:
        m = re.search(r"\bobjet\s*:\s*(.{10,300}?)(?:\.\s|\n)", text, re.I)
    ev = tx.found(text, pages, m.start(1), m.end(1), re.sub(r"\s+", " ", m.group(1)).strip(), 0.8) if m else None
    field = _field(values, "objet")
    if ev and field and tx.fold(field[1])[:30].strip() not in tx.fold(ev.value):
        # Formulations différentes : le passage du contrat fait foi ; l'écart est signalé, sans gravité
        ev.note = f"Le champ extrait « objet » diffère du texte (« {field[1][:60]}… ») : à corriger dans Validation."
        return ev
    merged = _merge(field, ev, validated, lambda a, e: True)
    return merged or tx.missing("Aucun objet du contrat identifié.")


def amounts(text: str, pages) -> list[dict]:
    out = []
    for m in tx.AMOUNT.finditer(text):
        value, cur = tx.amount_of(m)
        if value is None:
            continue
        before = text[max(0, m.start() - 120) : m.start()]
        out.append(
            {
                "value": value,
                "currency": cur,
                "main": bool(AMOUNT_CONTEXT.search(before)),
                "evidence": tx.found(text, pages, m.start(), m.end(), text[m.start() : m.end()], 0.8).dict(),
            }
        )
    return out


def main_amount(text, pages, values, validated, found: list[dict]) -> Evidence:
    main = next((a for a in found if a["main"]), found[0] if found else None)
    ev = None
    if main:
        e = main["evidence"]
        ev = Evidence(
            value=f"{main['value']:,.2f}".replace(",", " ").replace(".00", "") + f" {main['currency']}",
            source="texte",
            status="trouve" if main["main"] else "a_verifier",
            excerpt=e["excerpt"],
            offset=e["offset"],
            page=e["page"],
            confidence=0.85 if main["main"] else 0.5,
            note=None if main["main"] else "Montant trouvé sans libellé explicite (prix, montant total…).",
        )
    field = _field(values, "montant")
    merged = _merge(
        field,
        ev,
        validated,
        lambda a, e: main is not None and to_number(a) is not None and abs(to_number(a) - main["value"]) < 1,
    )
    return merged or tx.missing("Aucun montant avec devise dans le document.")


def payment_terms(text, pages) -> Evidence:
    for s, e in tx.sentences(text):
        if PAYMENT.search(text[s:e]):
            sentence = re.sub(r"\s+", " ", text[s:e]).strip()
            return tx.found(text, pages, s, e, sentence[:300], 0.75)
    return tx.missing("Aucune modalité de paiement décrite.")


def identify(text: str, pages, values: dict, validated: bool) -> dict:
    dur, months, indefinite = duration(text, pages)
    found_amounts = amounts(text, pages)
    return {
        "reference": reference(text, pages, values, validated).dict(),
        "signature_date": signature_date(text, pages, values, validated).dict(),
        "parties": parties(text, pages, values),
        "subject": subject(text, pages, values, validated).dict(),
        "amount": main_amount(text, pages, values, validated, found_amounts).dict(),
        "amounts": found_amounts[:12],
        "start_date": start_date(text, pages, values, validated).dict(),
        "end_date": end_date(text, pages, values, validated, indefinite).dict(),
        "duration": dur.dict(),
        "duration_months": months,
        "indefinite": indefinite,
        "payment_terms": payment_terms(text, pages).dict(),
    }
