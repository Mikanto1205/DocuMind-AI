"""Export fine-tuning : sélection, contrôle qualité, anonymisation et génération JSONL des corrections humaines.

Source des données (aucune copie) : documents validés, leurs champs (`original_value` = lu par l'IA, `value` =
valeur finale, `status = "corrige"` = modifié par un humain) et les événements de validation / correction.

Un exemple = un document. Statuts :
- « conforme »      : aucun défaut ;
- « non_conforme »  : défaut bloquant (texte absent, type inconnu, champ obligatoire manquant, format ou
                      incohérence) — exclu par défaut, inclus seulement sur confirmation explicite ;
- « doublon »       : même fichier ou même texte qu'un exemple plus récent — jamais exporté.

Formats (le schéma dépend de la plateforme visée, aucun n'est universel) :
- « chat »              : {"messages": [system, user, assistant]} ;
- « prompt_completion » : {"prompt", "completion"} ;
- « extraction »        : texte + champs annotés (positions) pour un modèle d'extraction spécialisé, PAS un LLM.
Aucun entraînement n'est déclenché : DocuMind produit un fichier ; Groq reste le moteur d'extraction."""

import contextlib
import datetime as dt
import hashlib
import json
import re
import unicodedata

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.orm import utcnow
from app.core.storage import delete_file, read_file, save_file
from app.core.tenant_context import require_tenant
from app.features.audit.service import log_action
from app.features.documents.models import Document, ExtractionField, ValidationEvent
from app.features.extraction.llm import SYSTEM_PROMPT, USER_PROMPT
from app.features.extraction.llm_guard import Masker
from app.features.quality.models import FinetuneExport
from app.features.rules.service import REQUIRED, parse_date, to_number
from app.features.users.models import User

MAX_TEXT = 8000  # caractères de texte OCR par exemple (comme le prompt d'extraction)
MAX_DOCS = 20000
EXCLUDED_TYPES = ("autre", "inconnu")
BANK_FIELDS = {"iban", "bic", "swift", "rib", "numero_compte", "code_banque", "code_guichet", "cle_rib"}
# Champs personnels reconnus à leur nom (« client », « telephone_fournisseur », « email_contact »…)
PERSONAL_PATTERNS = [
    ("EMAIL", re.compile(r"(^|_)e?_?mail(_|$)|courriel")),
    ("TEL", re.compile(r"(^|_)(tel|telephone|phone|mobile|portable|fax)(_|$)")),
    (
        "NOM",
        re.compile(
            r"(^|_)(nom|prenom|titulaire|client|signataire|beneficiaire|destinataire|contact|parties|"
            r"representant|employe|candidat|salarie)(_|$)"
        ),
    ),
]
AMOUNT_FIELDS = {"montant_ht", "tva", "montant_ttc", "montant", "prix_unitaire", "quantite", "solde_initial",
                 "solde_final", "total_debits", "total_credits"}  # fmt: skip
EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
ISSUES = {
    "texte_absent": "Texte OCR absent ou trop court",
    "type_inconnu": "Type de document non reconnu",
    "aucun_champ": "Aucun champ renseigné",
    "incomplet": "Champ obligatoire manquant",
    "format": "Valeur au mauvais format",
    "incoherence": "Montants incohérents (HT + TVA ≠ TTC)",
    "doublon": "Doublon d'un autre exemple",
}
FORMATS = {
    "chat": {"label": "Conversation (messages system / user / assistant)", "usage": "llm"},
    "prompt_completion": {"label": "Prompt / completion", "usage": "llm"},
    "extraction": {"label": "Extraction annotée (texte + champs et positions)", "usage": "extraction"},
}
TARGETS = {
    "openai": "OpenAI",
    "mistral": "Mistral AI",
    "together": "Together AI",
    "huggingface": "Hugging Face (TRL / transformers)",
    "groq": "Groq",
    "autre": "Autre plateforme",
}
OK, CHECK, NO = "compatible", "a_verifier", "incompatible"
# Compatibilité format × plateforme, d'après la documentation publique des fournisseurs (susceptible d'évoluer)
COMPAT = {
    ("chat", "openai"): (OK, "Format chat attendu par le fine-tuning des modèles de conversation OpenAI. "
                             "OpenAI exige au moins 10 exemples."),
    ("chat", "mistral"): (OK, "Format « messages » attendu par le fine-tuning de Mistral AI."),
    ("chat", "together"): (OK, "Format conversationnel « messages » accepté par Together AI."),
    ("chat", "huggingface"): (OK, "Jeu « conversationnel » accepté par SFTTrainer (TRL)."),
    ("prompt_completion", "openai"): (NO, "Les modèles de conversation OpenAI attendent le format « messages » ; "
                                          "prompt/completion ne concernait que d'anciens modèles."),
    ("prompt_completion", "mistral"): (NO, "Mistral AI attend le format « messages »."),
    ("prompt_completion", "together"): (OK, "Format « prompt / completion » accepté par Together AI."),
    ("prompt_completion", "huggingface"): (OK, "Jeu « prompt-completion » accepté par SFTTrainer (TRL)."),
    ("extraction", "openai"): (NO, "Format d'extraction spécialisé : ce n'est pas un format de fine-tuning de LLM."),
    ("extraction", "mistral"): (NO, "Format d'extraction spécialisé : ce n'est pas un format de fine-tuning de LLM."),
    ("extraction", "together"): (NO, "Format d'extraction spécialisé : ce n'est pas un format de fine-tuning de LLM."),
    ("extraction", "groq"): (NO, "Format d'extraction spécialisé : ce n'est pas un format de fine-tuning de LLM."),
    ("extraction", "huggingface"): (CHECK, "À convertir pour entraîner un modèle d'extraction (reconnaissance "
                                           "d'entités ou clé-valeur) : les positions des valeurs sont fournies."),
}  # fmt: skip
GROQ_NOTE = (
    "DocuMind utilise Groq pour l'inférence uniquement. Vérifiez auprès de Groq si un fine-tuning est proposé "
    "pour votre compte et quel format il attend : DocuMind ne peut pas le garantir."
)


def compatibility(fmt: str, target: str) -> dict:
    if target == "groq" and fmt != "extraction":
        level, message = CHECK, GROQ_NOTE
    elif target == "autre":
        level, message = CHECK, "Vérifiez le format attendu dans la documentation de la plateforme visée."
    else:
        level, message = COMPAT[(fmt, target)]
    return {"level": level, "message": message}


# ─────────────────────────── sélection ───────────────────────────


def _key(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def _select(db: Session, tid: int, c: dict) -> tuple[list[Document], dict[int, ValidationEvent]]:
    """Documents retenus par les critères (appliqués ici, jamais par le navigateur seul)."""
    q = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.status.in_(("valide", "integre")))
    )
    if c.get("date_from"):
        q = q.filter(Document.validated_at >= dt.datetime.combine(c["date_from"], dt.time.min, tzinfo=dt.UTC))
    if c.get("date_to"):
        q = q.filter(Document.validated_at < dt.datetime.combine(c["date_to"] + dt.timedelta(days=1), dt.time.min,
                                                                 tzinfo=dt.UTC))  # fmt: skip
    if c.get("doc_types"):
        q = q.filter(Document.doc_type.in_(c["doc_types"]))
    if c.get("corrected_only"):
        q = q.filter(Document.had_corrections.is_(True))
    docs = q.order_by(Document.validated_at.desc().nulls_last(), Document.id.desc()).limit(MAX_DOCS).all()
    # Dernière validation humaine (événement « validation » portant un utilisateur) de chaque document
    validations: dict[int, ValidationEvent] = {}
    if docs:
        rows = (
            db.query(ValidationEvent)
            .filter(
                ValidationEvent.tenant_id == tid,
                ValidationEvent.action == "validation",
                ValidationEvent.user_id.isnot(None),
                ValidationEvent.document_id.in_([d.id for d in docs]),
            )
            .order_by(ValidationEvent.created_at)
        )
        validations = {e.document_id: e for e in rows}
    if c.get("human_only", True):
        docs = [d for d in docs if d.id in validations]
    return docs, validations


# ─────────────────────────── contrôle qualité ───────────────────────────


def _kind(name: str) -> str:
    if name in AMOUNT_FIELDS:
        return "nombre"
    if "date" in name or name == "echeance":
        return "date"
    if name == "email":
        return "email"
    if name in BANK_FIELDS:
        return "bancaire"
    return "texte"


