"""Détection de fraude par Isolation Forest (scikit-learn).

Un modèle par tenant (entraîné sur ses seules factures). joblib = pickle : charger un fichier altéré exécuterait
du code arbitraire (OWASP A08), d'où une empreinte HMAC-SHA256 vérifiée avant chaque chargement."""

import hashlib
import hmac
import logging
from pathlib import Path

import joblib
import numpy as np
from sqlalchemy.orm import Session, selectinload

from app.core.config import resolve_path, settings
from app.features.documents.models import Document
from app.features.rules.service import parse_date, to_number

log = logging.getLogger("documind.fraud_ml")
_models: dict[str, tuple[float, object]] = {}  # chemin → (mtime, modèle)


def _val(doc: Document, name: str):
    for f in doc.fields:
        if f.name == name:
            return f.value
    return None


def model_path(tid: int) -> Path:
    base = resolve_path(settings.FRAUD_ML_MODEL_PATH)
    return base.with_name(f"{base.stem}_t{tid}{base.suffix}")


def _signature(data: bytes) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), data, hashlib.sha256).hexdigest()


def _load(path: Path):
    sig = path.with_suffix(path.suffix + ".sig")
    if not sig.exists():
        raise ValueError("empreinte absente")
    mtime = path.stat().st_mtime
    cached = _models.get(str(path))
    if cached and cached[0] == mtime:
        return cached[1]
    data = path.read_bytes()
    if not hmac.compare_digest(_signature(data), sig.read_text().strip()):
        raise ValueError("empreinte invalide : fichier modifié hors de l'application")
    model = joblib.load(path)
    _models[str(path)] = (mtime, model)
    return model


def _features(doc: Document, supplier_stats: dict) -> list[float] | None:
    ttc = to_number(_val(doc, "montant_ttc"))
    if ttc is None:
        return None
    issued = parse_date(_val(doc, "date_emission"))
    day = issued.weekday() if issued else 0
    is_weekend = 1.0 if day >= 5 else 0.0
    supplier = (_val(doc, "fournisseur") or "").strip().lower()
    stats = supplier_stats.get(supplier, {})
    mean = stats.get("mean", 0.0)
    std = stats.get("std", 1.0) or 1.0
    zscore = (ttc - mean) / std if std > 0 else 0.0
    last = stats.get("last_date")
    days_since_last = float((issued - last).days) if (issued and last) else 30.0
    known_ribs = stats.get("ribs", set())
    current_rib = (_val(doc, "iban") or "").strip().upper()
    rib_changed = 1.0 if (known_ribs and current_rib and current_rib not in known_ribs) else 0.0
    return [float(ttc), float(zscore), float(day), is_weekend, float(days_since_last), rib_changed]


def _supplier_stats(db: Session, tid: int) -> dict:
    stats: dict = {}
    docs = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.doc_type == "facture", Document.status.in_(["valide", "integre"]))
        .all()
    )
    for d in docs:
        sup = (_val(d, "fournisseur") or "").strip().lower()
        ttc = to_number(_val(d, "montant_ttc"))
        if not sup or ttc is None:
            continue
        s = stats.setdefault(sup, {"amounts": [], "ribs": set(), "last_date": None})
        s["amounts"].append(ttc)
        rib = (_val(d, "iban") or "").strip().upper()
        if rib:
            s["ribs"].add(rib)
        issued = parse_date(_val(d, "date_emission"))
        if issued and (s["last_date"] is None or issued > s["last_date"]):
            s["last_date"] = issued
    for s in stats.values():
        arr = np.array(s["amounts"])
        s["mean"] = float(arr.mean()) if len(arr) else 0.0
        s["std"] = float(arr.std()) if len(arr) > 1 else 0.0
    return stats


def _fallback_zscore(features: list[float]) -> float:
    return min(1.0, abs(features[1]) / 3.0)


def score(db: Session, doc: Document) -> dict:
    """Score de fraude ML du document, avec le modèle de SON tenant."""
    tid = doc.tenant_id
    if tid is None:
        return {"score": 0.0, "method": "none", "features": []}
    feats = _features(doc, _supplier_stats(db, tid))
    if feats is None:
        return {"score": 0.0, "method": "none", "features": []}
    path = model_path(tid)
    if settings.FRAUD_ML_ENABLED and path.exists():
        try:
            raw = _load(path).decision_function([feats])[0]
            proba = 1.0 / (1.0 + np.exp(raw * 4))
            return {"score": round(float(proba), 3), "method": "ml", "features": feats}
        except Exception as exc:
            log.warning("Modèle ML refusé ou illisible (%s) → fallback z-score", exc)
    return {"score": round(_fallback_zscore(feats), 3), "method": "zscore", "features": feats}


def train(db: Session) -> dict:
    """Entraîne le modèle du tenant courant (route HTTP réservée aux admins)."""
    from sklearn.ensemble import IsolationForest

    from app.core.tenant_context import require_tenant

    tid = require_tenant()
    supplier_stats = _supplier_stats(db, tid)
    docs = (
        db.query(Document)
        .filter(Document.tenant_id == tid, Document.doc_type == "facture", Document.status.in_(["valide", "integre"]))
        .all()
    )
    samples = [f for d in docs if (f := _features(d, supplier_stats)) is not None]
    if len(samples) < 20:
        raise ValueError(f"Pas assez de données ({len(samples)} factures, minimum 20).")
    model = IsolationForest(n_estimators=200, contamination=0.05, random_state=42)
    model.fit(samples)
    path = model_path(tid)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, path)
    path.with_suffix(path.suffix + ".sig").write_text(_signature(path.read_bytes()))
    return {"trained_on": len(samples), "model": path.name}
