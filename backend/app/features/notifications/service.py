"""Notifications centralisées : publication dédupliquée, visibilité par rôle, état lu / archivé par utilisateur,
préférences d'affichage, et relevé des alertes métier déjà calculées par les analyses.

Principe : les analyses existantes restent la seule source des alertes (aucune règle ni calcul n'est modifié ici) ;
ce module relit leurs résultats et les enregistre une fois (clé de déduplication), pour qu'elles restent
consultables après avoir quitté la page. Les préférences filtrent l'affichage, jamais la détection."""

import datetime as dt
import logging
import threading
import time

from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.tenant_context import tenant_scope
from app.features.notifications.models import Notification, NotificationPreference, NotificationState
from app.features.users.models import User

log = logging.getLogger("documind.notifications")

SUPERVISION = ("admin", "superviseur", "auditeur")
MANAGERS = ("admin", "superviseur")
ALL_ROLES = ("admin", "superviseur", "auditeur", "operateur")
# Catégories réellement alimentées par une analyse du projet, et rôles qui ont accès à la page concernée
CATEGORIES: dict[str, tuple[str, tuple[str, ...]]] = {
    "finance": ("Finance et trésorerie", SUPERVISION),
    "documents": ("Documents", ALL_ROLES),
    "contrats": ("Contrats", SUPERVISION),
    "rh": ("Ressources humaines", MANAGERS),  # données personnelles : pas d'accès auditeur aux alertes RH
    "achats": ("Achats", SUPERVISION),
    "livraisons": ("Livraisons", SUPERVISION),
    "qualite": ("Qualité et conformité", SUPERVISION),
    "integrations": ("Intégrations", MANAGERS),
}
PRIORITIES = ("info", "faible", "moyenne", "elevee", "critique")
RANK = {p: i for i, p in enumerate(PRIORITIES)}
ALWAYS_SHOWN = ("elevee", "critique")  # importantes et critiques : jamais masquées par les préférences
EVENTS = ("enregistrement", "modification", "suppression", "activation", "import_export", "echec")
SEVERITY = {"haute": "elevee", "elevee": "elevee", "eleve": "elevee", "moyenne": "moyenne", "modere": "moyenne",
            "basse": "faible", "faible": "faible", "info": "info", "critique": "critique"}  # fmt: skip
DEFAULTS = {
    "events": dict.fromkeys(EVENTS, True),
    "categories": dict.fromkeys(CATEGORIES, True),
    "min_priority": "info",
    "toast_duration": 5,
}


# ─────────────────────────────── Publication ───────────────────────────────


def _audience(roles) -> str | None:
    roles = tuple(roles or ())
    return None if not roles or set(roles) >= set(ALL_ROLES) else "," + ",".join(sorted(roles)) + ","


def publish(
    db: Session,
    tid: int,
    *,
    category: str,
    priority: str,
    title: str,
    message: str,
    dedup_key: str,
    link: str | None = None,
    type: str = "alerte",
    document_id: int | None = None,
    payload: dict | None = None,
    roles=None,
    count: int | None = None,
) -> Notification:
    """Crée la notification, ou met à jour celle qui porte la même clé sans la redéclencher.

    Elle redevient non lue (pour tous) seulement si la situation s'aggrave : priorité plus élevée, ou nombre
    d'éléments en hausse (count) pour une alerte de synthèse."""
    priority = priority if priority in RANK else "info"
    roles = roles if roles is not None else CATEGORIES.get(category, ("", ALL_ROLES))[1]
    data = {**(payload or {}), **({"count": count} if count is not None else {})}
    now = dt.datetime.now(dt.UTC)
    n = db.query(Notification).filter(Notification.tenant_id == tid, Notification.dedup_key == dedup_key).first()
    if n is None:
        n = Notification(tenant_id=tid, kind=category, type=type, category=category, priority=priority,
                         severity=priority, title=title[:200], message=message, link=link, dedup_key=dedup_key,
                         audience=_audience(roles), document_id=document_id, payload=data or None,
                         created_at=now)  # fmt: skip
        try:
            with db.begin_nested():
                db.add(n)
        except IntegrityError:  # créée au même moment par une autre synchronisation
            return db.query(Notification).filter_by(tenant_id=tid, dedup_key=dedup_key).one()
        return n
    worse = RANK[priority] > RANK.get(n.priority, 0)
    grew = count is not None and count > int((n.payload or {}).get("count") or 0)
    n.title, n.message, n.link, n.payload, n.updated_at = title[:200], message, link, data or None, now
    if worse:
        n.priority = n.severity = priority
    if worse or grew:
        n.created_at = now
        db.query(NotificationState).filter(NotificationState.notification_id == n.id).delete()
    return n


# ─────────────────────────────── Préférences ───────────────────────────────