def _format_error(name: str, value: str) -> str | None:
    kind = _kind(name)
    if kind == "nombre" and to_number(value) is None:
        return f"{name} : « {value[:40]} » n'est pas un nombre"
    if kind == "date" and parse_date(value) is None:
        return f"{name} : « {value[:40]} » n'est pas une date"
    if kind == "email" and not EMAIL_RE.match(value.strip()):
        return f"{name} : adresse e-mail invalide"
    return None


def _check(d: Document, fields: list[ExtractionField]) -> list[dict]:
    issues = []
    if len((d.ocr_text or "").strip()) < 30:
        issues.append({"code": "texte_absent", "message": ISSUES["texte_absent"]})
    if d.doc_type in EXCLUDED_TYPES:
        issues.append({"code": "type_inconnu", "message": ISSUES["type_inconnu"]})
    if not fields:
        issues.append({"code": "aucun_champ", "message": ISSUES["aucun_champ"]})
    present = {f.name for f in fields}
    missing = [n for n in REQUIRED.get(d.doc_type, []) if n not in present]
    if missing:
        issues.append({"code": "incomplet", "message": f"{ISSUES['incomplet']} : {', '.join(missing)}"})
    for f in fields:
        if err := _format_error(f.name, f.value):
            issues.append({"code": "format", "message": err})
    v = {f.name: to_number(f.value) for f in fields if f.name in ("montant_ht", "tva", "montant_ttc")}
    if all(v.get(k) is not None for k in ("montant_ht", "tva", "montant_ttc")) and abs(
        v["montant_ht"] + v["tva"] - v["montant_ttc"]
    ) > max(1.0, 0.01 * abs(v["montant_ttc"])):
        issues.append({"code": "incoherence", "message": ISSUES["incoherence"]})
    return issues


# ─────────────────────────── anonymisation ───────────────────────────


def personal_kind(name: str) -> str | None:
    """Catégorie de donnée personnelle d'un champ d'après son nom (None : champ non personnel)."""
    if name.startswith("nom_") and name not in ("nom_complet",) and "fournisseur" in name:
        return None  # « nom_fournisseur » : raison sociale d'entreprise, pas une personne
    return next((kind for kind, rx in PERSONAL_PATTERNS if rx.search(name)), None)


def _anonymize(text: str, values: dict[str, str], ai: dict[str, str]):
    """Mêmes jetons dans le texte, les valeurs finales et les valeurs lues par l'IA ([NOM_1], [EMAIL_1]…) :
    l'exemple reste cohérent. Champs personnels (nom, titulaire, parties, e-mail, téléphone) remplacés en
    entier ; ailleurs : e-mails, téléphones et IBAN détectés (noms aussi si la détection d'entités est active)."""
    m = Masker()

    def personal(name: str, value: str) -> str | None:
        kind = personal_kind(name)
        return m.token(kind, value) if kind and value else None

    tokens = {}
    for src in (values, ai):
        for n, v in src.items():
            if t := personal(n, v):
                tokens[v] = t
    for v, t in sorted(tokens.items(), key=lambda x: -len(x[0])):
        text = re.sub(re.escape(v), t, text, flags=re.I)
    text = m.mask(text)
    masked = {n: tokens.get(v) or m.mask(v) for n, v in values.items()}
    masked_ai = {n: (tokens.get(v) or m.mask(v)) if v else v for n, v in ai.items()}
    return text, masked, masked_ai, dict(m.counts)


# ─────────────────────────── préparation ───────────────────────────


