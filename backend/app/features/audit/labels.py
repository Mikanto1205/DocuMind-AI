"""Libellés du journal d'audit : actions réellement enregistrées par le backend, et rôle de l'auteur à la date
de chaque événement. Lecture seule : les entrées signées (action, détails, empreintes) ne sont jamais modifiées.

Rôle à la date de l'événement : reconstitué à partir du journal lui-même (« user.create » enregistre le rôle
initial, « user.update » chaque rôle attribué, « auth.login » le rôle au moment de chaque connexion). Sans
trace antérieure à l'événement :
- aucun changement de rôle n'a jamais été tracé → le rôle actuel est aussi celui de l'époque (« actuel ») ;
- un changement est tracé plus tard → le rôle de l'époque est inconnu : on affiche le rôle actuel, signalé."""

import datetime as dt
import unicodedata
from bisect import bisect_right

from sqlalchemy.orm import Session

from app.features.audit.models import AuditLog
from app.features.users.models import User

ACTIONS = {
    # Connexions
    "auth.login": "Connexion réussie",
    "auth.login_failed": "Échec de connexion",
    # Documents
    "document.upload": "Document importé",
    "document.processed": "Document traité (lecture et extraction)",
    "document.reprocess": "Document relancé en traitement",
    "document.correction": "Champs du document corrigés",
    "document.validate": "Document validé",
    "document.reject": "Document rejeté",
    "document.delete": "Document supprimé",
    "document.integrate": "Document envoyé vers un système externe",
    "document.assignation": "Document assigné à un utilisateur",
    "document.escalade": "Document escaladé à un superviseur",
    "document.fin_escalade": "Escalade du document levée",
    "document.commentaire": "Commentaire ajouté au document",
    "export": "Documents validés exportés",
    # Anomalies et règles
    "anomaly.resolve": "Anomalie marquée comme résolue",
    "anomaly.reopen": "Anomalie rouverte",
    "rule.create": "Règle métier créée",
    "rule.update": "Règle métier modifiée",
    "rule.delete": "Règle métier supprimée",
    "rule.toggle": "Règle métier activée ou désactivée",
    "rule.duplicate": "Règle métier dupliquée",
    # Utilisateurs (« user.update » est précisé selon les champs modifiés)
    "user.create": "Utilisateur créé",
    "user.update": "Compte utilisateur modifié",
    "user.export": "Données d'un utilisateur exportées (RGPD)",
    "user.anonymize": "Utilisateur anonymisé (RGPD)",
    # Intégrations et modèles ERP
    "integration.create": "Connexion à un système externe créée",
    "integration.update": "Paramètres d'une intégration modifiés",
    "integration.connection": "Accès à un système externe modifiés",
    "integration.mapping": "Correspondances d'une intégration enregistrées",
    "integration.template": "Modèle ERP appliqué à une intégration",
    "integration.error": "Échec d'envoi vers un système externe",
    "erp_template.create": "Modèle ERP créé",
    "erp_template.update": "Modèle ERP modifié",
    "erp_template.reset": "Modèle ERP réinitialisé",
    "erp_template.delete": "Modèle ERP supprimé",
    # Journal et intégrité
    "audit.export": "Journal d'audit exporté (CSV)",
    "integrity.export": "Export signé du journal d'audit",
    "integrity.seal": "Journal d'audit scellé (signature)",
    "integrity.seal_tsa": "Scellé horodaté par un tiers de confiance",
    # Qualité, modèles et apprentissage
    "quality.reference": "Document ajouté au jeu de référence",
    "quality.reference_add": "Document ajouté au jeu de référence",
    "quality.reference_update": "Valeurs attendues du jeu de référence modifiées",
    "quality.reference_remove": "Document retiré du jeu de référence",
    "quality.reference_export": "Jeu de référence exporté",
    "quality.run": "Évaluation de l'extraction lancée",
    "quality.runs_export": "Historique des évaluations exporté",
    "purchase.anomaly_status": "Statut d'une anomalie d'achat modifié",
    "purchase.link": "Rapprochement de documents d'achat modifié",
    "contract.analyze": "Contrat analysé",
    "contract.review": "Analyse de contrat vérifiée",
    "contract.link": "Avenant ou annexe rattaché à un contrat",
    "contract.report": "Synthèse de contrat téléchargée",
    "contract.export": "Liste des contrats exportée",
    "finance.results_export": "Résultats de l'analyse financière exportés",
    "finance.forecast_export": "Prévisions financières exportées",
    "quality.baseline": "Évaluation de référence enregistrée",
    "quality.adopt": "Nouvelle configuration d'extraction adoptée",
    "quality.reject": "Configuration d'extraction refusée",
    "quality.alias": "Correspondance de champ validée",
    "quality.alias_reject": "Correspondance de champ refusée",
    "quality.alias_update": "Correspondance de champ modifiée",
    "quality.alias_disable": "Correspondance de champ désactivée",
    "quality.alias_enable": "Correspondance de champ réactivée",
    "quality.alias_delete": "Correspondance de champ désactivée",
    "quality.finetune_export": "Jeu de données de fine-tuning généré",
    "quality.finetune_download": "Jeu de données de fine-tuning téléchargé",
    "learning.start": "Apprentissage automatique lancé",
    "learning.promoted": "Exemples d'apprentissage adoptés",
    "learning.rejected": "Exemples d'apprentissage écartés",
    "learning.suggestion_refuse": "Suggestion d'apprentissage refusée",
    "rule_suggestion.accept": "Suggestion de règle acceptée",
    "rule_suggestion.refuse": "Suggestion de règle refusée",
    # Recherche vectorielle
    "vector.config": "Fournisseur d'embeddings configuré",
    "vector.disable": "Recherche vectorielle désactivée",
    "vector.reindex": "Réindexation des documents lancée",
    "vector.retry": "Nouvelle tentative d'indexation lancée",
    "vector.clean": "Index vectoriel nettoyé",
    # IA générative (Groq)
    "llm.send": "Données envoyées à l'IA (Groq)",
    "llm.blocked": "Envoi à l'IA bloqué (confidentialité)",
    "llm.simulation": "Envoi à l'IA simulé (mode test)",
    # Assistant
    "assistant.ask": "Question posée à l'assistant",
    "assistant.regenerate": "Réponse de l'assistant régénérée",
    "assistant.conversation_create": "Conversation créée",
    "assistant.conversation_delete": "Conversation supprimée",
    "assistant.conversation_share": "Partage d'une conversation modifié",
    "assistant.conversation_export": "Conversation exportée",
    "assistant.document_attach": "Document joint à une conversation",
    "assistant.history_delete": "Historique des conversations supprimé",
}
ROLE_ENTITIES = ("user.create", "user.update", "auth.login")  # rôle attribué, ou constaté à la connexion


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def matching_actions(text: str) -> list[str]:
    """Codes d'action dont le libellé contient le texte saisi (sans casse ni accents) : « document validé »."""
    t = _fold(text.strip())
    return [code for code, label in ACTIONS.items() if t and t in _fold(label)]


