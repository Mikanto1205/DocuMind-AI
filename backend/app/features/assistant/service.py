"""Assistant : routage des questions vers la bonne méthode, puis réponse vérifiable.

1. analyse de la question (intent.py : règles explicites, sans LLM) ;
2. méthode choisie automatiquement :
   - calcul      → requêtes paramétrées + calcul exact côté serveur (analytics.py) ;
   - recherche   → recherche lexicale (références exactes, expressions, mots) et filtres (lexical.py) ;
   - extraction  → valeurs extraites (et validées) du document visé ; jamais devinées ;
   - comparaison → tableau construit par le serveur, commenté par Groq ;
   - résumé      → texte du document, par sections s'il est long, résumé par Groq ;
   - information → passages retrouvés (hybride : lexical + vectoriel fusionnés), réponse de Groq fondée dessus ;
3. Groq ne reçoit que les passages utiles (et jamais les documents gardés en local) ; les chiffres et valeurs
   extraites sont rédigés par le serveur, pas par le LLM ;
4. la réponse porte ses sources (documents, pages, extraits) et l'explication du chemin suivi.
Sans fournisseur d'embeddings, la recherche par le sens est déclarée indisponible : jamais simulée."""

import datetime as dt
import logging
import re

from sqlalchemy.orm import Session, selectinload

from app.core.tenant_context import require_tenant
from app.features.assistant import analytics, hybrid, lexical
from app.features.assistant import embeddings as embedding_service
from app.features.assistant import filters as flt
from app.features.assistant.intent import TYPE_LABELS, Plan, classify, merge_follow_up, norm
from app.features.documents.models import Document, ExtractionField
from app.features.extraction.llm import ask_llm
from app.features.extraction.llm_guard import blocked_reason
from app.features.extraction.pipeline import page_of
from app.features.integrations.transform import CURRENCIES  # noqa: F401 - devise normalisée via analytics

log = logging.getLogger("documind.rag")
FOLLOW_UP_WORDS = 6  # une question courte (« et ce trimestre ? ») reprend le sujet de la précédente
SECTION = 6000  # caractères par section de résumé
MAX_SECTIONS = 5
CONTEXT_LIMIT = 7000
NOT_FOUND = "Je ne trouve pas cette information dans les documents."
AMOUNT_FIELDS = {"montant_ttc", "montant_ht", "tva", "montant", "solde_final", "solde_initial"}
CITATION = re.compile(r"\s?\[#(\d+)(?:,[^\]]*)?\]")
NO_VECTOR = (
    "Recherche par le sens indisponible : aucun fournisseur d'embeddings configuré (Qualité & conformité › "
    "Recherche vectorielle). Recherche par mots-clés uniquement."
)
METHOD_LABELS = {
    "sql": "calcul sur les données",
    "lexicale": "recherche par mots-clés et références",
    "vectorielle": "recherche par le sens",
    "hybride": "recherche hybride (mots-clés + sens)",
    "filtres": "filtres sur les données",
    "donnees": "données extraites",
    "document": "texte du document",
}
FIELD_LABELS = {
    "montant_ttc": "Montant TTC", "montant_ht": "Montant HT", "tva": "TVA", "echeance": "Date d'échéance",
    "date_emission": "Date d'émission", "date": "Date", "numero_facture": "Numéro de facture",
    "numero_commande": "Numéro de commande", "numero_livraison": "Numéro de livraison", "iban": "IBAN",
    "numero_compte": "Numéro de compte", "rib": "RIB", "titulaire": "Titulaire", "banque": "Banque",
    "solde_final": "Solde final", "solde_initial": "Solde initial", "devise": "Devise", "fournisseur": "Fournisseur",
    "email": "E-mail", "telephone": "Téléphone", "date_debut": "Date de début", "date_fin": "Date de fin",
    "parties": "Parties", "objet": "Objet", "competences": "Compétences", "montant": "Montant", "nom": "Nom",
}  # fmt: skip
TEXT_HINTS = {  # où chercher dans le texte une valeur non extraite (passage montré, valeur jamais devinée)
    "montant_ttc": ["ttc", "total"], "montant_ht": ["ht"], "tva": ["tva"], "echeance": ["echeance", "payer avant"],
    "iban": ["iban", "rib", "compte"], "numero_compte": ["compte"], "fournisseur": ["fournisseur"],
    "date_emission": ["date"], "solde_final": ["solde"],
}  # fmt: skip


