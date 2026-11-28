"""Orchestration : analyse d'un document, mise à jour automatique, rattachement des avenants, vue d'ensemble.

Déclenchement sans toucher au traitement documentaire : à chaque consultation, les documents traités dont le texte
ou les champs ont changé depuis la dernière analyse (empreinte) sont analysés. Une analyse peut aussi être lancée à
la main sur n'importe quel document déjà présent. Les échéances dépendent de la date du jour : recalculées à
chaque lecture à partir des informations enregistrées."""

import datetime as dt
import hashlib
import re
from collections import Counter

from sqlalchemy.orm import Session, selectinload

from app.core.orm import utcnow
from app.features.assistant import filters as flt
from app.features.audit.service import log_action
from app.features.contracts import ai as ai_review
from app.features.contracts import clauses as cl
from app.features.contracts import compliance as co
from app.features.contracts import deadlines as dl
from app.features.contracts import extract as ex
from app.features.contracts import risks as rk
from app.features.contracts import taxonomy as tax
from app.features.contracts import text as tx
from app.features.contracts.models import ContractAnalysis
from app.features.documents.models import Document
from app.features.rules.models import BusinessRule
from app.features.rules.service import parse_date

VERSION = "2"  # à incrémenter quand les règles d'analyse changent : tout est réanalysé
PROCESSED = flt.PROCESSED
MAX_ROWS = 2000


def rules_signature(rules: list) -> str:
    """Règles actives visant les contrats : une règle ajoutée ou modifiée relance la vérification de conformité."""
    return ",".join(
        f"{r.id}:{r.updated_at.isoformat() if r.updated_at else ''}" for r in sorted(rules, key=lambda r: r.id)
    )


def fingerprint(doc: Document, rules_sig: str = "") -> str:
    values = "|".join(f"{f.name}={f.value or ''}" for f in sorted(doc.fields, key=lambda f: f.name))
    raw = f"{VERSION}\n{rules_sig}\n{doc.doc_type}\n{doc.status}\n{values}\n{doc.ocr_text or ''}"
    return hashlib.sha256(raw.encode()).hexdigest()


def is_candidate(doc: Document) -> bool:
    """Documents examinés automatiquement : contrats et types libres pouvant être contractuels (avenant…)."""
    if doc.doc_type in tax.EXCLUDED_TYPES:
        return False
    hint = tx.fold(f"{doc.doc_type} {doc.doc_type_label or ''}")
    return doc.doc_type in ("contrat", "autre", "inconnu") or bool(tax.CONTRACT_TYPE_HINT.search(hint))


def active_rules(db: Session, tid: int) -> list:
    return (
        db.query(BusinessRule)
        .filter(
            BusinessRule.tenant_id == tid, BusinessRule.active.is_(True), BusinessRule.doc_type.in_(["contrat", "*"])
        )
        .all()
    )


def build(doc: Document, rules: list, today: dt.date) -> tuple[tax.Classification, dict]:
    text = doc.ocr_text or ""
    pages = doc.page_starts
    cls = tax.classify(text, doc.doc_type, doc.doc_type_label)
    if cls.kind == "non_contractuel":
        return cls, {"version": VERSION, "classification": cls.__dict__}
    values = flt.values(doc)
    validated = doc.status in flt.VALIDATED
    ident = ex.identify(text, pages, values, validated)
    clauses = cl.analyse(text, pages)
    risks = rk.detect(text, pages, cls.category, ident, clauses)
    warnings = []
    if len(text.strip()) < 200:
        warnings.append("Texte lu très court ou absent : l'analyse repose surtout sur les champs extraits.")
    if not validated:
        warnings.append("Document pas encore validé par un humain : informations à confirmer.")
    result = {
        "version": VERSION,
        "classification": cls.__dict__,
        "identification": ident,
        "clauses": clauses,
        "risks": risks,
        "risk_level": rk.overall(risks),
        "compliance": co.check(text, cls.category, ident, rules, values),
        "warnings": warnings,
        "ai": None,
    }
    return cls, result