def label(entry: AuditLog, previous_role: str | None = None) -> str:
    """Libellé précis d'une entrée. « user.update » est détaillé d'après les champs réellement modifiés."""
    base = ACTIONS.get(entry.action)
    d = entry.details or {}
    if entry.action == "user.update":
        role = d.get("role")
        if role and previous_role and role != previous_role:
            return "Rôle utilisateur modifié"
        if d.get("is_active") is False:
            return "Compte utilisateur désactivé"
        if d.get("is_active") is True and len(d) == 1:
            return "Compte utilisateur réactivé"
        changed = [{"email": "e-mail", "nom": "nom", "password": "mot de passe"}[k]
                   for k in ("email", "nom", "password") if k in d]  # fmt: skip
        if changed:
            return "Compte utilisateur modifié (" + ", ".join(changed) + ")"
    if entry.action == "rule.toggle" and "active" in d:
        return "Règle métier activée" if d["active"] else "Règle métier désactivée"
    if entry.action == "assistant.conversation_share" and "partagee" in d:
        return "Conversation partagée avec l'équipe" if d["partagee"] else "Partage d'une conversation retiré"
    if entry.action == "export" and d.get("format"):
        return f"Documents validés exportés ({str(d['format']).upper()})"
    if base:
        return base
    family, _, verb = entry.action.partition(".")
    return f"{family.capitalize()} : {verb.replace('_', ' ')}" if verb else entry.action


