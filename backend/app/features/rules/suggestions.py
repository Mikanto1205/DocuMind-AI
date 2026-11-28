"""Suggestions de règles métier : analyse automatique des documents, décisions humaines, application ponctuelle.

Moteur actuel : règles fixes (« regles »), sans IA générative ni appel externe. Il exploite les corrections
humaines, les champs habituellement renseignés, les formats récurrents et les montants inhabituels. Un autre
moteur (Groq, par exemple) pourrait s'ajouter à DETECTORS sans changer les décisions ni l'interface.

Garanties :
- une suggestion n'est jamais appliquée ni activée sans décision d'un administrateur ;
- pas de suggestion si une règle équivalente existe, une seule suggestion par règle (clé type:champ:contrôle) ;
- une suggestion refusée n'est plus proposée ; trop de refus pour une même source et un même type la mettent
  en sommeil ;
- aucun seuil n'est inventé : un contrôle de montant est proposé sans valeur, à définir par l'utilisateur ;
- les journaux ne contiennent ni valeur de document ni donnée personnelle (noms de champs et compteurs seuls)."""

import datetime as dt
import logging
import statistics
from collections import Counter
from types import SimpleNamespace

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.features.documents.models import Document
from app.features.rules.models import BusinessRule, RuleSuggestion
from app.features.rules.service import REQUIRED, check_rule, describe, to_number

log = logging.getLogger("documind.rules.suggestions")

DONE = ("valide", "integre")
MIN_HISTORY = 5  # documents validés du même type nécessaires pour parler d'« habitude »
MIN_CORRECTIONS = 3
FORMAT_SHARE = 0.8
PRESENT_SHARE = 0.9
SLEEP_AFTER_REFUSALS = 3  # refus d'une même source pour un même type, sans aucune acceptation
EQUIVALENT = {"lt": "lte", "lte": "lte", "gt": "gte", "gte": "gte"}
SOURCES = {
    "corrections": "Corrections humaines",
    "champ_manquant": "Champ habituellement renseigné",
    "format": "Format récurrent",
    "montant": "Montant inhabituel",
}


def _key(doc_type: str, field: str, operator: str) -> str:
    return f"{doc_type}:{field}:{EQUIVALENT.get(operator, operator)}"


def _filled(v) -> bool:
    return bool((v or "").strip())


def _history(db: Session, doc: Document) -> list[Document]:
    return (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(
            Document.tenant_id == doc.tenant_id,
            Document.doc_type == doc.doc_type,
            Document.status.in_(DONE),
            Document.id != doc.id,
        )
        .all()
    )


# ─────────────────────────────── Détection (règles fixes) ───────────────────────────────
# Chaque détecteur renvoie des propositions : dict(name, field, operator, value, severity, needs_value, source,
# reason, evidence). Aucune n'est enregistrée ici.


def _corrections(doc: Document, history: list[Document]) -> list[dict]:
    """Champ laissé vide par l'extraction puis rempli par un humain, sur plusieurs documents validés."""
    counts: Counter = Counter()
    for d in [*history, doc] if doc.status in DONE else history:
        for f in d.fields:
            if f.status == "corrige" and not _filled(f.original_value) and _filled(f.value):
                counts[f.name] += 1
    return [
        {
            "name": f"Rendre « {name.replace('_', ' ')} » obligatoire",
            "field": name,
            "operator": "required",
            "value": None,
            "severity": "moyenne",
            "needs_value": False,
            "source": "corrections",
            "reason": f"Sur {n} document(s) validé(s), ce champ n'avait pas été lu automatiquement et a dû être "
            "complété à la main. Une règle le signalerait dès le traitement.",
            "evidence": [{"label": "Documents complétés à la main", "value": str(n)}],
        }  # fmt: skip
        for name, n in counts.items()
        if n >= MIN_CORRECTIONS and name not in REQUIRED.get(doc.doc_type, [])
    ]


def _missing(doc: Document, history: list[Document]) -> list[dict]:
    """Champ vide sur ce document alors qu'il est presque toujours renseigné sur les documents validés."""
    if len(history) < MIN_HISTORY:
        return []
    present = {f.name for f in doc.fields if _filled(f.value)}
    seen: Counter = Counter()
    for d in history:
        for f in d.fields:
            if _filled(f.value):
                seen[f.name] += 1
    out = []
    for name, n in seen.items():
        if name in present or name in REQUIRED.get(doc.doc_type, []) or n / len(history) < PRESENT_SHARE:
            continue
        out.append(
            {
                "name": f"Signaler l'absence de « {name.replace('_', ' ')} »",
                "field": name,
                "operator": "required",
                "value": None,
                "severity": "moyenne",
                "needs_value": False,
                "source": "champ_manquant",
                "reason": f"Ce champ est vide sur ce document alors qu'il figure sur {n} des {len(history)} "
                "documents validés du même type.",
                "evidence": [
                    {"label": "Renseigné sur les documents validés", "value": f"{n} / {len(history)}"},
                    {"label": "Sur ce document", "value": "Vide"},
                ],
            }  # fmt: skip
        )
    return out