def cite_only_sources(text: str, count: int) -> str:
    """Retire toute citation [#n] qui ne correspond à aucune source réelle de la réponse (jamais de référence
    inventée par le modèle)."""
    return CITATION.sub(lambda m: m.group(0) if 1 <= int(m.group(1)) <= count else "", text)


def is_follow_up(question: str, previous: str | None) -> bool:
    return bool(previous) and len(question.split()) <= FOLLOW_UP_WORDS


def _money(x: float) -> str:
    s = f"{x:,.2f}".replace(",", " ").replace(".", ",")
    return s[:-3] if s.endswith(",00") else s


class Answer:
    """Sources numérotées ([#1]…), blocs d'affichage et remarques, assemblés au fil du traitement."""

    def __init__(self, plan: Plan):
        self.plan = plan
        self.sources: list[dict] = []
        self._refs: dict[int, int] = {}
        self.blocks: list[dict] = []
        self.notices: list[str] = []
        self.method = ""
        self.engine = "sans IA"

    def ref(self, d: Document, page: int | None = None, excerpt: str | None = None, methods=None) -> int:
        if d.id not in self._refs:
            self._refs[d.id] = len(self.sources) + 1
            self.sources.append({"id": str(d.uuid), "ref": self._refs[d.id], "filename": d.filename,
                                 "doc_type": d.doc_type, "doc_type_label": d.doc_type_label, "status": d.status,
                                 "validated": d.status in flt.VALIDATED, "pages": [], "excerpt": excerpt,
                                 "methods": sorted(methods or [])})  # fmt: skip
        src = self.sources[self._refs[d.id] - 1]
        if page and page not in src["pages"]:
            src["pages"].append(page)
        for m in methods or []:
            if m not in src["methods"]:
                src["methods"].append(m)
        return self._refs[d.id]


def _suppliers(db: Session, tid: int) -> list[str]:
    rows = db.query(ExtractionField.value).filter(
        ExtractionField.tenant_id == tid, ExtractionField.name == "fournisseur", ExtractionField.value.isnot(None)
    )
    return sorted({(v or "").strip() for (v,) in rows.limit(1000) if (v or "").strip()})


def _docs(db: Session, tid: int, ids) -> list[Document]:
    if not ids:
        return []
    rows = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.id.in_(list(ids)), Document.status.in_(flt.PROCESSED))
        .all()
    )
    order = {i: n for n, i in enumerate(ids)}
    return sorted(rows, key=lambda d: order.get(d.id, 99))


def _llm(question: str, facts: str, context: str, turns, mode: str) -> str | None:
    try:
        return ask_llm(question, facts, context, history=turns, mode=mode)
    except Exception as exc:  # noqa: BLE001 - quota, coupure, clé absente : réponse sans reformulation
        log.info("Groq indisponible pour l'assistant : %s", exc.__class__.__name__)
        return None


def _shareable(d: Document) -> bool:
    return not blocked_reason(d.ocr_text or "", d.doc_type)


def _scope(db: Session, tid: int, plan: Plan, attached: list[int], recent: list[int]) -> list[Document]:
    """Documents désignés par la conversation : « ce contrat », « sa date »… → documents joints, sinon ceux cités
    par la réponse précédente ; restreints au type demandé s'il y en a un."""
    ids = list(dict.fromkeys([*(attached or []), *(recent if plan.deictic or not attached else [])]))
    docs = _docs(db, tid, ids)
    if plan.doc_types:
        typed = [d for d in docs if d.doc_type in plan.doc_types]
        docs = typed or ([] if plan.deictic else docs)
    return docs


# ─────────────────────────── calculs ───────────────────────────