def prepare(db: Session, c: dict) -> dict:
    """Exemples selon les critères, avec statut, défauts, différences IA / humain et lignes JSONL."""
    tid = require_tenant()
    docs, validations = _select(db, tid, c)
    seen: dict[str, str] = {}
    examples = []
    for d in docs:  # du plus récent au plus ancien : la version la plus récente d'un doublon est gardée
        fields = [f for f in sorted(d.fields, key=lambda f: f.id) if (f.value or "").strip()
                  and f.status in ("ok", "corrige")]  # fmt: skip
        bank_removed = [f.name for f in fields if f.name in BANK_FIELDS] if c.get("exclude_bank", True) else []
        fields = [f for f in fields if f.name not in bank_removed]
        issues = _check(d, fields)
        dup_key = d.sha256 or hashlib.sha256(_key(d.ocr_text or "").encode()).hexdigest()
        text_key = hashlib.sha256(_key(d.ocr_text or "").encode()).hexdigest() if (d.ocr_text or "").strip() else None
        original = seen.get(dup_key) or (seen.get(text_key) if text_key else None)
        if original:
            status = "doublon"
            issues = [{"code": "doublon", "message": f"{ISSUES['doublon']} ({original})"}, *issues]
        else:
            seen[dup_key] = d.filename
            if text_key:
                seen[text_key] = d.filename
            status = "non_conforme" if issues else "conforme"
        ev = validations.get(d.id)
        examples.append({"doc": d, "fields": fields, "issues": issues, "status": status, "validation": ev,
                         "bank_removed": bank_removed})  # fmt: skip
    return {"docs": docs, "examples": examples}


def _in_text(name: str, value: str, text: str) -> bool:
    """La valeur figure-t-elle dans le texte ? Dates et montants comparés une fois normalisés (« 27/10/2026 » ↔
    « 2026-10-27 », « 100 000 » ↔ « 100000 »), les jetons d'anonymisation étant présents tels quels."""
    kind = _kind(name)
    if kind == "date":
        target = parse_date(value)
        found = {parse_date(m) for m in re.findall(r"\d{1,4}[/.\-]\d{1,2}[/.\-]\d{2,4}", text)}
        return target is None or target in found
    if kind == "nombre":
        n = to_number(value)
        nums = {to_number(m) for m in re.findall(r"\d[\d   .,]*\d|\d", text)}
        return n is None or n in nums
    return _key(value) in _key(text)


def _render(ex: dict, c: dict) -> tuple[dict, list[dict], dict, list[str]]:
    """Ligne JSONL d'un exemple, différences (valeurs telles qu'exportées), jetons et avertissements."""
    d, fields = ex["doc"], ex["fields"]
    text = (d.ocr_text or "")[:MAX_TEXT]
    warnings = ["Texte tronqué à 8 000 caractères."] if len(d.ocr_text or "") > MAX_TEXT else []
    values = {f.name: f.value.strip() for f in fields}
    ai = {f.name: (f.original_value or "").strip() for f in fields}
    tokens: dict = {}
    if c.get("anonymize", True):
        text, values, ai, tokens = _anonymize(text, values, ai)
    if c.get("exclude_bank", True):  # IBAN restés dans le texte (sans champ dédié) : masqués aussi
        m = Masker()
        text = re.sub(
            r"\b[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]{4}){2,7}(?:[ -]?\d{1,3})?\b", lambda x: m.token("IBAN", x.group(0)), text
        )
    hors_texte = [n for n, v in values.items() if not _in_text(n, v, text)]
    if hors_texte:
        warnings.append("Valeur absente du texte OCR (corrigée à la lecture humaine ?) : " + ", ".join(hors_texte))
    diff = [
        {"name": f.name, "type": _kind(f.name), "ai": ai.get(f.name) or None, "human": values[f.name],
         "corrected": f.status == "corrige"}
        for f in fields
    ]  # fmt: skip
    answer = json.dumps(
        {"doc_type": d.doc_type, "language": d.language or "fr",
         "fields": {n: {"value": v, "confidence": 1.0} for n, v in values.items()}},
        ensure_ascii=False,
    )  # fmt: skip
    prompt = USER_PROMPT.replace("{{EXAMPLES}}", "").replace("{{TEXT}}", text)
    fmt = c["format"]
    if fmt == "chat":
        line = {"messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt},
                             {"role": "assistant", "content": answer}]}  # fmt: skip
    elif fmt == "prompt_completion":
        line = {"prompt": f"{SYSTEM_PROMPT}\n\n{prompt}", "completion": answer}
    else:
        annotated = []
        for x in diff:
            start = text.find(x["human"])
            annotated.append({"name": x["name"], "value": x["human"], "ai_value": x["ai"], "corrected": x["corrected"],
                              "type": x["type"], "start": start if start >= 0 else None,
                              "end": start + len(x["human"]) if start >= 0 else None})  # fmt: skip
        ev = ex["validation"]
        line = {
            "id": str(d.uuid), "doc_type": d.doc_type, "language": d.language or "fr", "text": text,
            "fields": annotated,
            "provenance": {"validated_at": d.validated_at.isoformat() if d.validated_at else None,
                           "validated_by": f"user:{ev.user_id}" if ev else None,
                           "corrected_fields": [x["name"] for x in diff if x["corrected"]]},
        }  # fmt: skip
    return line, diff, tokens, warnings