class RoleHistory:
    """Rôle de chaque utilisateur à une date donnée (position dans le journal), d'après le journal lui-même."""

    def __init__(self, db: Session, tid: int):
        self.changes: dict[int, list[tuple[int, str]]] = {}
        rows = (
            db.query(AuditLog.id, AuditLog.entity_id, AuditLog.details)
            .filter(AuditLog.tenant_id == tid, AuditLog.entity == "user", AuditLog.action.in_(ROLE_ENTITIES))
            .order_by(AuditLog.id)
        )
        for log_id, user_id, details in rows:
            role = (details or {}).get("role")
            if user_id and role:
                self.changes.setdefault(user_id, []).append((log_id, role))

    def at(self, user_id: int, log_id: int, current: str) -> tuple[str, str]:
        """(rôle, provenance) : « historique » (tracé avant l'événement), « actuel » (jamais modifié depuis),
        « actuel_non_trace » (modifié plus tard, rôle de l'époque inconnu)."""
        hist = self.changes.get(user_id, [])
        i = bisect_right([h[0] for h in hist], log_id)
        if i:
            return hist[i - 1][1], "historique"
        return current, "actuel" if not hist else "actuel_non_trace"

    def before(self, user_id: int, log_id: int) -> str | None:
        """Rôle connu avant l'entrée (pour savoir si une modification de compte a changé le rôle)."""
        hist = self.changes.get(user_id, [])
        i = bisect_right([h[0] for h in hist], log_id - 1)
        return hist[i - 1][1] if i else None


def table_rows(db: Session, tid: int, entries: list[AuditLog]) -> list[dict]:
    """Lignes du tableau : date, auteur et son rôle à la date de l'événement, action précise, description,
    résultat, pseudonyme de l'adresse IP. Aucune adresse e-mail ni adresse IP réelle (jamais enregistrée)."""
    ids = {e.user_id for e in entries if e.user_id} | {
        e.entity_id for e in entries if e.entity == "user" and e.entity_id
    }
    users = {u.id: u for u in db.query(User).filter(User.id.in_(ids))} if ids else {}
    roles = RoleHistory(db, tid)
    names = entity_names(db, entries)
    out = []
    for e in entries:
        actor = users.get(e.user_id) if e.user_id else None
        prev = roles.before(e.entity_id, e.id) if e.action == "user.update" and e.entity_id else None
        target = users.get(e.entity_id) if e.entity == "user" and e.entity_id else None
        if actor:
            role, source = roles.at(actor.id, e.id, actor.role)
            user = {"name": actor.full_name, "role": role, "role_source": source, "kind": "utilisateur"}
        elif e.user_id:  # compte supprimé depuis : l'identifiant reste dans le journal signé
            user = {"name": f"Utilisateur n°{e.user_id} (supprimé)", "role": None, "role_source": None,
                    "kind": "utilisateur"}  # fmt: skip
        elif e.action == "auth.login_failed" and target:  # auteur inconnu : seul le compte visé est connu
            role, source = roles.at(target.id, e.id, target.role)
            user = {"name": target.full_name, "role": role, "role_source": source, "kind": "compte_vise"}
        else:
            user = {"name": "Système", "role": None, "role_source": None, "kind": "systeme"}
        new_role = (e.details or {}).get("role") if e.action == "user.update" else None
        cat = category(e.action)
        out.append({
            "id": e.id,
            "ts": e.ts,
            "action": e.action,
            "action_label": label(e, prev),
            "category": cat,
            "category_label": CATEGORIES[cat],
            "description": describe(e, names, (prev, new_role)),
            "result": result(e.action),
            "result_label": RESULTS[result(e.action)],
            "ip": ip_of(e),
            "target": target.full_name if target and e.action.startswith("user.") else None,
            "user": user,
        })  # fmt: skip
    return out


