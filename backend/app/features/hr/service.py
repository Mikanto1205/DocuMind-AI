"""Vue d'ensemble RH : indicateurs, graphiques, alertes, six piliers et tableau des documents.

Sources : documents traités de l'organisation, analyses des contrats (contrats de travail), anomalies ouvertes et
rapprochements entre documents. Une valeur non calculable est renvoyée à None (« données insuffisantes »).
Confidentialité : noms, matricules et montants individuels réservés à l'administrateur et au superviseur ; les
documents de santé ne sont jamais détaillés."""

import datetime as dt
from collections import Counter, defaultdict

from sqlalchemy.orm import Session, selectinload

from app.features.assistant import filters as flt
from app.features.contracts import service as contracts_service
from app.features.contracts.models import ContractAnalysis
from app.features.contracts.text import date_after
from app.features.documents.models import Document
from app.features.hr import cross
from app.features.hr import people as pp
from app.features.hr import taxonomy as tax
from app.features.rules.service import parse_date

SEE_PEOPLE = ("admin", "superviseur")
ALERT_DAYS = 60
MIN_GROUP = 3  # nombre minimal de bulletins pour montrer un total de paie à un rôle sans accès individuel
LEVEL = {"haute": "eleve", "moyenne": "modere", "basse": "faible", "faible": "faible"}
RANK = {"eleve": 3, "modere": 2, "faible": 1, None: 0}
INCOMPLETE = {"champ_manquant", "document_incomplet", "extraction_vide"}
KIND_LABELS = {
    "champ_manquant": "Information manquante",
    "document_incomplet": "Document incomplet",
    "extraction_vide": "Document illisible",
    "incoherence": "Incohérence",
    "doublon": "Document en double",
    "fraude": "Risque de fraude",
    "montant_anormal": "Montant inhabituel",
    "reconciliation": "Rapprochement",
}
ADVICE = {
    "champ_manquant": "Compléter l'information dans la page Validation à partir du document original.",
    "document_incomplet": "Demander au salarié ou au service concerné un document complété.",
    "extraction_vide": "Vérifier la qualité du scan et relancer le traitement.",
    "incoherence": "Comparer avec le document original et corriger la valeur erronée.",
    "doublon": "Vérifier la copie puis l'écarter : elle ne doit pas être comptée deux fois.",
    "fraude": "Faire vérifier le document par un superviseur avant tout usage.",
}
ANOMALY_GROUP = {
    "contrats": "Contrats",
    "paie": "Paie",
    "presence": "Présences et congés",
    "conges": "Présences et congés",
    "formation": "Formation",
    "evaluation": "Formation",
}


def _doc_date(d: Document, values: dict) -> dt.date | None:
    for key in ("date_de_paiement", "date_de_signature", "date", "date_d_entree", "date_debut"):
        if (v := parse_date(values.get(key))) is not None:
            return v
    if hit := date_after(d.ocr_text or "", r"fait\s+[àa]\s+[^,\n]{2,40},?\s+le", 40):
        return hit[3]
    return d.created_at.date() if d.created_at else None