def _calcul(db, tid, plan: Plan, out: Answer, today) -> str:
    r = analytics.compute(db, tid, plan, today)
    out.method, out.engine = "sql", "calcul exact (sans IA)"
    what = r["doc_label"]
    ctx = []
    if r["supplier"]:
        ctx.append(f"du fournisseur {r['supplier']}")
    if r["payment"]:
        ctx.append(f"au statut « {r['payment']} »")
    if r["period"]:
        ctx.append(f"{r['period']} (selon la {r['basis_label'] or 'date du document'})")
    scope = (" " + " ".join(ctx)) if ctx else ""
    if r["metric"] == "count":
        text = f"{r['count']} {what}{scope}."
    elif not r["by_currency"]:
        text = f"Aucun {r['field_label']} exploitable parmi les {r['count']} {what}{scope} : calcul impossible."
    else:
        parts = []
        for c in r["by_currency"]:
            parts.append(
                f"{_money(c[r['metric']])} {c['currency']} ({c['count']} document{'s' if c['count'] > 1 else ''})"
            )
        text = f"{r['metric_label']} du {r['field_label']} des {what}{scope} : " + " ; ".join(parts) + "."
    text += f" Documents pris en compte : {r['count']}."
    for n in r["notes"]:
        out.notices.append(n)
    out.blocks.append({"type": "stats", **{k: r[k] for k in ("metric", "metric_label", "field_label", "doc_label",
                       "basis_label", "period", "supplier", "payment", "count", "by_currency", "validated",
                       "unvalidated", "notes")}})  # fmt: skip
    if r["documents"]:
        out.blocks.append({"type": "documents", "title": "Documents pris en compte", "items": r["documents"],
                           "truncated": r["truncated"]})  # fmt: skip
        for row in r["documents"][:10]:
            d = next((x for x in analytics_docs(db, tid, [row["id"]])), None)
            if d:
                out.ref(d)
    single = r["by_currency"][0] if len(r["by_currency"]) == 1 else None
    out.facts = (
        {"supplier": r["supplier"], "period": r["period"], "count": r["count"], "total_ttc": round(single["sum"])}
        if r["metric"] == "sum" and single and r["field"] == "montant_ttc"
        else None
    )
    return text


def analytics_docs(db, tid, uuids) -> list[Document]:
    return db.query(Document).filter(Document.tenant_id == tid, Document.uuid.in_(uuids)).all()


# ─────────────────────────── recherche de documents ───────────────────────────


def _hit_item(h: dict, today) -> dict:
    d = h["doc"]
    v = flt.values(d)
    return {
        "id": str(d.uuid), "filename": d.filename, "doc_type": d.doc_type, "doc_type_label": d.doc_type_label,
        "status": d.status, "validated": d.status in flt.VALIDATED,
        "supplier": v.get("fournisseur") or v.get("emetteur"),
        "reference": v.get("numero_facture") or v.get("numero_commande") or v.get("numero_livraison"),
        "date": (flt.doc_date(d, v, None) or None) and flt.doc_date(d, v, None).isoformat(),
        "amount": v.get("montant_ttc") or v.get("montant"), "page": h.get("page"), "excerpt": h.get("excerpt"),
        "matched": h.get("matched", []),
    }  # fmt: skip


