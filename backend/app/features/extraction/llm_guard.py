"""Contrôle de ce qui part vers le LLM externe : types de documents autorisés, masquage, interrupteur et traçage.

Tout se joue avant l'envoi et échoue côté prudence : un doute sur le type, un masquage ou un audit impossible
empêchent l'envoi, et le document passe par l'extraction locale."""

import hashlib
import logging
import re
import threading
import unicodedata
from typing import Any

from sqlalchemy import text as sql_text

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.tenant_context import get_tenant
from app.features.audit.service import log_action
from app.features.extraction.classification import MIN_SCORE, title_type, type_scores
from app.features.users.models import Tenant

log = logging.getLogger("documind.llm_guard")


class LLMBlocked(RuntimeError):
    """Envoi refusé par la politique (ce n'est pas une panne) : le document reste traité localement."""


# Mentions qui gardent un document en local, quel que soit son type apparent (texte sans accents, en minuscules)
SENSITIVE = {
    "bulletin de paie": re.compile(r"bulletin (de )?(paie|salaire)|fiche de paie|payslip|salaire net"),
    "CV": re.compile(r"curriculum vitae"),
    "relevé bancaire": re.compile(r"releve (de compte|bancaire)|bank statement|account statement"),
    "pièce d'identité": re.compile(
        r"carte (nationale )?d.identite|passeport|passport|permis de conduire|identity card"
    ),
    "document médical": re.compile(
        r"ordonnance medicale|compte.?rendu (medical|d.hospitalisation|operatoire)|dossier medical"
        r"|certificat medical|securite sociale|medical record"
    ),
}


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def allowed_types() -> frozenset[str]:
    return frozenset(t.strip() for t in settings.GROQ_ALLOWED_TYPES.split(",") if t.strip())


def blocked_reason(text: str, stored_type: str | None = None) -> str | None:
    """Motif de refus, ou None si le document peut partir. Liste d'autorisation : un type inconnu ou incertain
    reste en local. `stored_type` : type déjà enregistré pour ce document (sinon déduit du texte)."""
    plain = _plain(text)
    for label, pattern in SENSITIVE.items():
        if pattern.search(plain):
            return f"mention sensible : {label}"
    allowed = allowed_types()
    if stored_type:
        return None if stored_type in allowed else f"type non autorisé : {stored_type}"
    if title := title_type(text):  # le titre est l'indice le plus fiable, le corps peut citer d'autres documents
        return None if title[0] in allowed else f"type non autorisé : {title[0]}"
    # Sans titre, les mots-clés doivent désigner un seul type : un rapport qui cite factures et reçus reste en local
    strong = [t for t, score in type_scores(text).items() if score >= MIN_SCORE]
    if len(strong) != 1:
        return "type incertain"
    return None if strong[0] in allowed else f"type non autorisé : {strong[0]}"


# ───────── Masquage ─────────
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]{4}){2,7}(?:[ -]?\d{1,3})?\b")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Préfixe international ou 0 initial : ni les montants (« 1 344 000 ») ni les dates ne correspondent
_PHONE = re.compile(r"(?<![\w+.,/-])(?:\+\d{1,3}[ .-]?\(?\d\)?|0\d{1,2})(?:[ .-]?\d{2,3}){3,4}(?![\w,/-])")
_TOKEN = re.compile(r"\[(?:IBAN|EMAIL|TEL|NOM)_\d+\]")
MASK_RULE = (
    " Les jetons entre crochets comme [IBAN_1], [EMAIL_1], [TEL_1] ou [NOM_1] remplacent des données masquées : "
    "recopie-les tels quels à la place de la valeur."
)

_ner = None
_ner_lock = threading.Lock()


def _load_ner():
    """Modèle local spaCy pour les noms de personnes (requirements-ner.txt), chargé une seule fois.
    Absent alors que GROQ_MASK_NAMES est actif : l'exception empêche l'envoi."""
    global _ner
    with _ner_lock:
        if _ner is None:
            import spacy

            _ner = spacy.load(settings.GROQ_NER_MODEL)
    return _ner


