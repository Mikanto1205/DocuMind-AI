"""5. Conformité documentaire : informations essentielles, cohérence des dates et des montants, parties,
signatures et règles métier configurées dans DocuMind (type « contrat »).

Résultats : ok, echec, a_verifier, non_verifiable. Il s'agit d'une conformité documentaire et par rapport aux règles
configurées : aucun contrat n'est déclaré juridiquement valide ou invalide."""

import re

from app.features.contracts import text as tx
from app.features.rules.service import check_rule, parse_date

PCT_AMOUNT = re.compile(r"(\d{1,3})\s*%[^.;]{0,60}?soit\s+(\d[\d   .]*\d)", re.I)


def _c(label, result, detail):
    return {"label": label, "result": result, "detail": detail}


def check(text: str, category: str, ident: dict, rules: list, values: dict) -> list[dict]:
    out = []
    essentials = {
        "référence": ident["reference"],
        "objet": ident["subject"],
        "date de signature": ident["signature_date"],
        "date de début": ident["start_date"],
    }
    if category != "confidentialite":
        essentials["montant"] = ident["amount"]
    missing = [k for k, ev in essentials.items() if not ev.get("value")]
    uncertain = [k for k, ev in essentials.items() if ev.get("value") and ev.get("status") == "a_verifier"]
    out.append(
        _c(
            "Informations essentielles",
            "echec" if missing else "a_verifier" if uncertain else "ok",
            (f"Non détecté(es) : {', '.join(missing)}. " if missing else "")
            + (f"À vérifier : {', '.join(uncertain)}." if uncertain else "")
            or "Référence, objet, signature, début" + (", montant" if "montant" in essentials else "") + " identifiés.",
        )
    )

    start, end = parse_date(ident["start_date"].get("value")), parse_date(ident["end_date"].get("value"))
    signed = parse_date(ident["signature_date"].get("value"))
    if start and end:
        ok = end >= start
        out.append(
            _c(
                "Cohérence des dates",
                "ok" if ok else "echec",
                f"Du {start:%d/%m/%Y} au {end:%d/%m/%Y}." if ok else "La fin précède le début.",
            )
        )
    elif start and ident.get("indefinite"):
        out.append(_c("Cohérence des dates", "ok", f"Début le {start:%d/%m/%Y}, durée indéterminée."))
    else:
        out.append(_c("Cohérence des dates", "non_verifiable", "Date de début ou de fin non identifiée."))
    if signed and start and signed > start:
        out.append(
            _c(
                "Signature avant la prise d'effet",
                "a_verifier",
                f"Signé le {signed:%d/%m/%Y}, après la prise d'effet du {start:%d/%m/%Y}.",
            )
        )

    total = next((a for a in ident["amounts"] if a["main"]), None)
    m = PCT_AMOUNT.search(text)
    if total and m:
        pct, part = int(m.group(1)), tx.to_number(m.group(2))
        expected = total["value"] * pct / 100
        ok = part is not None and abs(part - expected) <= max(1, expected * 0.005)
        out.append(
            _c(
                "Cohérence des montants",
                "ok" if ok else "echec",
                f"{pct} % de {total['value']:,.0f} = {expected:,.0f} ; le contrat indique {part:,.0f}.".replace(
                    ",", " "
                ),
            )
        )
    elif total:
        currencies = {a["currency"] for a in ident["amounts"]}
        out.append(
            _c(
                "Cohérence des montants",
                "ok" if len(currencies) == 1 else "a_verifier",
                "Une seule devise dans le contrat."
                if len(currencies) == 1
                else f"Plusieurs devises : {', '.join(sorted(currencies))}.",
            )
        )
    else:
        out.append(_c("Cohérence des montants", "non_verifiable", "Aucun montant principal identifié."))

    named = [p for p in ident["parties"] if p.get("name")]
    out.append(
        _c(
            "Identification des parties",
            "ok" if len(named) >= 2 else "echec",
            " ; ".join(f"{p['role']} : {p['name']}" for p in named[:4]) or "Aucune partie identifiée.",
        )
    )

    plain = tx.fold(text)
    zones = len(re.findall(r"\bsignature\b", plain))
    if zones == 0 and "lu et approuve" not in plain:
        out.append(_c("Signatures attendues", "echec", "Aucun emplacement de signature dans le texte lu."))
    else:
        expected = max(2, len(named))
        out.append(
            _c(
                "Signatures attendues",
                "a_verifier",
                f"{zones} emplacement(s) de signature pour {expected} partie(s). Une signature manuscrite ne se "
                "lit pas dans le texte : à contrôler sur le document original.",
            )
        )

    applied = 0
    for rule in rules:
        res = check_rule(rule, "contrat", values)
        if res["outcome"] in ("non_applicable",):
            continue
        applied += 1
        result = {
            "respectee": "ok",
            "non_respectee": "echec",
            "champ_absent": "non_verifiable",
            "donnees_insuffisantes": "non_verifiable",
        }.get(res["outcome"], "a_verifier")
        out.append(_c(f"Règle « {rule.name} »", result, res["explanation"]))
    if not applied:
        out.append(_c("Règles internes", "non_verifiable", "Aucune règle métier active ne vise les contrats."))
    return out