def _recherche(db, tid, plan: Plan, out: Answer, today, vector_ok) -> str:
    hits = lexical.search(db, tid, plan, today, limit=25)
    textual = bool(plan.references or plan.phrases or plan.keywords)
    out.method = "lexicale" if textual else "filtres"
    if not hits and plan.references:
        return f"Aucun document ne contient la référence {', '.join(plan.references)}."
    if not hits and textual and vector_ok and not plan.references:
        try:
            near = embedding_service.vector_passages(db, " ".join(plan.keywords) or plan.phrases[0], k=6)
        except embedding_service.EmbedError as exc:
            out.notices.append(str(exc))
            near = []
        if near:
            out.method = "vectorielle"
            out.notices.append("Aucune correspondance exacte : documents proches par le sens.")
            hits = [{"doc": d, "score": p["score"], "matched": [], "excerpt": p["text"][:400], "page": p["page"]}
                    for p in near for d in _docs(db, tid, [p["doc_id"]])]  # fmt: skip
    if not hits:
        return "Aucun document ne correspond à cette recherche."
    for h in hits:
        out.ref(
            h["doc"], h.get("page"), h.get("excerpt"), ["lexicale"] if out.method != "vectorielle" else ["vectorielle"]
        )
    out.blocks.append({"type": "documents", "title": "Documents trouvés", "items": [_hit_item(h, today) for h in hits]})
    n = len(hits)
    first = hits[0]["doc"]
    if plan.references and n == 1:
        return f"Document trouvé : « {first.filename} » [#1]" + (
            f", page {hits[0]['page']}." if hits[0]["page"] else "."
        )
    return f"{n} document{'s' if n > 1 else ''} trouvé{'s' if n > 1 else ''}" + (
        " (classés par pertinence)." if textual else " (du plus récent au plus ancien)."
    )


# ─────────────────────────── extraction ───────────────────────────


def _targets(db, tid, plan: Plan, out: Answer, today, scope: list[Document]) -> list[Document]:
    if plan.references:
        return [h["doc"] for h in lexical.search(db, tid, plan, today, limit=3)]
    if scope:
        return scope[:3]
    if plan.keywords or plan.supplier or plan.period:
        hits = lexical.search(db, tid, plan, today, limit=4)
        return [h["doc"] for h in hits]
    return []


def _extraction(db, tid, plan: Plan, out: Answer, today, scope) -> str:
    out.method = "donnees"
    docs = _targets(db, tid, plan, out, today, scope)
    if not docs:
        return ("Précisez le document visé : joignez-le à la conversation ou indiquez sa référence "
                "(par exemple « le montant TTC de la facture FAC-2026-001 »).")  # fmt: skip
    if len(docs) > 3:
        docs = docs[:3]
        out.notices.append("Plusieurs documents correspondent : seuls les trois premiers sont lus.")
    items, lines = [], []
    for d in docs:
        n = out.ref(d)
        v = flt.values(d)
        for group in [plan.fields] if plan.fields else [["fournisseur"]]:
            name = next((f for f in group if v.get(f)), None)
            label = FIELD_LABELS.get(group[0], group[0])
            validated = d.status in flt.VALIDATED
            if name:
                value = v[name]
                field = next((f for f in d.fields if f.name == name), None)
                corrected = bool(field and field.status == "corrige")
                state = "validée" if validated else "extraite, non validée"
                extra = ", corrigée par un humain" if corrected else ""
                if name in AMOUNT_FIELDS and not any(c.isalpha() for c in value):
                    value = f"{value} {analytics.currency(v)}"
                lines.append(f"{label} de « {d.filename} » [#{n}] : {value} ({state}{extra}).")
                items.append({"document": out.sources[n - 1], "field": name, "label": label, "value": value,
                              "state": "valide" if validated else "a_valider", "corrected": corrected})  # fmt: skip
            else:
                hint = _text_hint(d, group[0])
                lines.append(f"{label} : non extrait de « {d.filename} » [#{n}] — je ne le devine pas."
                             + (" Passage du document où il figure peut-être ci-dessous." if hint else ""))  # fmt: skip
                items.append({"document": out.sources[n - 1], "field": group[0], "label": label, "value": None,
                              "state": "absent", "excerpt": hint and hint[0], "page": hint and hint[1]})  # fmt: skip
                if hint:
                    out.ref(d, hint[1], hint[0], ["lexicale"])
    out.blocks.append({"type": "values", "items": items})
    out.engine = "données extraites (sans IA)"
    return "\n".join(lines)


def _text_hint(d: Document, field: str) -> tuple[str, int | None] | None:
    folded, origin = flt.fold(d.ocr_text or "")
    for word in TEXT_HINTS.get(field, [norm(FIELD_LABELS.get(field, field))]):
        i = folded.find(word)
        if i >= 0:
            pos = origin[i]
            text = d.ocr_text or ""
            snippet = re.sub(r"\s+", " ", text[max(0, pos - 80) : pos + 160]).strip()
            return snippet, page_of(d.page_starts, pos) if d.page_starts else None
    return None