def preferences(db: Session, user: User) -> dict:
    row = db.query(NotificationPreference).filter(NotificationPreference.user_id == user.id).first()
    saved = (row.settings if row else None) or {}
    return {
        "events": {**DEFAULTS["events"], **{k: bool(v) for k, v in (saved.get("events") or {}).items() if k in EVENTS}},
        "categories": {**DEFAULTS["categories"],
                       **{k: bool(v) for k, v in (saved.get("categories") or {}).items() if k in CATEGORIES}},
        "min_priority": saved.get("min_priority") if saved.get("min_priority") in RANK else DEFAULTS["min_priority"],
        "toast_duration": saved.get("toast_duration") if saved.get("toast_duration") in (3, 5, 8) else 5,
    }  # fmt: skip


def save_preferences(db: Session, user: User, tid: int, data: dict) -> dict:
    row = db.query(NotificationPreference).filter(NotificationPreference.user_id == user.id).first()
    if row is None:
        row = NotificationPreference(tenant_id=tid, user_id=user.id, settings={})
        db.add(row)
    row.settings = data
    db.flush()
    return preferences(db, user)


def categories_for(role: str) -> list[dict]:
    return [{"key": k, "label": label} for k, (label, roles) in CATEGORIES.items() if role in roles]


# ─────────────────────────────── Consultation ───────────────────────────────


def _query(db: Session, user: User, tid: int, status: str, prefs: dict | None):
    st = NotificationState
    q = (
        db.query(Notification, st)
        .outerjoin(st, and_(st.notification_id == Notification.id, st.user_id == user.id))
        .filter(
            Notification.tenant_id == tid,
            or_(Notification.audience.is_(None), Notification.audience.contains(f",{user.role},")),
            or_(Notification.user_id.is_(None), Notification.user_id == user.id),
        )
    )
    from app.features.documents.access import hidden_ids

    hidden = hidden_ids(db, tid, user)
    if hidden:  # notification liée à un document sensible : invisible pour les rôles sans accès
        q = q.filter(or_(Notification.document_id.is_(None), Notification.document_id.notin_(hidden)))
    if status == "archived":
        q = q.filter(st.archived_at.is_not(None))
    else:
        q = q.filter(st.archived_at.is_(None))
        if status == "unread":
            q = q.filter(st.read_at.is_(None))
    if prefs is not None:
        cats = [k for k, on in prefs["categories"].items() if on]
        allowed = [p for p in PRIORITIES if RANK[p] >= RANK[prefs["min_priority"]]]
        q = q.filter(
            or_(
                Notification.priority.in_(ALWAYS_SHOWN),
                and_(or_(Notification.category.in_(cats), Notification.category.is_(None)),
                     Notification.priority.in_(allowed)),
            )
        )  # fmt: skip
    return q


def view(n: Notification, state: NotificationState | None) -> dict:
    return {
        "id": str(n.uuid),
        "type": n.type or "alerte",
        "category": n.category,
        "category_label": CATEGORIES.get(n.category or "", (None,))[0],
        "priority": n.priority or "info",
        "title": n.title,
        "message": n.message,
        "link": n.link or (f"/documents/{n.document.uuid}" if n.document else None),
        "read": bool(state and state.read_at),
        "archived": bool(state and state.archived_at),
        "created_at": n.created_at.isoformat() if n.created_at else None,
        "updated_at": n.updated_at.isoformat() if n.updated_at else None,
    }


def listing(db, user, tid, *, status="all", category=None, priority=None, days=None, type=None, limit=20, skip=0):
    q = _query(db, user, tid, status, preferences(db, user))
    if category:
        q = q.filter(Notification.category == category)
    if priority:
        q = q.filter(Notification.priority == priority)
    if type:
        q = q.filter(Notification.type == type)
    if days:
        q = q.filter(Notification.created_at >= dt.datetime.now(dt.UTC) - dt.timedelta(days=days))
    total = q.count()
    rows = q.order_by(Notification.created_at.desc(), Notification.id.desc()).offset(skip).limit(limit).all()
    return {"items": [view(n, s) for n, s in rows], "total": total, "unread": unread(db, user, tid)}


def unread(db: Session, user: User, tid: int) -> int:
    return _query(db, user, tid, "unread", preferences(db, user)).count()


def _state(db: Session, n: Notification, user: User) -> NotificationState:
    s = db.query(NotificationState).filter_by(notification_id=n.id, user_id=user.id).first()
    if s is None:
        s = NotificationState(notification_id=n.id, user_id=user.id)
        db.add(s)
    return s


def visible(db: Session, user: User, tid: int, uuid) -> Notification | None:
    """La notification, seulement si le rôle et le destinataire de l'utilisateur y donnent accès."""
    row = _query(db, user, tid, "all", None).filter(Notification.uuid == uuid).first()
    row = row or _query(db, user, tid, "archived", None).filter(Notification.uuid == uuid).first()
    return row[0] if row else None