def criteria_out(c: dict) -> dict:
    """Critères tels qu'enregistrés dans l'historique (aucune donnée personnelle)."""
    return {**c, "date_from": c["date_from"].isoformat() if c.get("date_from") else None,
            "date_to": c["date_to"].isoformat() if c.get("date_to") else None}  # fmt: skip


def preview(db: Session, c: dict, page: int = 1, size: int = 10, status: str | None = None) -> dict:
    data = prepare(db, c)
    ex = data["examples"]
    counts = {s: sum(e["status"] == s for e in ex) for s in ("conforme", "non_conforme", "doublon")}
    by_issue: dict[str, int] = {}
    for e in ex:
        for i in {i["code"] for i in e["issues"]}:
            by_issue[i] = by_issue.get(i, 0) + 1
    exported = counts["conforme"] + (0 if c.get("exclude_invalid", True) else counts["non_conforme"])
    shown = [e for e in ex if not status or e["status"] == status]
    items = []
    for e in shown[(page - 1) * size : page * size]:
        _, diff, tokens, warnings = _render(e, c)
        d, ev = e["doc"], e["validation"]
        items.append({
            "document": {"id": str(d.uuid), "filename": d.filename, "doc_type": d.doc_type,
                         "doc_type_label": d.doc_type_label},
            "status": e["status"],
            "included": e["status"] == "conforme"
            or (e["status"] == "non_conforme" and not c.get("exclude_invalid", True)),
            "issues": e["issues"], "warnings": warnings, "fields": diff, "masked": tokens,
            "bank_removed": e["bank_removed"],
            "validated_at": d.validated_at.isoformat() if d.validated_at else None,
            "validated_by": ev.user.full_name if ev and ev.user else None,
            "corrections": sum(1 for x in diff if x["corrected"]),
        })  # fmt: skip
    compat = compatibility(c["format"], c["target"])
    warnings = []
    if c["target"] == "openai" and compat["level"] == OK and exported < 10:
        warnings.append(f"OpenAI exige au moins 10 exemples : {exported} seraient exportés.")
    if not c.get("anonymize", True):
        warnings.append("Anonymisation désactivée : le fichier contiendra des données personnelles (RGPD).")
    if not c.get("exclude_bank", True):
        warnings.append("Coordonnées bancaires incluses : déconseillé.")
    if not c.get("exclude_invalid", True) and counts["non_conforme"]:
        warnings.append(f"{counts['non_conforme']} exemple(s) non conforme(s) seraient inclus : confirmation requise.")
    return {
        "selected": len(ex), **counts, "exportable": exported, "by_issue": by_issue,
        "issue_labels": ISSUES, "compatibility": compat, "warnings": warnings,
        "corrections": sum(1 for e in ex for f in e["fields"] if f.status == "corrige"),
        "items": items, "page": page, "size": size, "total": len(shown),
    }  # fmt: skip


# ─────────────────────────── génération et historique ───────────────────────────