# ─────────────────────────── passages (information, résumé) ───────────────────────────


def _passages(db, tid, question: str, plan: Plan, out: Answer, today, vector_ok, scope: list[Document]) -> list[dict]:
    allowed = {d.id for d in scope} if scope else None
    lex_plan = plan
    lex = [h for h in lexical.search(db, tid, lex_plan, today, limit=12) if allowed is None or h["doc"].id in allowed]
    if scope and not lex:  # document désigné : passages lexicaux limités à lui
        for d in scope:
            h = lexical.score(d, plan, plan.keywords)
            if h:
                lex.append(h)
    vec: list[dict] = []
    if vector_ok:
        if allowed is None and plan.doc_types:
            allowed = {i for (i,) in db.query(Document.id).filter(Document.tenant_id == tid,
                                                                  Document.doc_type.in_(plan.doc_types))}  # fmt: skip
        try:
            vec = embedding_service.vector_passages(db, question, k=8, doc_ids=allowed)
        except embedding_service.EmbedError as exc:
            out.notices.append(f"Recherche par le sens indisponible ({exc}) : recherche par mots-clés uniquement.")
        for d in scope:
            if not embedding_service.is_indexed(db, d):
                out.notices.append(f"« {d.filename} » n'est pas (encore) indexé pour la recherche par le sens : "
                                   "réponse fondée sur la recherche par mots-clés dans son texte.")  # fmt: skip
    else:
        out.notices.append(NO_VECTOR)
    fused = hybrid.fuse(lex, vec, limit=8)
    if scope and not fused:  # rien de précis : début du texte du document désigné
        fused = [{"doc_id": d.id, "page": 1 if d.page_starts else None, "start": 0, "text": (d.ocr_text or "")[:1500],
                  "methods": ["document"], "matched": [], "rrf": 0} for d in scope[:2]]  # fmt: skip
    methods = {m for p in fused for m in p["methods"]}
    out.method = ("hybride" if {"lexicale", "vectorielle"} <= methods else "vectorielle" if "vectorielle" in methods
                  else "lexicale")  # fmt: skip
    return fused


def _context(db, tid, passages: list[dict], out: Answer) -> tuple[str, list[dict], int]:
    docs = {d.id: d for d in _docs(db, tid, list(dict.fromkeys(p["doc_id"] for p in passages)))}
    parts, shown, kept_local = [], [], 0
    for p in passages:
        d = docs.get(p["doc_id"])
        if d is None:
            continue
        n = out.ref(d, p.get("page"), p["text"][:300], p["methods"])
        shown.append({"ref": n, "document": out.sources[n - 1], "page": p.get("page"), "excerpt": p["text"][:700],
                      "methods": p["methods"]})  # fmt: skip
        if not _shareable(d):
            kept_local += 1
            continue
        state = "validé" if d.status in flt.VALIDATED else "non validé"
        where = f", p. {p['page']}" if p.get("page") else ""
        parts.append(f"[#{n}{where}] {d.doc_type} « {d.filename} » ({state}) :\n{p['text'][:1200]}")
    return "\n\n".join(parts)[:CONTEXT_LIMIT], shown, kept_local


def _information(db, tid, question, plan: Plan, out: Answer, today, vector_ok, scope, turns) -> str:
    passages = _passages(db, tid, question, plan, out, today, vector_ok, scope)
    if not passages:
        return NOT_FOUND
    context, shown, kept_local = _context(db, tid, passages, out)
    out.blocks.append({"type": "passages", "items": shown})
    if kept_local:
        out.notices.append(
            f"{kept_local} passage(s) gardé(s) en local (confidentialité) : affichés, non envoyés à l'IA."
        )
    if not context:
        return "Les passages trouvés proviennent de documents gardés en local : consultez-les ci-dessous."
    text = _llm(question, "", context, turns, "detail")
    if text is None:
        out.notices.append("Reformulation par l'IA indisponible : voici les passages les plus pertinents.")
        return "Passages les plus pertinents : " + ", ".join(f"[#{s['ref']}]" for s in shown[:5]) + "."
    out.engine = "groq"
    return text