def overview(db: Session, tid: int, start: dt.date | None, end: dt.date | None, role: str) -> dict:
    today = dt.date.today()
    contracts_service.sync(db, tid)  # contrats de travail analysés et à jour (même mécanisme que la page Contrats)
    analyses = {
        a.document_id: a
        for a in db.query(ContractAnalysis)
        .options(selectinload(ContractAnalysis.document))
        .filter(ContractAnalysis.tenant_id == tid)
    }
    docs = (
        db.query(Document)
        .options(selectinload(Document.fields), selectinload(Document.anomalies))
        .filter(Document.tenant_id == tid, Document.status.in_(flt.PROCESSED))
        .order_by(Document.created_at.desc())
        .all()
    )

    # 1. Documents RH et personnes concernées
    hr_docs: list[cross.HrDoc] = []
    meta: dict[int, dict] = {}
    records = []
    for d in docs:
        values = flt.values(d)
        a = analyses.get(d.id)
        cls = tax.classify(
            d.doc_type, d.doc_type_label, d.filename, d.ocr_text or "", values, a.category if a else None
        )
        if cls is None:
            continue
        h = cross.HrDoc(d.id, str(d.uuid), d.filename, cls.category, cls.label, d.ocr_text or "", values)
        hr_docs.append(h)
        meta[d.id] = {"doc": d, "values": values, "date": _doc_date(d, values), "analysis": a}
        if cls.category in tax.EMPLOYEE_CATEGORIES:
            records.append((d.id, pp.identity(d.ocr_text or "", values)))
    people = pp.merge(records)
    person_of = {doc_id: p.key for p in people for doc_id in p.documents}
    for h in hr_docs:
        h.person = person_of.get(h.id)
    see = role in SEE_PEOPLE
    order = {p.key: i + 1 for i, p in enumerate(sorted(people, key=lambda p: p.key))}

    def who(key: str | None, category: str | None = None) -> str | None:
        if not key:
            return None
        if category in tax.RESTRICTED or not see:
            return f"Salarié n°{order[key]} (nom masqué)"
        return next(p.name for p in people if p.key == key)

    comparisons = cross.compare(hr_docs)
    gaps_by_doc: dict[str, list[dict]] = defaultdict(list)
    masked_salary = {
        "concorde": "Le salaire de base du bulletin correspond à celui du contrat (montants masqués pour votre rôle).",
        "explique": "L'écart entre le contrat et le bulletin s'explique par le prorata d'un mois incomplet "
        "(montants masqués pour votre rôle).",
        "ecart": "Le salaire du bulletin diffère de celui du contrat (montants masqués pour votre rôle).",
    }
    for c in comparisons:
        c["person"] = who(c["person"])
        if c["kind"] == "salaire" and not see:  # salaires individuels : jamais montrés à l'auditeur
            c["explanation"] = masked_salary[c["status"]]
        if c["status"] == "ecart":
            # Attestation datée avant l'entrée : seule l'attestation est en cause, pas les documents comparés
            refs = c["documents"][:1] if c["kind"] == "attestation" else c["documents"]
            for ref in refs:
                gaps_by_doc[ref["id"]].append(c)

    # 2. Contrats de travail (analyse des contrats)
    work_contracts = []
    for h in hr_docs:
        a = meta[h.id]["analysis"]
        if h.category != "contrats" or a is None or a.kind == "non_contractuel":
            continue
        if any(an.kind == "doublon" and not an.resolved for an in meta[h.id]["doc"].anomalies):
            continue
        dl = contracts_service.current_deadlines(a, today) or {}
        ident = (a.result or {}).get("identification") or {}
        parties = ident.get("parties") or []
        employer = next((p["name"] for p in parties if "employeur" in p["role"].lower()), None)
        essentials = next(
            (c for c in (a.result or {}).get("compliance", []) if c["label"] == "Informations essentielles"), None
        )
        trial = next((i for i in dl.get("items", []) if i["kind"] == "essai"), None)
        work_contracts.append(
            {
                "id": h.uuid,
                "reference": (ident.get("reference") or {}).get("value"),
                "type": a.subtype or h.label,
                "employee": who(h.person),
                "employer": employer,
                "start": (ident.get("start_date") or {}).get("value"),
                "end": (ident.get("end_date") or {}).get("value"),
                "indefinite": bool(ident.get("indefinite")),
                "duration": (ident.get("duration") or {}).get("value"),
                "trial_end": trial["date"] if trial else None,
                "in_trial": bool(trial and trial["days_left"] is not None and trial["days_left"] >= 0),
                "lifecycle": dl.get("lifecycle", "inconnu"),
                "risk_level": a.risk_level,
                "essentials": essentials,
                "alerts": dl.get("alerts", []),
                "deadlines": dl.get("items", []),
                "person_key": h.person,
            }
        )

    # 3. Lignes du tableau (filtrées par période sur la date du document)
    rows = []
    for h in hr_docs:
        m = meta[h.id]
        d, when = m["doc"], m["date"]
        if (start and (not when or when < start)) or (end and (not when or when > end)):
            continue
        open_an = [an for an in d.anomalies if not an.resolved]
        gaps = gaps_by_doc.get(h.uuid, [])
        level = max(
            [LEVEL.get(an.severity, "modere") for an in open_an] + [g["level"] for g in gaps],
            key=RANK.get,
            default=None,
        )
        verdict = "anomalie" if open_an else "a_verifier" if gaps or d.status not in flt.VALIDATED else "conforme"
        reasons = [f"{KIND_LABELS.get(an.kind, an.kind)} : {an.message}" for an in open_an]
        reasons += [f"{g['title']} : {g['explanation']}" for g in gaps]
        if d.status not in flt.VALIDATED:
            reasons.append("Données pas encore validées par un humain.")
        rows.append(
            {
                "id": h.uuid,
                "name": m["values"].get("reference") or d.filename,
                "filename": d.filename,
                "type": h.label,
                "category": h.category,
                "category_label": tax.LABELS[h.category],
                "employee": who(h.person, h.category),
                "date": when.isoformat() if when else None,
                "verdict": verdict,
                "level": level,
                "status": d.status,
                "reasons": reasons,
                "restricted": h.category in tax.RESTRICTED,
            }
        )
    in_period = {r["id"] for r in rows}
    period_docs = [h for h in hr_docs if h.uuid in in_period]

    # 4. Alertes (anomalies ouvertes, échéances proches, écarts entre documents), du plus grave au moins grave
    alerts = []
    for h in period_docs:
        if h.category in tax.RESTRICTED:
            continue
        for an in meta[h.id]["doc"].anomalies:
            if an.resolved:
                continue
            alerts.append(
                {
                    "type": KIND_LABELS.get(an.kind, an.kind),
                    "level": LEVEL.get(an.severity, "modere"),
                    "title": f"{KIND_LABELS.get(an.kind, an.kind)} — {h.label}",
                    "explanation": an.message,
                    "recommendation": ADVICE.get(an.kind, "Vérifier le document original."),
                    "document": {"id": h.uuid, "filename": h.filename},
                    "employee": who(h.person),
                    "source": "Contrôle du document",
                }
            )
    for c in work_contracts:
        for al in c["alerts"]:
            alerts.append(
                {
                    "type": "Échéance",
                    "level": "modere" if al["days_left"] <= 30 else "faible",
                    "title": f"{al['label']} dans {al['days_left']} jour(s)",
                    "explanation": f"{al['label']} le {parse_date(al['date']):%d/%m/%Y}"
                    + (f" ({al['note']})" if al.get("note") else "")
                    + ".",
                    "recommendation": "Préparer la décision (confirmation, renouvellement ou fin) avant cette date.",
                    "document": {"id": c["id"], "filename": c["reference"] or "Contrat de travail"},
                    "employee": c["employee"],
                    "source": "Suivi des échéances",
                }
            )
    for g in comparisons:
        if g["status"] == "ecart":
            alerts.append(
                {
                    "type": "Écart entre documents",
                    "level": g["level"],
                    "title": g["title"],
                    "explanation": g["explanation"],
                    "recommendation": g["recommendation"],
                    "document": g["documents"][0] | {"filename": g["documents"][0]["filename"]},
                    "employee": g["person"],
                    "source": "Analyse croisée",
                }
            )
    alerts.sort(key=lambda a: -RANK[a["level"]])

    # 5. Indicateurs
    slips = [(h, cross.payslip(h.text, h.values)) for h in period_docs if h.category == "paie"]
    payroll: dict[str, float] = defaultdict(float)
    payroll_months: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for _, p in slips:
        if p["gross"]:
            cur = p["currency"] or "devise non précisée"
            payroll[cur] += p["gross"]
            if month := cross.month_of(p["period"], p["paid_on"]):
                payroll_months[cur][month] += p["gross"]
    main_cur = max(payroll, key=payroll.get, default=None)
    # Total sur moins de MIN_GROUP bulletins : il révélerait un salaire individuel → jamais envoyé à un rôle sans accès
    hide_pay = not see and len(slips) < MIN_GROUP
    incomplete = sum(
        1 for h in period_docs if any(an.kind in INCOMPLETE and not an.resolved for an in meta[h.id]["doc"].anomalies)
    )
    gaps = sum(1 for c in comparisons if c["status"] == "ecart")
    open_anomalies = sum(1 for h in period_docs for an in meta[h.id]["doc"].anomalies if not an.resolved)

    # Effectif par mois : entrée (contrat, attestation…) et fin de contrat ; personnes sans date d'entrée exclues
    spans = []
    for p in people:
        c = next((w for w in work_contracts if w["person_key"] == p.key), None)
        s = parse_date((c or {}).get("start")) or parse_date(p.entry)
        e = parse_date((c or {}).get("end")) if c and not c["indefinite"] else None
        if s:
            spans.append((s, e))
    headcount = []
    if spans:
        first = min(s for s, _ in spans).replace(day=1)
        m = max(first, (today.replace(day=1) - dt.timedelta(days=330)).replace(day=1))
        while m <= today:
            nxt = (m.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
            headcount.append(
                {"month": m.strftime("%Y-%m"), "count": sum(1 for s, e in spans if s < nxt and (e is None or e >= m))}
            )
            m = nxt
    trend = None
    if len(headcount) >= 2 and headcount[-2]["count"]:
        trend = round(100 * (headcount[-1]["count"] - headcount[-2]["count"]) / headcount[-2]["count"])

    departments = Counter(p.department or "Non renseigné" for p in people)
    types = Counter(
        next((w["type"] for w in work_contracts if w["person_key"] == p.key), None)
        or p.contract_type
        or "Non renseigné"
        for p in people
    )
    anomaly_groups = Counter(
        ANOMALY_GROUP.get(h.category, "Autres")
        for h in period_docs
        for an in meta[h.id]["doc"].anomalies
        if not an.resolved
    )
    anomaly_groups.update({"Écarts": gaps} if gaps else {})
    calendar = sorted(
        (
            {
                "label": i["label"],
                "date": i["date"],
                "days_left": i["days_left"],
                "employee": c["employee"],
                "contract": c["reference"] or c["type"],
                "id": c["id"],
                "computed": i["computed"],
            }
            for c in work_contracts
            for i in c["deadlines"]
            if i["date"] and i["days_left"] is not None and i["days_left"] >= 0
        ),
        key=lambda x: x["days_left"],
    )

    def masked(v):
        return v if see else None

    return {
        "can_see_people": see,
        "kpis": {
            "headcount": len(people) or None,
            "headcount_trend": trend,
            "active_contracts": sum(1 for c in work_contracts if c["lifecycle"] == "actif") if work_contracts else None,
            "expiring": sum(1 for c in work_contracts if c["alerts"]) if work_contracts else None,
            "anomalies": open_anomalies + gaps,
            "anomalies_detail": {"controles": open_anomalies, "ecarts": gaps},
            "payroll": {
                "amount": None if hide_pay else payroll[main_cur],
                "currency": main_cur,
                "slips": len(slips),
                "masked": hide_pay,
            }
            if main_cur
            else None,
            "incomplete": incomplete,
            "documents": len(rows),
        },
        "charts": {
            "departments": [{"label": k, "count": v} for k, v in departments.most_common()],
            "departments_known": any(p.department for p in people),
            "contract_types": [{"label": k, "count": v} for k, v in types.most_common()],
            "headcount": headcount,
            "payroll": [{"month": m, "amount": v} for m, v in sorted(payroll_months.get(main_cur, {}).items())]
            if main_cur and not hide_pay
            else [],
            "payroll_currency": main_cur,
            "anomalies": [{"label": k, "count": v} for k, v in anomaly_groups.most_common()],
            "calendar": calendar[:8],
        },
        "alerts": alerts,
        "comparisons": comparisons,
        "pillars": {
            "staff": [
                {
                    "name": who(p.key),
                    "matricule": masked(p.matricule),
                    "function": p.function,
                    "department": p.department,
                    "contract_type": next(
                        (w["type"] for w in work_contracts if w["person_key"] == p.key), p.contract_type
                    ),
                    "entry": p.entry,
                    "in_trial": any(w["in_trial"] for w in work_contracts if w["person_key"] == p.key),
                    "documents": len(p.documents),
                }
                for p in sorted(people, key=lambda p: order[p.key])
            ],
            # Candidatures distinctes (une copie signalée en double n'est pas un second candidat)
            "candidates": sum(
                1
                for h in period_docs
                if h.category == "recrutement"
                and not any(an.kind == "doublon" and not an.resolved for an in meta[h.id]["doc"].anomalies)
            ),
            "contracts": [{k: v for k, v in c.items() if k != "person_key"} for c in work_contracts],
            "payslips": [
                {
                    "id": h.uuid,
                    "filename": h.filename,
                    "employee": who(h.person),
                    "period": p["period"],
                    "currency": p["currency"],
                    "base": masked(p["base"]),
                    "gross": masked(p["gross"]),
                    "net": masked(p["net"]),
                    "deductions": masked(p["deductions"]),
                    "bonuses": p["bonuses"] if see else [],
                    "prorata_days": p["prorata_days"],
                }
                for h, p in slips
            ],
            "attendance": [r for r in rows if r["category"] in ("presence", "conges")],
            "training": [r for r in rows if r["category"] in ("formation", "evaluation")],
        },
        "categories": [
            {"key": k, "label": label, "priority": prio, "count": sum(1 for r in rows if r["category"] == k)}
            for k, label, prio, _ in tax.CATEGORIES
        ],
        "rows": rows,
        "alert_days": ALERT_DAYS,
    }
