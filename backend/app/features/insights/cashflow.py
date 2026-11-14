"""Alertes de trésorerie + prévision ARIMA/Prophet."""

import datetime as dt
import logging

from sqlalchemy.orm import Session, selectinload  # type: ignore

from app.core.config import settings
from app.core.tenant_context import require_tenant
from app.features.documents.models import Document
from app.features.extraction.doctypes import num
from app.features.rules.service import parse_date

log = logging.getLogger("documind.cashflow")
HORIZON = 28
HISTORY = 180
MIN_HISTORY = 5


def _val(doc: Document, name: str):
    for f in doc.fields:
        if f.name == name:
            return f.value
    return None


def _fmt(n: float) -> str:
    return f"{n:,.0f}".replace(",", " ")


def _add_months(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    return dt.date(d.year + y, m + 1, 1)


def _forecast_arima(series: list[float], horizon: int) -> list[float]:
    try:
        from statsmodels.tsa.arima.model import ARIMA  # type: ignore

        if len(series) < 8:
            raise ValueError("Pas assez de points")
        model = ARIMA(series, order=(1, 1, 1))
        fit = model.fit()
        forecast = fit.forecast(steps=horizon)
        return [max(0.0, float(x)) for x in forecast]
    except Exception as exc:
        log.info("ARIMA indisponible (%s) → moyenne mobile", exc)
        window = min(4, len(series))
        avg = sum(series[-window:]) / window if series else 0.0
        return [avg] * horizon


def compute(db: Session) -> dict:
    tid = require_tenant()
    today = dt.date.today()
    docs = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.doc_type == "facture", Document.status.in_(["valide", "integre"]))
        .all()
    )

    hist_total, hist_n, upcoming, due_n = 0.0, 0, 0.0, 0
    weeks = [0.0] * (HORIZON // 7)
    monthly_series: dict[str, float] = {}

    for d in docs:
        ttc = num(_val(d, "montant_ttc"))
        if not ttc:
            continue
        issued, due = parse_date(_val(d, "date_emission")), parse_date(_val(d, "echeance"))

        if issued and today - dt.timedelta(days=HISTORY) <= issued <= today:
            hist_total, hist_n = hist_total + ttc, hist_n + 1
            key = issued.strftime("%Y-%m")
            monthly_series[key] = monthly_series.get(key, 0.0) + ttc

        if due and 0 <= (due - today).days < HORIZON:
            upcoming, due_n = upcoming + ttc, due_n + 1
            weeks[(due - today).days // 7] += ttc

    enough = hist_n >= MIN_HISTORY
    baseline = (hist_total / (HISTORY / 30)) * (HORIZON / 30) if enough else 0.0
    ratio = upcoming / baseline if baseline else None
    thr = settings.CASHFLOW_ALERT_RATIO
    alerts: list[dict] = []

    if ratio is not None and ratio >= thr:
        alerts.append(
            {
                "severity": "haute" if ratio >= 2 * thr else "moyenne",
                "message": (
                    f"Décaissements attendus sur {HORIZON} jours : {_fmt(upcoming)}, "
                    f"soit {round((ratio - 1) * 100)} % de plus "
                    f"que le rythme habituel ({_fmt(baseline)})."
                ),
            }
        )

    if upcoming > 0 and due_n >= 3:
        k = max(range(len(weeks)), key=lambda i: weeks[i])
        if weeks[k] / upcoming > 0.5:
            start = today + dt.timedelta(days=7 * k)
            alerts.append(
                {
                    "severity": "moyenne",
                    "message": (
                        f"{round(100 * weeks[k] / upcoming)} % des paiements à venir tombent la semaine du "
                        f"{start:%d/%m/%Y} ({_fmt(weeks[k])})."
                    ),
                }
            )

    series = sorted(monthly_series.items())[-6:]
    values = [v for _, v in series]
    horizon = 3
    forecast = _forecast_arima(values, horizon) if values else []
    last = dt.date.fromisoformat(series[-1][0] + "-01") if series else today.replace(day=1)
    forecast_out = [
        {
            "month": _add_months(last, i + 1).strftime("%Y-%m"),
            "amount": round(forecast[i]) if i < len(forecast) else None,
        }
        for i in range(horizon)
    ]

    return {
        "enough_history": enough,
        "horizon_days": HORIZON,
        "monthly_average": round(hist_total / (HISTORY / 30)),
        "baseline": round(baseline),
        "upcoming_total": round(upcoming),
        "ratio": round(ratio, 2) if ratio else None,
        "threshold": thr,
        "history_count": hist_n,
        "weekly": [
            {"week_start": (today + dt.timedelta(days=7 * i)).isoformat(), "total": round(w)}
            for i, w in enumerate(weeks)
        ],
        "forecast": forecast_out,
        "alerts": alerts,
    }