def _resume(db, tid, question, plan: Plan, out: Answer, today, vector_ok, scope, turns) -> str:
    out.method = "document"
    docs = scope[:1]
    if not docs and (plan.references or plan.keywords or plan.supplier):
        docs = [h["doc"] for h in lexical.search(db, tid, plan, today, limit=1)]
    if not docs:
        return "Précisez le document à résumer : joignez-le à la conversation ou indiquez sa référence."
    d = docs[0]
    n = out.ref(d)
    fields = "; ".join(f"{k} = {v}" for k, v in flt.values(d).items())[:1500]
    state = "validé" if d.status in flt.VALIDATED else "non validé : valeurs extraites non vérifiées"
    if not _shareable(d):
        out.notices.append("Document gardé en local (confidentialité) : résumé limité aux données extraites, sans IA.")
        return f"« {d.filename} » [#{n}] ({state}). Données extraites : {fields or 'aucune'}."
    text = d.ocr_text or ""
    sections = _sections(text)
    head = f"[#{n}] {d.doc_type} « {d.filename} » ({state})\nDonnées extraites : {fields}\n"
    if len(sections) <= 1:
        summary = _llm(question, "", head + text[:SECTION], turns, "resume")
    else:
        partial = []
        for i, (start, chunk) in enumerate(sections[:MAX_SECTIONS], 1):
            page = page_of(d.page_starts, start) if d.page_starts else None
            label = f"Section {i}" + (f" (à partir de la page {page})" if page else "")
            s = _llm(f"Résume cette partie du document ({label}).", "", head + chunk, None, "resume")
            if s is None:
                partial = []
                break
            partial.append(f"{label} :\n{s}")
            if page:
                out.ref(d, page)
        if len(sections) > MAX_SECTIONS:
            out.notices.append(f"Document long : résumé établi sur les {MAX_SECTIONS} premières sections.")
        summary = _llm(question, "", head + "\n\n".join(partial), turns, "resume") if partial else None
        out.notices.append(f"Document traité section par section ({min(len(sections), MAX_SECTIONS)} sections).")
    if summary is None:
        out.notices.append("Résumé par l'IA indisponible : voici les données extraites du document.")
        return f"« {d.filename} » [#{n}] ({state}). Données extraites : {fields or 'aucune'}."
    out.engine = "groq"
    return summary