def mark(db: Session, n: Notification, user: User, *, read: bool | None = None, archived: bool | None = None):
    s, now = _state(db, n, user), dt.datetime.now(dt.UTC)
    if read is not None:
        s.read_at = now if read else None
    if archived is not None:
        s.archived_at = now if archived else None
        if archived and s.read_at is None:
            s.read_at = now  # archiver vaut lecture
    db.flush()


def mark_all_read(db: Session, user: User, tid: int) -> int:
    rows = _query(db, user, tid, "unread", None).all()
    for n, _ in rows:
        mark(db, n, user, read=True)
    return len(rows)


# ─────────────────────────────── Relevé des alertes métier ───────────────────────────────
# Chaque source relit une analyse existante ; la clé de déduplication fixe la durée de vie d'une alerte.


def _d(iso: str | None) -> str:
    return dt.date.fromisoformat(iso[:10]).strftime("%d/%m/%Y") if iso else "date inconnue"


def _week(today: dt.date) -> str:
    y, w, _ = today.isocalendar()
    return f"{y}-S{w:02d}"


def _finance(db: Session, tid: int, today: dt.date) -> None:
    from app.features.finance import forecast, results
    from app.features.insights import cashflow

    for a in cashflow.compute(db).get("alerts", []):
        rise = a["message"].startswith("Décaissements")
        publish(db, tid, category="finance", priority=SEVERITY.get(a["severity"], "moyenne"),
                title="Décaissements prévisionnels élevés" if rise else "Paiements concentrés sur une semaine",
                message=a["message"], link="/analyses?pilier=finance",
                dedup_key=f"finance:tresorerie:{'hausse' if rise else 'concentration'}:{_week(today)}")  # fmt: skip
    data = forecast.compute(results.load(db, tid), 1, today)
    for f in data["flows"] + data["undated"]:
        if f.get("late_days", 0) > 0 and f["nature"] == "confirme":
            out = f["kind"] == "decaissement"
            ref = f.get("reference") or f["document"]["filename"]
            publish(db, tid, category="finance", priority="moyenne",
                    title="Facture fournisseur échue non réglée" if out else "Facture client échue non encaissée",
                    message=f"{ref} ({f.get('party') or 'tiers non identifié'}) : échue le {_d(f['due'])}, "
                            f"en retard de {f['late_days']} jour(s).",
                    link="/analyses?pilier=finance",
                    dedup_key=f"finance:retard:{f['document']['id']}:{f['due']}")  # fmt: skip


def _documents(db: Session, tid: int, today: dt.date) -> None:
    from app.features.anomalies.models import Anomaly
    from app.features.documents.models import Document

    n = db.query(Anomaly).filter(Anomaly.tenant_id == tid, ~Anomaly.resolved, Anomaly.severity == "haute").count()
    if n:
        publish(db, tid, category="documents", priority="elevee", title="Anomalies documentaires à traiter",
                message=f"{n} anomalie(s) de gravité élevée non résolue(s) sur les documents traités.",
                link="/anomalies", dedup_key="documents:anomalies-elevees", count=n)  # fmt: skip
    for d in db.query(Document).filter(Document.tenant_id == tid, Document.status == "erreur"):
        publish(db, tid, category="documents", priority="moyenne", title="Échec du traitement d'un document",
                message=f"« {d.filename} » n'a pas pu être lu : relancez le traitement depuis sa fiche.",
                link=f"/documents/{d.uuid}", document_id=d.id, dedup_key=f"documents:erreur:{d.uuid}")  # fmt: skip


def _contracts(db: Session, tid: int, today: dt.date) -> None:
    from app.features.contracts.models import ContractAnalysis
    from app.features.contracts.service import _duplicates, current_deadlines

    analyses = db.query(ContractAnalysis).filter(ContractAnalysis.tenant_id == tid).all()
    copies = _duplicates(analyses)  # copies importées en double : écartées, comme dans la page Contrats
    for a in analyses:
        if a.document_id in copies:
            continue
        ref = ((a.result or {}).get("identification") or {}).get("reference") or {}
        name = (ref.get("value") if isinstance(ref, dict) else ref) or a.document.filename
        if a.risk_level == "eleve":
            publish(db, tid, category="contrats", priority="elevee", title="Contrat à risque élevé",
                    message=f"« {name} » présente un niveau de risque élevé : consultez sa fiche d'analyse.",
                    link="/analyses?pilier=contrats", document_id=a.document_id,
                    dedup_key=f"contrats:risque:{a.document.uuid}")  # fmt: skip
        for al in (current_deadlines(a, today) or {}).get("alerts", []):
            if al.get("date") and al.get("days_left", -1) >= 0:
                publish(db, tid, category="contrats", priority="moyenne", title="Échéance contractuelle proche",
                        message=f"« {name} » : {al.get('label') or 'échéance'} le {_d(al['date'])} "
                                f"(dans {al['days_left']} jour(s)).",
                        link="/analyses?pilier=contrats", document_id=a.document_id,
                        dedup_key=f"contrats:echeance:{a.document.uuid}:{al.get('label')}:{al['date']}")  # fmt: skip