# ─────────────────────────── catégories, résultat, description, détail ───────────────────────────

CATEGORIES = {
    "connexion": "Connexion",
    "creation": "Création",
    "modification": "Modification",
    "suppression": "Suppression",
    "validation": "Validation et décision",
    "consultation": "Consultation",
    "telechargement": "Export et téléchargement",
    "envoi": "Envoi vers un service externe",
    "traitement": "Traitement automatique",
}
RESULTS = {"reussie": "Réussie", "echouee": "Échouée", "refusee": "Refusée"}


def category(action: str) -> str:
    """Famille d'une action, d'après son code réel (aucune action inventée)."""
    family, _, verb = action.partition(".")
    if family == "auth":
        return "connexion"
    if action in ("export", "user.export") or verb.endswith(("export", "download")):
        return "telechargement"
    if action in ("document.integrate", "integration.error") or family == "llm":
        return "envoi"
    if action in ("assistant.ask", "assistant.regenerate"):
        return "consultation"
    if action in ("document.processed", "integrity.seal", "integrity.seal_tsa", "learning.start", "quality.run",
                  "quality.baseline", "vector.reindex", "vector.retry"):  # fmt: skip
        return "traitement"
    if verb in ("delete", "remove", "clean", "anonymize", "history_delete", "alias_delete", "conversation_delete"):
        return "suppression"
    if verb in ("validate", "reject", "adopt", "alias", "alias_reject", "promoted", "rejected", "suggestion_refuse"):
        return "validation"
    if verb in ("create", "upload", "duplicate", "reference", "reference_add", "conversation_create"):
        return "creation"
    return "modification"


def result(action: str) -> str:
    """Résultat de l'opération : les entrées sont écrites après l'opération, sauf échecs et refus explicites."""
    if action in ("auth.login_failed", "integration.error"):
        return "echouee"
    if action == "llm.blocked":
        return "refusee"
    return "reussie"


ENTITY_NAMES = {"document": "le document", "user": "le compte", "integration": "l'intégration",
                "erp_template": "le modèle ERP", "rule": "la règle", "rule_suggestion": "la suggestion de règle",
                "field_alias": "la correspondance",
                "finetune_export": "l'export", "assistant": "l'assistant", "llm": "l'IA (Groq)"}  # fmt: skip
SAFE_DETAILS = {  # détails techniques repris dans la description (jamais de données personnelles)
    "format": "format {}", "documents": "{} document(s)", "lignes": "{} ligne(s)", "cible": "vers {}",
    "motif": "motif : {}", "finalite": "finalité : {}", "modele": "modèle {}", "caracteres": "{} caractères",
    "erreur": "erreur : {}", "version": "version {}", "statut": "statut {}", "exportes": "{} exemple(s)",
    "type": "type {}", "engine": "moteur {}", "nom": "« {} »", "erp": "ERP {}", "champs": "champs : {}",
}  # fmt: skip


def entity_names(db: Session, entries: list[AuditLog]) -> dict[tuple[str, int], str]:
    """Nom lisible des éléments concernés (document, compte, intégration…), dans l'organisation courante."""
    from app.features.documents.models import Document
    from app.features.integrations.models import ErpTemplate, Integration
    from app.features.rules.models import BusinessRule

    wanted: dict[str, set[int]] = {}
    for e in entries:
        if e.entity_id:
            wanted.setdefault(e.entity, set()).add(e.entity_id)
    models = {"document": (Document, Document.filename), "user": (User, User.full_name),
              "integration": (Integration, Integration.name), "erp_template": (ErpTemplate, ErpTemplate.name),
              "rule": (BusinessRule, BusinessRule.name)}  # fmt: skip
    out = {}
    for entity, ids in wanted.items():
        if entity in models:
            model, col = models[entity]
            out.update({(entity, i): n for i, n in db.query(model.id, col).filter(model.id.in_(ids))})
    return out