def _sections(text: str) -> list[tuple[int, str]]:
    out, pos = [], 0
    while pos < len(text):
        end = min(len(text), pos + SECTION)
        if end < len(text):
            cut = text.rfind("\n\n", pos + SECTION // 2, end)
            end = cut if cut > 0 else end
        out.append((pos, text[pos:end]))
        pos = end
    return out


def _comparaison(db, tid, question, plan: Plan, out: Answer, today, vector_ok, scope, turns) -> str:
    out.method = "donnees"
    q = norm(question)
    if "fournisseur" in q and re.search(r"delai|paiement|reglement", q):
        r = analytics.supplier_delays(db, tid, plan, today)
        if not r["rows"]:
            return "Aucune facture avec fournisseur exploitable pour comparer les délais de paiement."
        title = "Délais de paiement par fournisseur (calculés : échéance − émission)"
        out.blocks.append({"type": "table", "title": title, "columns": r["columns"], "rows": r["rows"]})
        if r["measured"] < len(r["rows"]):
            out.notices.append(f"Délai calculable pour {r['measured']} fournisseur(s) sur {len(r['rows'])} "
                               "(dates d'émission ou d'échéance manquantes).")  # fmt: skip
        table = "\n".join(" | ".join(row) for row in [r["columns"], *r["rows"]])
        text = _llm(question, table, "", turns, "comparaison")
        if text:
            out.engine = "groq"
            return text
        top = r["rows"][0]
        return f"Délai le plus long : {top[0]} ({top[3]} jours au maximum). Détail dans le tableau."
    docs = list(scope)
    if plan.references:
        docs += [h["doc"] for h in lexical.search(db, tid, plan, today, limit=5) if h["doc"] not in docs]
    if len(docs) < 2 and not plan.deictic:
        docs += [h["doc"] for h in lexical.search(db, tid, plan, today, limit=5) if h["doc"] not in docs]
    docs = docs[:5]
    if len(docs) < 2:
        return ("Il faut au moins deux documents à comparer : joignez-les à la conversation ou citez leurs "
                "références.")  # fmt: skip
    for d in docs:
        out.ref(d)
    t = analytics.compare(docs, today)
    out.blocks.append({"type": "table", "title": "Comparaison (valeurs extraites)", "columns": t["columns"],
                       "rows": t["rows"], "validated": t["validated"]})  # fmt: skip
    if not all(t["validated"]):
        out.notices.append("Certains documents comparés ne sont pas encore validés.")
    table = "\n".join(" | ".join(r) for r in [[f"[#{i}]" for i in range(len(docs) + 1)], t["columns"], *t["rows"]])
    shareable = all(_shareable(d) for d in docs)
    text = _llm(question, table, "", turns, "comparaison") if shareable else None
    if text:
        out.engine = "groq"
        return text
    s = t["summary"]
    if s:
        hi, lo = s["max"], s["min"]
        return (
            f"Montant TTC le plus élevé : « {hi['document']} » ({_money(hi['amount'])}) ; le plus faible : "
            f"« {lo['document']} » ({_money(lo['amount'])}) ; écart : {_money(s['ecart'])}."
        )
    return "Comparaison des valeurs extraites ci-dessous."


# ─────────────────────────── point d'entrée ───────────────────────────


def answer(
    db: Session,
    question: str,
    turns: list[dict] | None = None,
    previous: str | None = None,
    attached: list[int] | None = None,
    recent: list[int] | None = None,
    today: dt.date | None = None,
) -> dict:
    """Réponse à une question. `turns` : derniers échanges (contexte de l'IA) ; `previous` : question précédente
    (une question de suivi courte en reprend le sujet) ; `attached` : documents joints à la conversation ;
    `recent` : documents cités par la réponse précédente (« sa date d'échéance ? »)."""
    tid = require_tenant()
    today = today or dt.date.today()
    suppliers = _suppliers(db, tid)
    plan = classify(question, suppliers, today)
    if is_follow_up(question, previous):
        plan = merge_follow_up(plan, classify(previous or "", suppliers, today))
    out = Answer(plan)
    out.facts = None
    vector_ok = embedding_service.enabled(tid)
    scope = _scope(db, tid, plan, attached or [], recent or [])
    handlers = {
        "calcul": lambda: _calcul(db, tid, plan, out, today),
        "recherche": lambda: _recherche(db, tid, plan, out, today, vector_ok),
        "extraction": lambda: _extraction(db, tid, plan, out, today, scope),
        "comparaison": lambda: _comparaison(db, tid, question, plan, out, today, vector_ok, scope, turns),
        "resume": lambda: _resume(db, tid, question, plan, out, today, vector_ok, scope, turns),
        "information": lambda: _information(db, tid, question, plan, out, today, vector_ok, scope, turns),
    }
    text = handlers[plan.intent]()
    out.plan.explain.append(f"Méthode : {METHOD_LABELS.get(out.method, out.method)}.")
    text = cite_only_sources(text, len(out.sources))
    log.info("assistant : intention=%s méthode=%s sources=%s", plan.intent, out.method, len(out.sources))
    return {
        "answer": text, "facts": out.facts, "sources": out.sources, "engine": out.engine, "intent": plan.intent,
        "method": out.method, "blocks": out.blocks, "notices": list(dict.fromkeys(out.notices)),
        "explain": out.plan.explain, "type_labels": {t: TYPE_LABELS.get(t, t) for t in plan.doc_types},
    }  # fmt: skip