def analyze(db: Session, doc: Document, user_id: int | None, rules: list, use_ai: bool = False) -> ContractAnalysis:
    today = dt.date.today()
    cls, result = build(doc, rules, today)
    a = db.query(ContractAnalysis).filter(ContractAnalysis.document_id == doc.id).one_or_none()
    if a is None:
        a = ContractAnalysis(tenant_id=doc.tenant_id, document_id=doc.id)
        db.add(a)
    previous_ai = (a.result or {}).get("ai") if a.result else None
    engine = "local"
    if cls.kind != "non_contractuel":
        if use_ai:
            result["ai"] = ai_review.review(doc.ocr_text or "", doc.doc_type, doc.id)
            engine = "local+ia" if result["ai"]["used"] else "local"
        elif previous_ai and a.fingerprint == fingerprint(doc, rules_signature(rules)):
            result["ai"] = previous_ai  # relecture IA déjà faite sur ce même texte : conservée
    a.kind, a.category, a.subtype, a.complement = cls.kind, cls.category, cls.subtype, cls.complement
    a.confidence = cls.confidence
    a.risk_level = result.get("risk_level", "faible")
    a.fingerprint, a.engine, a.result = fingerprint(doc, rules_signature(rules)), engine, result
    a.analyzed_at, a.analyzed_by = utcnow(), user_id
    if user_id is None and a.status == "verifie" and a.id is not None:
        a.status = "a_verifier"  # le texte ou les champs ont changé : la vérification humaine est à refaire
    db.flush()
    log_action(
        db,
        user_id,
        "contract.analyze",
        "document",
        doc.id,
        {"type": cls.label, "risque": a.risk_level, "moteur": engine, "automatique": user_id is None},
    )
    return a


def sync(db: Session, tid: int) -> None:
    """Analyse les documents nouveaux ou modifiés, puis rattache les documents complémentaires."""
    docs = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.status.in_(PROCESSED))
        .all()
    )
    existing = {a.document_id: a for a in db.query(ContractAnalysis).filter(ContractAnalysis.tenant_id == tid)}
    rules = active_rules(db, tid)
    sig = rules_signature(rules)
    changed = False
    for d in docs:
        a = existing.get(d.id)
        if (a is None and not is_candidate(d)) or (a is not None and a.fingerprint == fingerprint(d, sig)):
            continue
        analyze(db, d, None, rules)
        changed = True
    if changed or any(a.kind == "complementaire" and a.parent_document_id is None for a in existing.values()):
        link_complements(db, tid)
    db.commit()


def _ref(a: ContractAnalysis) -> str:
    v = ((a.result or {}).get("identification") or {}).get("reference", {}).get("value") or ""
    return re.sub(r"[^A-Z0-9]", "", tx.fold(v).upper())


def _party_names(a: ContractAnalysis) -> set[str]:
    parties = ((a.result or {}).get("identification") or {}).get("parties") or []
    return {re.sub(r"\s+", " ", tx.fold(p["name"]).split(",")[0]).strip() for p in parties if p.get("name")}


def match_parent(text: str, parties: set[str], principals: list[tuple[int, str, str, set[str]]], own_id: int):
    """Contrat principal d'un document complémentaire. `principals` : (id, référence normalisée, référence lue,
    parties). Référence citée dans le texte d'abord ; sinon au moins deux parties en commun (à vérifier)."""
    flat = re.sub(r"[^A-Z0-9]", "", tx.fold(text or "").upper())
    for pid, ref, shown, _ in principals:
        if pid != own_id and len(ref) >= 5 and ref in flat:
            return pid, f"Référence du contrat principal citée ({shown})."
    scored = [(len(parties & names), pid) for pid, _, _, names in principals if pid != own_id]
    best = max(scored, default=(0, None))
    if best[0] >= 2:
        return best[1], "Mêmes parties contractantes (aucune référence citée) : rattachement à vérifier."
    return None, None


def link_complements(db: Session, tid: int) -> None:
    """Avenant, annexe… → contrat principal (rattachement manuel jamais remplacé)."""
    analyses = db.query(ContractAnalysis).filter(ContractAnalysis.tenant_id == tid).all()
    principals = [
        (p.document_id, _ref(p), ((p.result or {}).get("identification") or {}).get("reference", {}).get("value"),
         _party_names(p))
        for p in analyses
        if p.kind == "principal"
    ]  # fmt: skip
    for a in analyses:
        if a.kind != "complementaire" or a.link_source == "manuel":
            continue
        parent, reason = match_parent(a.document.ocr_text or "", _party_names(a), principals, a.document_id)
        a.parent_document_id, a.link_source, a.link_reason = parent, "auto" if parent else None, reason