def describe(e: AuditLog, names: dict, target_role: tuple[str | None, str | None] | None = None) -> str:
    """Explication de l'opération : élément concerné (par son nom) et précisions sûres tirées des détails."""
    what = ENTITY_NAMES.get(e.entity)
    name = names.get((e.entity, e.entity_id)) if e.entity_id else None
    parts = []
    if name:
        parts.append(f"{what or e.entity} « {name} »")
    elif e.entity_id and what:
        parts.append(f"{what} n°{e.entity_id} (supprimé depuis)" if e.entity in ("document", "user") else
                     f"{what} n°{e.entity_id}")  # fmt: skip
    elif what and e.entity in ("llm", "assistant"):
        parts.append(what)
    d = e.details or {}
    if e.action == "user.update" and target_role and target_role[1] and target_role[0] != target_role[1]:
        parts.append(f"rôle : {target_role[0] or 'non tracé'} → {target_role[1]}")
    for key, fmt in SAFE_DETAILS.items():
        v = d.get(key)
        if v not in (None, "", [], {}):
            v = ", ".join(map(str, v)) if isinstance(v, list) else v
            parts.append(fmt.format(str(v)[:80]))
    if e.action == "auth.login_failed":
        parts.append("mot de passe ou identifiant incorrect")
    text = " · ".join(parts)
    return text[:1].upper() + text[1:] if text else "—"


def ip_of(e: AuditLog) -> str | None:
    """Pseudonyme de l'adresse IP (HMAC) : l'adresse réelle n'est jamais enregistrée (RGPD)."""
    ip = (e.details or {}).get("ip")
    return str(ip) if ip else None


def event_detail(db: Session, tid: int, e: AuditLog) -> dict:
    """Détail complet d'un événement : identité, rôle, élément concerné, IP pseudonymisée, valeurs avant/après."""
    from app.features.documents.models import ValidationEvent

    row = table_rows(db, tid, [e])[0]
    changes = []
    d = e.details or {}
    if e.action == "user.update":
        roles = RoleHistory(db, tid)
        before = roles.before(e.entity_id, e.id) if e.entity_id else None
        for key, value in d.items():
            if key == "role":
                changes.append({"field": "rôle", "before": before, "after": value})
            elif key == "is_active":
                changes.append({"field": "compte actif", "before": None if value is None else (not value),
                                "after": value})  # fmt: skip
            else:
                changes.append({"field": {"email": "e-mail", "nom": "nom", "password": "mot de passe"}.get(key, key),
                                "before": None, "after": "modifié (valeur non conservée)"})  # fmt: skip
    elif e.action == "document.correction" and e.entity_id:
        # Valeurs avant / après conservées dans l'historique du document (même opération, à quelques secondes)
        ts = dt.datetime.fromisoformat(e.ts)
        ev = (
            db.query(ValidationEvent)
            .filter(ValidationEvent.tenant_id == tid, ValidationEvent.document_id == e.entity_id,
                    ValidationEvent.action == "correction", ValidationEvent.user_id == e.user_id,
                    ValidationEvent.created_at.between(ts - dt.timedelta(seconds=5), ts + dt.timedelta(seconds=5)))
            .first()
        )  # fmt: skip
        for field, v in (ev.details or {}).items() if ev else []:
            if isinstance(v, dict):
                changes.append({"field": field, "before": v.get("avant"), "after": v.get("apres")})
    elif e.action.endswith(("update", "toggle")):
        for key, value in d.items():
            if isinstance(value, dict) and {"avant", "apres"} & set(value):
                changes.append({"field": key, "before": value.get("avant"), "after": value.get("apres")})
            elif key != "ip":
                changes.append({"field": key, "before": None, "after": value})
    names = entity_names(db, [e])
    return {
        **row,
        "entity": {
            "type": e.entity,
            "label": ENTITY_NAMES.get(e.entity, e.entity),
            "id": e.entity_id,
            "name": names.get((e.entity, e.entity_id)) if e.entity_id else None,
        },  # fmt: skip
        "changes": changes,
        "integrity": {"hash": e.hash, "prev_hash": e.prev_hash},
    }