def _formats(doc: Document, history: list[Document]) -> list[dict]:
    """Numéro qui ne respecte pas le format suivi par la grande majorité des documents validés."""
    from app.features.insights.learning import _regex_from, _shape

    out = []
    for f in doc.fields:
        if not f.name.startswith("numero") or not _filled(f.value):
            continue
        values = [g.value.strip() for d in history for g in d.fields if g.name == f.name and _filled(g.value)]
        if len(values) < MIN_HISTORY:
            continue
        shape, n = Counter(_shape(v) for v in values).most_common(1)[0]
        if n / len(values) < FORMAT_SHARE or _shape(f.value.strip()) == shape:
            continue
        sample = next(v for v in values if _shape(v) == shape)
        out.append(
            {
                "name": f"Contrôler le format de « {f.name.replace('_', ' ')} »",
                "field": f.name,
                "operator": "regex",
                "value": _regex_from(sample),
                "severity": "moyenne",
                "needs_value": False,
                "source": "format",
                "reason": f"{n} des {len(values)} documents validés suivent le même format ; celui-ci est différent.",
                "evidence": [
                    {"label": "Format habituel (exemple)", "value": sample},
                    {"label": "Sur ce document", "value": f.value.strip()},
                ],
            }  # fmt: skip
        )
    return out


def _amounts(doc: Document, history: list[Document]) -> list[dict]:
    """Montant supérieur à tous ceux déjà validés : proposer un seuil… que l'entreprise fixe elle-même."""
    out = []
    for name in ("montant_ttc", "montant", "net_a_payer"):
        mine = next((to_number(f.value) for f in doc.fields if f.name == name and _filled(f.value)), None)
        past = [n for d in history for f in d.fields if f.name == name and (n := to_number(f.value))]
        if not mine or len(past) < MIN_HISTORY or mine <= max(past):
            continue
        out.append(
            {
                "name": f"Contrôler les montants élevés ({name.replace('_', ' ')})",
                "field": name,
                "operator": "lte",
                "value": None,
                "severity": "haute",
                "needs_value": True,
                "source": "montant",
                "reason": "Ce montant dépasse tous ceux des documents validés du même type. Une règle de seuil "
                "signalerait ces cas pour une validation supplémentaire ; le seuil est à définir par "
                "votre organisation.",
                "evidence": [
                    {"label": "Montant de ce document", "value": f"{mine:,.0f}".replace(",", " ")},
                    {"label": "Plus élevé déjà validé", "value": f"{max(past):,.0f}".replace(",", " ")},
                    {"label": "Montant médian validé", "value": f"{statistics.median(past):,.0f}".replace(",", " ")},
                ],
            }  # fmt: skip
        )
        break
    return out


DETECTORS = (_corrections, _missing, _formats, _amounts)


# ─────────────────────────────── Enregistrement dédupliqué ───────────────────────────────


def _blocked(db: Session, tid: int, doc_type: str) -> tuple[set[str], set[str]]:
    """Clés déjà couvertes (règle existante, suggestion décidée) et sources mises en sommeil pour ce type."""
    from app.features.insights.learning import refused_suggestions

    # Règle existante (active ou non) pour ce type ou pour tous les types, sur le même champ et le même contrôle
    rules = db.query(BusinessRule).filter(BusinessRule.tenant_id == tid, BusinessRule.doc_type.in_((doc_type, "*")))
    covered = {_key(doc_type, r.field, r.operator) for r in rules}
    covered |= refused_suggestions(db, tid)  # refus enregistrés avant la centralisation (Apprentissage)
    decided = db.query(RuleSuggestion).filter(RuleSuggestion.tenant_id == tid, RuleSuggestion.doc_type == doc_type)
    refused, accepted = Counter(), Counter()
    for s in decided:
        if s.status == "refusee":
            refused[s.source] += 1
        elif s.status == "acceptee":
            accepted[s.source] += 1
    asleep = {src for src, n in refused.items() if n >= SLEEP_AFTER_REFUSALS and not accepted[src]}
    return covered, asleep