def current_deadlines(a: ContractAnalysis, today: dt.date) -> dict | None:
    ident = (a.result or {}).get("identification")
    if not ident:
        return None
    return dl.track(a.document.ocr_text or "", a.document.page_starts, ident, today)


def _duplicates(analyses: list[ContractAnalysis]) -> set[int]:
    """Copies signalées en double (anomalie « doublon » ouverte) d'un contrat lui-même analysé."""
    ids = {a.document_id for a in analyses}
    return {
        a.document_id
        for a in analyses
        for an in a.document.anomalies
        if an.kind == "doublon" and not an.resolved and an.related_document_id in ids
    }


def row(a: ContractAnalysis, today: dt.date, dup: bool, children: int) -> dict:
    r = a.result or {}
    ident = r.get("identification") or {}
    deadlines = current_deadlines(a, today) or {}
    cls = r.get("classification") or {}
    signed = parse_date((ident.get("signature_date") or {}).get("value"))
    return {
        "id": str(a.document.uuid),
        "filename": a.document.filename,
        "reference": (ident.get("reference") or {}).get("value"),
        "kind": a.kind,
        "category": a.category,
        "category_label": tax.CATEGORY_LABELS.get(a.category, a.category),
        "type_label": cls.get("label"),
        "complement": a.complement,
        "parties": [p["name"].split(",")[0] for p in ident.get("parties", [])][:3],
        "date": signed.isoformat() if signed else None,
        "end_date": (ident.get("end_date") or {}).get("value"),
        "indefinite": bool(ident.get("indefinite")),
        "risk_level": a.risk_level,
        "risks": len(r.get("risks") or []),
        "high_risks": sum(1 for x in r.get("risks") or [] if x["level"] == "eleve"),
        "lifecycle": deadlines.get("lifecycle", "inconnu"),
        "alerts": len(deadlines.get("alerts") or []),
        "next_deadline": deadlines.get("next"),
        "status": a.status,
        "duplicate": dup,
        "children": children,
        "parent": str(a.parent.uuid) if a.parent else None,
        "imported_at": a.document.created_at.isoformat() if a.document.created_at else None,
        "doc_status": a.document.status,
    }


def _month(d: dt.date) -> str:
    return d.strftime("%Y-%m")