def _hr(db: Session, tid: int, today: dt.date) -> None:
    from app.features.hr import service as hr

    alerts = [a for a in hr.overview(db, tid, None, None, "admin")["alerts"] if a.get("level") == "eleve"]
    if alerts:  # synthèse sans nom ni montant : le détail reste dans la page RH, selon les droits
        publish(db, tid, category="rh", priority="elevee", title="Alertes RH à examiner",
                message=f"{len(alerts)} alerte(s) RH de niveau élevé (documents, échéances, écarts entre documents).",
                link="/analyses?pilier=rh", dedup_key="rh:alertes-elevees", count=len(alerts))  # fmt: skip


def _purchases(db: Session, tid: int, today: dt.date) -> None:
    from app.features.purchases import service as purchases

    for a in purchases.snapshot(db, tid).anomalies:
        if a["status"] in purchases.OPEN and a["level"] == "eleve":
            publish(db, tid, category="achats", priority="elevee", title=a["title"], message=a["description"],
                    link="/analyses?pilier=achats", dedup_key=f"achats:{a['key']}")  # fmt: skip


def _deliveries(db: Session, tid: int, today: dt.date) -> None:
    from app.features.deliveries import service as deliveries

    for a in deliveries.overview(db, tid, None, None, "toutes", today)["anomalies"]:
        if a["level"] == "eleve" or a["type"] == "retard":
            publish(db, tid, category="livraisons", priority=SEVERITY.get(a["level"], "moyenne"),
                    title=a["type_label"], message=f"{a['reference']} : {a['description']}",
                    link="/analyses?pilier=livraisons",
                    dedup_key=f"livraisons:{a['type']}:{a['reference']}")  # fmt: skip


def _quality(db: Session, tid: int, today: dt.date) -> None:
    from app.features.insights import learning

    for i, text in enumerate(learning.drift(db).get("alerts", [])):
        publish(db, tid, category="qualite", priority="moyenne", title="Dérive possible du modèle d'extraction",
                message=text, link="/insights", dedup_key=f"qualite:derive:{i}:{_week(today)}")  # fmt: skip


def _integrations(db: Session, tid: int, today: dt.date) -> None:
    from app.features.integrations.models import IntegrationDelivery

    since = dt.datetime.now(dt.UTC) - dt.timedelta(days=7)
    rows = db.query(IntegrationDelivery).filter(
        IntegrationDelivery.tenant_id == tid, ~IntegrationDelivery.ok, IntegrationDelivery.created_at >= since
    )
    for d in rows:
        publish(db, tid, category="integrations", priority="moyenne",
                title=f"Échec d'envoi vers {d.integration.name}",
                message=f"« {d.document.filename} » n'a pas été transmis "
                        f"({'envoi automatique' if d.auto else 'envoi manuel'}) : consultez l'historique des envois.",
                link="/integrations", document_id=d.document_id, dedup_key=f"integrations:echec:{d.uuid}")  # fmt: skip


SOURCES = (_finance, _documents, _contracts, _hr, _purchases, _deliveries, _quality, _integrations)
INTERVAL = 300  # secondes entre deux relevés pour un même espace
_last: dict[int, float] = {}
_running: set[int] = set()
_lock = threading.Lock()


def sync(tid: int, today: dt.date | None = None) -> None:
    """Relève les alertes de toutes les sources. Une source en échec n'empêche pas les autres."""
    today = today or dt.date.today()
    with tenant_scope(tid), SessionLocal() as db:
        for source in SOURCES:
            try:
                source(db, tid, today)
                db.commit()
            except Exception:
                db.rollback()
                log.exception("Relevé des alertes impossible : %s", source.__name__)


def trigger(tid: int) -> None:
    """Lance un relevé en arrière-plan si le dernier date de plus de INTERVAL ; ne bloque jamais la requête."""
    with _lock:
        if tid in _running or time.monotonic() - _last.get(tid, -INTERVAL) < INTERVAL:
            return
        _running.add(tid)
        _last[tid] = time.monotonic()

    def run():
        try:
            sync(tid)
        finally:
            with _lock:
                _running.discard(tid)

    threading.Thread(target=run, name=f"notifications-{tid}", daemon=True).start()
