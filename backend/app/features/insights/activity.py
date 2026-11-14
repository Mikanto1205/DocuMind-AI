"""Activité documentaire : statistiques, évolution, répartition des anomalies et priorités."""

# Ligne magique pour dire au linter : "Cette fonction est exportée et utilisée ailleurs"
__all__ = ["activity"]

import datetime as dt

from sqlalchemy import func  # type: ignore
from sqlalchemy.orm import Session  # type: ignore

from app.core.tenant_context import require_tenant
from app.features.anomalies.models import Anomaly
from app.features.documents.models import Document


def activity(
    db: Session, days: int = 30, start_date: str | None = None, end_date: str | None = None, page: int = 1
) -> dict:
    tid = require_tenant()

    # ──────────────────────────────────────────────
    # 0. Gestion de la période
    # ──────────────────────────────────────────────
    if start_date and end_date:
        try:
            date_debut = dt.datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=dt.UTC)
            date_fin = dt.datetime.strptime(end_date, "%Y-%m-%d").replace(hour=23, minute=59, second=59, tzinfo=dt.UTC)
        except ValueError:
            date_fin = dt.datetime.now(dt.UTC)
            date_debut = date_fin - dt.timedelta(days=days)
    else:
        date_fin = dt.datetime.now(dt.UTC)
        date_debut = date_fin - dt.timedelta(days=days)

    # ──────────────────────────────────────────────
    # 1. Statistiques opérationnelles (7 KPI)
    # ──────────────────────────────────────────────
    base_query = db.query(Document).filter(
        Document.tenant_id == tid, Document.created_at >= date_debut, Document.created_at <= date_fin
    )

    total_docs = base_query.count()
    total_valides = base_query.filter(Document.status.in_(["valide", "integre", "validated"])).count()
    total_en_attente = base_query.filter(
        Document.status.in_(["uploaded", "recu", "pending", "a_valider", "processing", "en_analyse"])
    ).count()
    total_rejetes = base_query.filter(Document.status.in_(["rejete", "rejected"])).count()

    total_anomalies = (
        db.query(Anomaly)
        .filter(Anomaly.tenant_id == tid, Anomaly.created_at >= date_debut, Anomaly.created_at <= date_fin)
        .count()
    )

    taux_traitement = round((total_valides / total_docs * 100), 1) if total_docs else 0

    temps_moyen_query = (
        db.query(func.avg(Document.processing_seconds))
        .filter(
            Document.tenant_id == tid,
            Document.created_at >= date_debut,
            Document.created_at <= date_fin,
            Document.processing_seconds.isnot(None),
        )
        .scalar()
    )
    temps_moyen = round(temps_moyen_query, 1) if temps_moyen_query else 0

    # ──────────────────────────────────────────────
    # 2. Données pour les graphiques (Évolution)
    # ──────────────────────────────────────────────
    evolution_data = []
    delta_days = (date_fin.date() - date_debut.date()).days + 1

    all_docs_period = (
        db.query(Document.created_at, Document.status)
        .filter(Document.tenant_id == tid, Document.created_at >= date_debut, Document.created_at <= date_fin)
        .all()
    )

    for i in range(delta_days - 1, -1, -1):
        day = date_fin.date() - dt.timedelta(days=i)
        evolution_data.append(
            {
                "date": day.strftime("%d %b"),
                "recus": 0,
                "traites": 0,
                "attente": 0,
            }
        )

    date_index = {day["date"]: day for day in evolution_data}

    for created_at, status in all_docs_period:
        day_str = created_at.strftime("%d %b")
        if day_str in date_index:
            date_index[day_str]["recus"] += 1
            if status in ["valide", "integre", "validated"]:
                date_index[day_str]["traites"] += 1
            elif status in ["uploaded", "recu", "pending", "a_valider", "processing", "en_analyse"]:
                date_index[day_str]["attente"] += 1

    # ──────────────────────────────────────────────
    # 3. Répartition des anomalies (Pour le donut)
    # ──────────────────────────────────────────────
    anomalies_par_type = (
        db.query(Anomaly.kind, func.count(Anomaly.id))
        .filter(Anomaly.tenant_id == tid, Anomaly.created_at >= date_debut, Anomaly.created_at <= date_fin)
        .group_by(Anomaly.kind)
        .all()
    )

    anomaly_labels = {
        "champ_manquant": "Champs manquants",
        "ocr_error": "Erreurs de lecture OCR",
        "incoherence": "Données incohérentes",
        "doublon": "Doublons",
        "fraude": "Risque de fraude",
    }

    anomalies_repartition = []
    for kind, count in anomalies_par_type:
        anomalies_repartition.append({"name": anomaly_labels.get(kind, kind or "Autres"), "value": count})

    # ──────────────────────────────────────────────
    # 4. Priorités de traitement (Paginées)
    # ──────────────────────────────────────────────
    per_page = 3
    offset = (page - 1) * per_page

    # On compte le TOTAL de documents en attente (pour la pagination)
    total_priorities = (
        db.query(Document)
        .filter(
            Document.tenant_id == tid,
            Document.status.in_(["uploaded", "recu", "a_valider", "processing", "en_analyse"]),
            Document.created_at >= date_debut,
            Document.created_at <= date_fin,
        )
        .count()
    )

    # On récupère les 3 documents de la page demandée
    top_priorities = (
        db.query(Document)
        .filter(
            Document.tenant_id == tid,
            Document.status.in_(["uploaded", "recu", "a_valider", "processing", "en_analyse"]),
            Document.created_at >= date_debut,
            Document.created_at <= date_fin,
        )
        .order_by(Document.escalated.desc(), Document.created_at.asc())
        .offset(offset)
        .limit(per_page)
        .all()
    )

    priorities_data = []
    for d in top_priorities:
        if d.escalated:
            level = "Urgent"
            color = "red"
        elif d.fraud_score and d.fraud_score > 50:
            level = "À vérifier"
            color = "amber"
        else:
            level = "En attente"
            color = "blue"

        priorities_data.append(
            {
                "id": str(d.uuid),
                "name": d.filename or f"Document_{d.id}",
                "details": d.doc_type_label or d.doc_type,
                "level": level,
                "color": color,
            }
        )

    # ──────────────────────────────────────────────
    # 5. Retour de l'API
    # ──────────────────────────────────────────────
    return {
        "stats": {
            "total_docs": total_docs,
            "total_valides": total_valides,
            "total_en_attente": total_en_attente,
            "total_en_erreur": total_anomalies,
            "total_rejetes": total_rejetes,
            "taux_traitement": taux_traitement,
            "temps_moyen": temps_moyen,
            "variation_docs": "+12%",
            "variation_valides": "+15%",
            "variation_attente": "-8%",
            "variation_erreur": "-27%",
            "variation_rejetes": "-5%",
            "variation_traitement": "+1.3%",
            "variation_temps": "-14%",
        },
        "evolution": evolution_data,
        "anomalies_repartition": anomalies_repartition,
        "priorities": priorities_data,
        "priorities_pagination": {
            "page": page,
            "per_page": per_page,
            "total": total_priorities,
            "total_pages": (total_priorities + per_page - 1) // per_page,
        },
    }