def analyze(db: Session, doc: Document) -> list[RuleSuggestion]:
    """Analyse un document : enregistre les suggestions utiles (souvent aucune). Ne modifie ni le document,
    ni ses anomalies, ni les règles."""
    if not doc.doc_type or doc.doc_type in ("autre", "inconnu"):
        return []
    tid = doc.tenant_id
    history = _history(db, doc)
    covered, asleep = _blocked(db, tid, doc.doc_type)
    now = dt.datetime.now(dt.UTC)
    created = []
    for detect in DETECTORS:
        for p in detect(doc, history):
            key = _key(doc.doc_type, p["field"], p["operator"])
            if key in covered or p["source"] in asleep:
                continue
            existing = db.query(RuleSuggestion).filter_by(tenant_id=tid, dedup_key=key).first()
            if existing is not None:
                seen = list(existing.document_ids or [existing.document_id])
                if existing.status == "en_attente" and doc.id not in seen:
                    # même règle pour un autre document : pas de doublon, le compteur augmente (une fois par document)
                    existing.document_ids = [*seen, doc.id][-200:]
                    existing.documents_count = len(set(existing.document_ids))
                    existing.updated_at = now
                continue  # décidée (acceptée ou refusée) : jamais reproposée
            s = RuleSuggestion(tenant_id=tid, document_id=doc.id, document_ids=[doc.id], dedup_key=key,
                               doc_type=doc.doc_type,
                               description=describe(SimpleNamespace(**p, doc_type=doc.doc_type)), created_at=now,
                               **{k: p[k] for k in ("name", "field", "operator", "value", "severity", "needs_value",
                                                    "source", "reason", "evidence")})  # fmt: skip
            try:
                with db.begin_nested():
                    db.add(s)
            except IntegrityError:
                continue  # créée au même moment par un autre traitement
            covered.add(key)
            created.append(s)
    if created:
        log.info("%d suggestion(s) de règle pour un document de type %s", len(created), doc.doc_type)
    return created


def analyze_safely(db: Session, doc: Document) -> None:
    """Appel depuis le traitement : une erreur d'analyse ne bloque jamais le document."""
    try:
        with db.begin_nested():
            analyze(db, doc)
    except Exception:
        log.exception("Analyse des suggestions de règles impossible (document %s)", doc.id)


def analyze_after_validation(tid: int, doc_id: int) -> None:
    """Après validation humaine (tâche de fond) : les corrections apportées deviennent des indices."""
    from app.core.database import SessionLocal
    from app.core.tenant_context import tenant_scope

    with tenant_scope(tid), SessionLocal() as db:
        doc = db.get(Document, doc_id)
        if doc is not None:
            analyze_safely(db, doc)
            db.commit()


# ─────────────────────────────── Décisions et application ponctuelle ───────────────────────────────


def as_rule(s: RuleSuggestion) -> SimpleNamespace:
    """La suggestion sous la forme attendue par check_rule / evaluate (jamais enregistrée comme règle)."""
    return SimpleNamespace(name=s.name, doc_type=s.doc_type, field=s.field, operator=s.operator, value=s.value,
                           severity=s.severity, active=True)  # fmt: skip


def punctual_rules(db: Session, doc: Document) -> list[SimpleNamespace]:
    """Règles acceptées « pour ce document seulement » : contrôlées à chaque recalcul des anomalies du document."""
    rows = db.query(RuleSuggestion).filter(
        RuleSuggestion.tenant_id == doc.tenant_id,
        RuleSuggestion.document_id == doc.id,
        RuleSuggestion.status == "acceptee",
        RuleSuggestion.decision == "ponctuelle",
    )
    return [as_rule(s) for s in rows]


def preview(db: Session, s: RuleSuggestion, proposal: dict | None = None) -> dict:
    """Conséquences sur le document d'origine, sans rien écrire : anomalie créée, gravité, effet sur la validation."""
    rule = as_rule(s)
    for k, v in (proposal or {}).items():
        setattr(rule, k, v)
    doc = db.get(Document, s.document_id) if s.document_id else None
    if doc is None:
        return {"document": None, "result": None, "consequences": ["Le document d'origine n'existe plus."]}
    values = {f.name: f.value for f in doc.fields}
    result = check_rule(rule, doc.doc_type, values)
    issue = result.pop("issue")
    consequences = []
    if issue is None:
        consequences.append("Aucune anomalie sur ce document : la règle est respectée.")
    else:
        consequences.append(f"Une anomalie de gravité « {issue[1]} » serait signalée sur ce document.")
        if issue[1] == "haute":
            consequences.append(
                "Gravité haute : un opérateur ne pourra plus valider ce document seul ; un superviseur ou un "
                "administrateur devra le faire (validation supplémentaire)."
            )
        consequences.append("Le statut du document ne change pas : seules ses anomalies sont mises à jour.")
    return {
        "document": {"id": str(doc.uuid), "filename": doc.filename, "doc_type": doc.doc_type, "status": doc.status},
        "result": result,
        "anomaly": None if issue is None else {"kind": issue[0], "severity": issue[1], "message": issue[2]},
        "consequences": consequences,
    }