def overview(db: Session, tid: int, start: dt.date | None, end: dt.date | None) -> dict:
    sync(db, tid)
    today = dt.date.today()
    analyses = (
        db.query(ContractAnalysis)
        .options(
            selectinload(ContractAnalysis.document).selectinload(Document.anomalies),
            selectinload(ContractAnalysis.parent),
        )
        .filter(ContractAnalysis.tenant_id == tid, ContractAnalysis.kind != "non_contractuel")
        .all()
    )
    dups = _duplicates(analyses)
    children = Counter(a.parent_document_id for a in analyses if a.parent_document_id)
    rows = [row(a, today, a.document_id in dups, children[a.document_id]) for a in analyses]

    def when(r: dict) -> dt.date | None:
        return parse_date(r["date"]) or (parse_date(r["imported_at"][:10]) if r["imported_at"] else None)

    if start or end:
        rows = [r for r in rows if (w := when(r)) and (not start or w >= start) and (not end or w <= end)]
    rows.sort(key=lambda r: r["date"] or r["imported_at"] or "", reverse=True)
    # Indicateurs : contrats principaux (avenants rattachés et doublons exclus pour ne rien compter deux fois)
    main = [r for r in rows if not r["duplicate"] and not (r["kind"] == "complementaire" and r["parent"])]
    levels = Counter(r["risk_level"] for r in main)
    by_cat = Counter(r["category_label"] if r["kind"] == "principal" else "Documents complémentaires" for r in main)
    analysed_by_month = Counter(_month(w) for r in main if (w := when(r)))
    risky_by_month = Counter(_month(w) for r in main if r["risk_level"] != "faible" and (w := when(r)))
    deadlines_by_month: Counter = Counter()
    for a in analyses:
        if a.document_id in dups:
            continue
        for i in (current_deadlines(a, today) or {}).get("items", []):
            if i["date"] and today - dt.timedelta(days=183) <= parse_date(i["date"]) <= today + dt.timedelta(days=366):
                deadlines_by_month[i["date"][:7]] += 1
    months = sorted(set(analysed_by_month) | set(risky_by_month) | set(deadlines_by_month))
    features = _features(analyses, dups, today)
    return {
        "kpis": {
            "total": len(main),
            "at_risk": sum(1 for r in main if r["risk_level"] in ("modere", "eleve")),
            "high": levels["eleve"],
            "deadlines": sum(1 for r in main if r["alerts"]),
            "clear": sum(1 for r in main if r["risk_level"] != "eleve" and not r["alerts"]),
            "to_review": sum(1 for r in main if r["status"] == "a_verifier"),
        },
        "by_category": [{"label": k, "count": v} for k, v in by_cat.most_common()],
        "by_risk": [
            {"level": k, "label": rk.LEVEL_LABELS[k], "count": levels[k]} for k in ("faible", "modere", "eleve")
        ],
        "evolution": [
            {
                "month": m,
                "analysed": analysed_by_month[m],
                "at_risk": risky_by_month[m],
                "deadlines": deadlines_by_month[m],
            }
            for m in months
        ],
        "features": features,
        "rows": rows[:MAX_ROWS],
        "truncated": len(rows) > MAX_ROWS,
        "alert_days": dl.ALERT_DAYS,
    }


def _features(analyses: list[ContractAnalysis], dups: set[int], today: dt.date) -> dict:
    live = [a for a in analyses if a.document_id not in dups]
    ident_ok = clauses = risks = high = alerts = comp_fail = comp_total = 0
    for a in live:
        r = a.result or {}
        ident = r.get("identification") or {}
        keys = ("reference", "signature_date", "subject", "amount", "start_date")
        ident_ok += all((ident.get(k) or {}).get("value") for k in keys) and len(ident.get("parties", [])) >= 2
        clauses += len((r.get("clauses") or {}).get("clauses", []))
        risks += len(r.get("risks") or [])
        high += sum(1 for x in r.get("risks") or [] if x["level"] == "eleve")
        alerts += len((current_deadlines(a, today) or {}).get("alerts", []))
        comp_total += len(r.get("compliance") or [])
        comp_fail += sum(1 for c in r.get("compliance") or [] if c["result"] == "echec")
    return {
        "identified": ident_ok,
        "documents": len(live),
        "clauses": clauses,
        "risks": risks,
        "high_risks": high,
        "alerts": alerts,
        "compliance_checks": comp_total,
        "compliance_failures": comp_fail,
    }


def detail(db: Session, a: ContractAnalysis) -> dict:
    today = dt.date.today()
    r = a.result or {}
    kids = (
        db.query(ContractAnalysis)
        .options(selectinload(ContractAnalysis.document))
        .filter(ContractAnalysis.parent_document_id == a.document_id)
        .all()
    )
    doc = a.document
    return {
        "id": str(doc.uuid),
        "filename": doc.filename,
        "doc_status": doc.status,
        "kind": a.kind,
        "category": a.category,
        "category_label": tax.CATEGORY_LABELS.get(a.category, a.category),
        "complement_label": tax.COMPLEMENTARY_LABELS.get(a.complement or ""),
        "classification": r.get("classification"),
        "identification": r.get("identification"),
        "clauses": r.get("clauses"),
        "clause_labels": cl.CLAUSE_LABELS,
        "risks": r.get("risks") or [],
        "risk_level": a.risk_level,
        "deadlines": current_deadlines(a, today),
        "compliance": r.get("compliance") or [],
        "warnings": r.get("warnings") or [],
        "ai": r.get("ai"),
        "engine": a.engine,
        "status": a.status,
        "analyzed_at": a.analyzed_at.isoformat() if a.analyzed_at else None,
        "automatic": a.analyzed_by is None,
        "reviewed_at": a.reviewed_at.isoformat() if a.reviewed_at else None,
        "review_note": a.review_note,
        "parent": {
            "id": str(a.parent.uuid),
            "filename": a.parent.filename,
            "source": a.link_source,
            "reason": a.link_reason,
        }
        if a.parent
        else None,
        "children": [
            {
                "id": str(k.document.uuid),
                "filename": k.document.filename,
                "label": tax.COMPLEMENTARY_LABELS.get(k.complement or "", "Document complémentaire"),
                "source": k.link_source,
                "reason": k.link_reason,
            }
            for k in kids
        ],
        "summary": summary(a),
    }