def generate(db: Session, user: User, c: dict, confirm_nonconforming: bool) -> FinetuneExport:
    tid = require_tenant()
    compat = compatibility(c["format"], c["target"])
    row = FinetuneExport(tenant_id=tid, created_by=user.id, criteria=criteria_out(c), format=c["format"],
                         target=c["target"], status="echec", excluded={}, manifest=[])  # fmt: skip
    db.add(row)
    try:
        if compat["level"] == NO:
            raise ValueError(f"Format incompatible avec {TARGETS[c['target']]} : {compat['message']}")
        ex = prepare(db, c)["examples"]
        row.selected = len(ex)
        row.conforming = sum(e["status"] == "conforme" for e in ex)
        nonconf = [e for e in ex if e["status"] == "non_conforme"]
        include_nc = not c.get("exclude_invalid", True)
        if include_nc and nonconf and not confirm_nonconforming:
            raise ValueError(f"{len(nonconf)} exemple(s) non conforme(s) : confirmez explicitement leur inclusion.")
        keep = [e for e in ex if e["status"] == "conforme" or (include_nc and e["status"] == "non_conforme")]
        excluded: dict[str, int] = {}
        for e in ex:
            if e not in keep:
                code = e["issues"][0]["code"] if e["issues"] else "autre"
                excluded[code] = excluded.get(code, 0) + 1
        row.excluded = excluded
        row.nonconforming_included = sum(e["status"] == "non_conforme" for e in keep)
        if not keep:
            raise ValueError("Aucun exemple ne respecte les critères : rien n'a été exporté.")
        lines, manifest = [], []
        for n, e in enumerate(keep, 1):
            line, diff, _, _ = _render(e, c)
            lines.append(json.dumps(line, ensure_ascii=False))
            manifest.append({"line": n, "document": str(e["doc"].uuid), "doc_type": e["doc"].doc_type,
                             "status": e["status"], "validated_at": e["doc"].validated_at.isoformat()
                             if e["doc"].validated_at else None,
                             "validated_by": e["validation"].user_id if e["validation"] else None,
                             "corrected_fields": [x["name"] for x in diff if x["corrected"]]})  # fmt: skip
        content = ("\n".join(lines) + "\n").encode()
        row.file_ref = save_file(content, ".jsonl")  # chiffré au repos (storage)
        row.file_size, row.sha256 = len(content), hashlib.sha256(content).hexdigest()
        row.filename = f"documind_finetune_{c['format']}_{utcnow():%Y%m%d_%H%M}.jsonl"
        row.expires_at = utcnow() + dt.timedelta(days=settings.FINETUNE_RETENTION_DAYS)
        row.exported, row.manifest, row.status = len(keep), manifest, "termine"
    except ValueError as exc:
        row.error = str(exc)
    db.flush()
    log_action(db, user.id, "quality.finetune_export", "finetune_export", row.id,
               {"statut": row.status, "format": row.format, "cible": row.target, "exportes": row.exported,
                "anonymise": c.get("anonymize", True), "bancaire_exclu": c.get("exclude_bank", True),
                "non_conformes_inclus": row.nonconforming_included})  # fmt: skip
    db.commit()
    return row


def purge_expired(db: Session, tid: int) -> None:
    """Fichiers arrivés à échéance : supprimés du stockage ; l'historique (sans donnée personnelle) reste."""
    for row in db.query(FinetuneExport).filter(
        FinetuneExport.tenant_id == tid, FinetuneExport.file_ref.isnot(None), FinetuneExport.expires_at < utcnow()
    ):
        with contextlib.suppress(Exception):  # un fichier déjà absent ne doit pas bloquer la page
            delete_file(row.file_ref)
        row.file_ref = None
    db.commit()


def export_out(row: FinetuneExport, names: dict[int, str], detail: bool = False) -> dict:
    out = {
        "id": str(row.uuid), "created_at": row.created_at.isoformat(), "created_by": names.get(row.created_by),
        "criteria": row.criteria, "format": row.format, "format_label": FORMATS[row.format]["label"],
        "target": row.target, "target_label": TARGETS.get(row.target, row.target), "status": row.status,
        "selected": row.selected, "conforming": row.conforming, "nonconforming_included": row.nonconforming_included,
        "exported": row.exported, "excluded": row.excluded, "filename": row.filename, "file_size": row.file_size,
        "sha256": row.sha256, "available": bool(row.file_ref), "expires_at": row.expires_at.isoformat()
        if row.expires_at else None, "downloads": row.downloads, "error": row.error,
    }  # fmt: skip
    if detail:
        out["manifest"] = row.manifest
    return out


def history(db: Session) -> list[dict]:
    tid = require_tenant()
    purge_expired(db, tid)
    rows = db.query(FinetuneExport).filter(FinetuneExport.tenant_id == tid).order_by(FinetuneExport.id.desc())
    rows = rows.limit(100).all()
    ids = {r.created_by for r in rows if r.created_by}
    names = {u.id: u.full_name for u in db.query(User).filter(User.id.in_(ids))} if ids else {}
    return [export_out(r, names) for r in rows]


