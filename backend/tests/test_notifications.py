"""Notifications centralisées : déduplication, lu / archivé par utilisateur, droits par rôle, préférences."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.db_models  # noqa: F401  (enregistre tous les modèles)
from app.core.database import Base
from app.features.notifications import service
from app.features.notifications.models import Notification
from app.features.users.models import Tenant, User

TABLES = (
    "tenants",
    "users",
    "documents",
    "extraction_fields",
    "notifications",
    "notification_states",
    "notification_preferences",
)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[Base.metadata.tables[t] for t in TABLES])
    s = sessionmaker(bind=engine)()
    s.add_all([Tenant(id=1, name="A", slug="a"), Tenant(id=2, name="B", slug="b")])
    for i, (role, tid) in enumerate(
        [("admin", 1), ("operateur", 1), ("auditeur", 1), ("superviseur", 1), ("admin", 2)], start=1
    ):
        s.add(User(id=i, tenant_id=tid, email=f"u{i}@x.mg", full_name=f"U{i}", hashed_password="x", role=role))
    s.commit()
    yield s
    s.close()


def user(db, uid):
    return db.get(User, uid)


def pub(db, key="k", category="documents", priority="moyenne", tid=1, **kw):
    n = service.publish(db, tid, category=category, priority=priority, title="T", message="M", dedup_key=key, **kw)
    db.commit()
    return n


def test_same_alert_is_stored_once_and_not_renotified_unless_worse(db):
    admin = user(db, 1)
    n = pub(db)
    service.mark(db, n, admin, read=True)
    db.commit()
    pub(db)  # recalcul identique : pas de doublon, reste lue
    assert db.query(Notification).count() == 1
    assert service.unread(db, admin, 1) == 0
    pub(db, priority="elevee")  # aggravation : redevient non lue
    assert service.unread(db, admin, 1) == 1


def test_summary_alert_renotifies_when_count_grows(db):
    admin = user(db, 1)
    n = pub(db, count=3)
    service.mark(db, n, admin, read=True)
    db.commit()
    pub(db, count=2)
    assert service.unread(db, admin, 1) == 0
    pub(db, count=5)
    assert service.unread(db, admin, 1) == 1


def test_read_state_is_personal(db):
    n = pub(db)
    service.mark(db, n, user(db, 1), read=True)
    db.commit()
    assert service.unread(db, user(db, 1), 1) == 0
    assert service.unread(db, user(db, 2), 1) == 1  # l'opérateur ne l'a pas lue


def test_roles_and_tenants_are_respected(db):
    pub(db, key="f", category="finance")
    pub(db, key="r", category="rh")
    pub(db, key="other", category="documents", tid=2)
    seen = lambda uid: {i["category"] for i in service.listing(db, user(db, uid), 1)["items"]}  # noqa: E731
    assert seen(2) == set()  # opérateur : ni finance ni RH, ni l'autre espace
    assert seen(3) == {"finance"}  # auditeur : pas les alertes RH (données personnelles)
    assert seen(4) == {"finance", "rh"}
    fin = db.query(Notification).filter_by(dedup_key="f").one()
    assert service.visible(db, user(db, 2), 1, fin.uuid) is None


def test_archive_hides_and_keeps_history(db):
    admin = user(db, 1)
    n = pub(db)
    service.mark(db, n, admin, archived=True)
    db.commit()
    assert service.listing(db, admin, 1)["total"] == 0
    archived = service.listing(db, admin, 1, status="archived")
    assert archived["total"] == 1 and archived["items"][0]["read"] is True
    service.mark(db, n, admin, archived=False)
    db.commit()
    assert service.listing(db, admin, 1)["total"] == 1


def test_preferences_filter_display_but_never_hide_important_alerts(db):
    sup = user(db, 4)
    pub(db, key="f1", category="finance", priority="moyenne")
    pub(db, key="f2", category="finance", priority="elevee")
    pub(db, key="d1", category="documents", priority="faible")
    prefs = service.preferences(db, sup)
    prefs["categories"]["finance"] = False
    prefs["min_priority"] = "moyenne"
    service.save_preferences(db, sup, 1, prefs)
    db.commit()
    keys = {i["title"] + i["priority"] for i in service.listing(db, sup, 1)["items"]}
    assert keys == {"Televee"}  # finance masquée sauf l'alerte élevée ; « faible » sous le seuil
    assert db.query(Notification).count() == 3  # détection intacte : rien n'est supprimé


def test_mark_all_read_only_touches_visible_notifications(db):
    pub(db, key="d", category="documents")
    pub(db, key="f", category="finance")
    assert service.mark_all_read(db, user(db, 2), 1) == 1
    db.commit()
    assert service.unread(db, user(db, 4), 1) == 2


def test_quality_source_is_deduplicated_per_week(db, monkeypatch):
    import datetime as dt

    from app.features.insights import learning

    monkeypatch.setattr(learning, "drift", lambda _db: {"alerts": ["Dérive possible : confiance en baisse."]})
    for _ in range(3):
        service._quality(db, 1, dt.date(2026, 11, 27))
        db.commit()
    rows = db.query(Notification).all()
    assert len(rows) == 1 and rows[0].category == "qualite" and rows[0].link == "/insights"
    service._quality(db, 1, dt.date(2026, 12, 7))  # semaine suivante : nouvelle alerte si la dérive persiste
    db.commit()
    assert db.query(Notification).count() == 2