class Masker:
    """Remplace les données identifiantes par des jetons le temps d'un appel, puis les rétablit dans la réponse."""

    def __init__(self) -> None:
        self._tokens: dict[str, str] = {}
        self._values: dict[str, str] = {}
        self.counts: dict[str, int] = {}

    def _token(self, kind: str, value: str) -> str:
        if value not in self._tokens:
            self.counts[kind] = self.counts.get(kind, 0) + 1
            token = f"[{kind}_{self.counts[kind]}]"
            self._tokens[value] = token
            self._values[token] = value
        return self._tokens[value]

    def token(self, kind: str, value: str) -> str:
        """Jeton stable pour une valeur connue (ex. champ « nom » d'un document), réutilisé partout où elle figure."""
        return self._token(kind, value)

    def mask(self, text: str) -> str:
        for kind, pattern in (("IBAN", _IBAN), ("EMAIL", _EMAIL), ("TEL", _PHONE)):
            text = pattern.sub(lambda m, k=kind: self._token(k, m.group(0)), text)
        if settings.GROQ_MASK_NAMES:
            names = {e.text.strip() for e in _load_ner()(text).ents if e.label_ == "PER"}
            for name in sorted(names, key=len, reverse=True):
                if len(name) >= 3 and not re.search(r"\d|\[", name):
                    text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", lambda _m, n=name: self._token("NOM", n), text)
        return text

    def unmask(self, value: Any) -> Any:
        """Rétablit les valeurs dans une réponse ; un jeton inventé par le modèle est retiré."""
        if isinstance(value, str):
            return _TOKEN.sub(lambda m: self._values.get(m.group(0), ""), value)
        if isinstance(value, dict):
            return {self.unmask(k): self.unmask(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.unmask(v) for v in value]
        return value


# ───────── Interrupteur et traçage ─────────
def trace(action: str, document_id: int | None, details: dict) -> None:
    """Entrée du journal d'audit, dans sa propre transaction et sans contenu du document.
    Tenant inconnu ou journal occupé : l'exception empêche l'envoi."""
    with SessionLocal() as db:
        db.execute(sql_text("SET LOCAL lock_timeout = '5s'"))
        entity = "document" if document_id else "llm"
        log_action(db, None, action, entity, document_id, details, tenant_id=get_tenant())
        db.commit()


def effective_mode() -> str:
    """« actif », « simulation » ou « coupe » ; un client listé dans GROQ_DISABLED_TENANTS est toujours coupé."""
    disabled = {s.strip() for s in settings.GROQ_DISABLED_TENANTS.split(",") if s.strip()}
    if disabled and (tid := get_tenant()) is not None:
        with SessionLocal() as db:
            if db.get(Tenant, tid).slug in disabled:
                return "coupe"
    return settings.GROQ_MODE


def refuse_document(reason: str, purpose: str, document_id: int | None) -> None:
    trace("llm.blocked", document_id, {"finalite": purpose, "motif": reason})
    raise LLMBlocked(reason)


def authorize(purpose: str, document_id: int | None, content: str, model: str, masked: dict[str, int]) -> None:
    """Dernier contrôle avant l'envoi. Une simulation trace ce qui serait parti, sans rien envoyer."""
    details = {
        "finalite": purpose,
        "modele": model,
        "caracteres": len(content),
        "empreinte_sha256": hashlib.sha256(content.encode()).hexdigest(),
        "masques": masked,
    }
    mode = effective_mode()
    if mode == "coupe":
        trace("llm.blocked", document_id, {**details, "motif": "envoi coupé"})
        raise LLMBlocked("envoi vers Groq coupé")
    if mode == "simulation":
        trace("llm.simulation", document_id, details)
        raise LLMBlocked("mode simulation : rien n'a été envoyé")
    trace("llm.send", document_id, details)