def download(db: Session, user: User, row: FinetuneExport) -> tuple[bytes, str]:
    purge_expired(db, row.tenant_id)
    if row.status != "termine":
        raise HTTPException(status_code=409, detail="Cet export a échoué : aucun fichier à télécharger.")
    if not row.file_ref:
        raise HTTPException(status_code=410, detail="Fichier expiré et supprimé : générez un nouvel export.")
    content = read_file(row.file_ref)
    if hashlib.sha256(content).hexdigest() != row.sha256:
        raise HTTPException(status_code=500, detail="Fichier altéré : empreinte différente de celle enregistrée.")
    row.downloads, row.last_download_at = row.downloads + 1, utcnow()
    log_action(db, user.id, "quality.finetune_download", "finetune_export", row.id, {"fichier": row.filename})
    db.commit()
    return content, row.filename


def overview(db: Session) -> dict:
    tid = require_tenant()
    valid = (Document.tenant_id == tid, Document.status.in_(("valide", "integre")))
    corrected_docs = db.query(func.count(Document.id)).filter(Document.tenant_id == tid,
                                                              Document.had_corrections.is_(True)).scalar()  # fmt: skip
    human = db.query(ValidationEvent.document_id).filter(
        ValidationEvent.tenant_id == tid, ValidationEvent.action == "validation", ValidationEvent.user_id.isnot(None)
    )
    human_corrections = (
        db.query(func.count(ExtractionField.id))
        .join(Document, Document.id == ExtractionField.document_id)
        .filter(*valid, ExtractionField.status == "corrige", Document.id.in_(human))
        .scalar()
    )
    default = default_criteria()
    p = prepare(db, default)["examples"]
    exports = db.query(func.count(FinetuneExport.id)).filter(FinetuneExport.tenant_id == tid,
                                                             FinetuneExport.status == "termine").scalar()  # fmt: skip
    last_change = max(
        [x for x in (
            db.query(func.max(Document.validated_at)).filter(*valid).scalar(),
            db.query(func.max(ValidationEvent.created_at)).filter(ValidationEvent.tenant_id == tid,
                                                                  ValidationEvent.action == "correction").scalar(),
        ) if x] or [None]
    )  # fmt: skip
    conforming = sum(e["status"] == "conforme" for e in p)
    last_export = db.query(FinetuneExport).filter(FinetuneExport.tenant_id == tid).order_by(FinetuneExport.id.desc())
    last_export = last_export.first()
    types = (
        db.query(Document.doc_type, Document.doc_type_label, func.count(Document.id))
        .filter(*valid)
        .group_by(Document.doc_type, Document.doc_type_label)
        .all()
    )
    merged: dict[str, dict] = {}
    for t, label, n in types:
        item = merged.setdefault(t, {"id": t, "label": label, "count": 0})
        item["count"] += n
    if last_export and last_export.status == "echec":
        state = ("erreur", "Le dernier export a échoué")
    elif conforming:
        state = ("pret", "Prêt : des exemples conformes peuvent être exportés")
    else:
        state = ("vide", "Aucun exemple exportable avec les critères par défaut")
    return {
        "state": state[0], "state_label": state[1], "checked_at": utcnow().isoformat(),
        "updated_at": last_change.isoformat() if last_change else None,
        "stats": {"corrected_documents": corrected_docs, "human_corrections": human_corrections,
                  "conforming": conforming, "exports": exports},
        "doc_types": sorted(merged.values(), key=lambda x: -x["count"]),
        "formats": [{"id": k, **v} for k, v in FORMATS.items()],
        "targets": [{"id": k, "label": v} for k, v in TARGETS.items()],
        "compatibility": {f"{f}:{t}": compatibility(f, t) for f in FORMATS for t in TARGETS},
        "defaults": criteria_out(default), "retention_days": settings.FINETUNE_RETENTION_DAYS,
        "ner_enabled": bool(settings.GROQ_MASK_NAMES),
    }  # fmt: skip


def default_criteria() -> dict:
    return {"date_from": None, "date_to": None, "doc_types": [], "human_only": True, "corrected_only": True,
            "exclude_invalid": True, "anonymize": True, "exclude_bank": True, "format": "chat",
            "target": "openai"}  # fmt: skip