def summary(a: ContractAnalysis) -> str:
    r = a.result or {}
    ident = r.get("identification") or {}
    if not ident:
        return "Document non contractuel."
    label = (r.get("classification") or {}).get("label") or "Contrat"
    ref = (ident.get("reference") or {}).get("value")
    parties = " et ".join(p["name"].split(",")[0] for p in ident.get("parties", [])[:2]) or "parties non identifiées"
    risks = r.get("risks") or []
    counts = Counter(x["level"] for x in risks)
    detail_risks = ", ".join(
        f"{counts[k]} {rk.LEVEL_LABELS[k].lower()}" for k in ("eleve", "modere", "faible") if counts[k]
    )
    nclauses = len((r.get("clauses") or {}).get("clauses", []))
    return (
        f"{label}{f' {ref}' if ref else ''} entre {parties}. {nclauses} clause(s) identifiée(s). "
        f"Risque global : {rk.LEVEL_LABELS[a.risk_level].lower()}"
        + (f" ({len(risks)} signal(s) : {detail_risks})." if risks else " (aucun signal).")
        + " Analyse automatique d'aide à la relecture : elle ne remplace pas une vérification juridique."
    )


def report_markdown(db: Session, a: ContractAnalysis) -> str:
    d = detail(db, a)
    ident = d["identification"] or {}
    lines = [
        f"# Synthèse d'analyse — {d['filename']}",
        "",
        d["summary"],
        "",
        f"Analysé le {a.analyzed_at:%d/%m/%Y %H:%M} ({'automatique' if d['automatic'] else 'manuel'}, moteur "
        f"{d['engine']}) · statut : {'vérifié' if d['status'] == 'verifie' else 'à vérifier'}",
        "",
        "## Identification",
    ]
    for key, label in (
        ("reference", "Référence"),
        ("signature_date", "Signature"),
        ("subject", "Objet"),
        ("amount", "Montant"),
        ("start_date", "Début"),
        ("end_date", "Fin"),
        ("duration", "Durée"),
        ("payment_terms", "Paiement"),
    ):
        ev = ident.get(key) or {}
        state = {"trouve": "", "a_verifier": " (à vérifier)", "non_detecte": "non détecté"}.get(ev.get("status"), "")
        lines.append(
            f"- **{label}** : {ev.get('value') or ''}{state}" + (f" — p. {ev['page']}" if ev.get("page") else "")
        )
    lines.append(
        "- **Parties** : "
        + ("; ".join(f"{p['role']} : {p['name']}" for p in ident.get("parties", [])) or "non détectées")
    )
    lines += ["", "## Risques"]
    lines += [
        f"- [{x['level_label']}] {x['title']} — {x['explanation']} Recommandation : {x['recommendation']}"
        + (f" (extrait : « {x['excerpt']} »)" if x.get("excerpt") else "")
        for x in d["risks"]
    ] or ["- Aucun signal."]
    lines += ["", "## Échéances"]
    for i in (d["deadlines"] or {}).get("items", []):
        lines.append(
            f"- {i['label']} : {i['date'] or 'date non identifiée'}" + (" (calculée)" if i["computed"] else "")
        )
    lines += ["", "## Conformité documentaire"]
    names = {"ok": "conforme", "echec": "non conforme", "a_verifier": "à vérifier", "non_verifiable": "non vérifiable"}
    lines += [f"- {c['label']} : {names.get(c['result'], c['result'])} — {c['detail']}" for c in d["compliance"]]
    lines += ["", "_Cette synthèse est une aide à la décision. Elle ne certifie pas la validité juridique du contrat._"]
    return "\n".join(lines)
