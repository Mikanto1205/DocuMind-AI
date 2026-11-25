import hmac
import time

import pytesseract
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.features.anomalies.models import Anomaly
from app.features.audit.models import AuditLog
from app.features.documents.models import Document
from app.features.extraction import ai_config
from app.features.extraction.llm import check_groq, quick_test
from app.features.extraction.ocr import _langs
from app.features.ingestion import scanner as scanner_service
from app.features.ingestion import service as ingest_service
from app.features.users.models import User

router = APIRouter(tags=["system"])


@router.get("/system")
def system(db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "superviseur"))):
    info: dict = {}
    try:
        db.execute(text("SELECT 1"))
        info["database"] = {"ok": True}
    except Exception as exc:
        info["database"] = {"ok": False, "error": str(exc)[:200]}
    info["llm"] = check_groq()
    try:
        info["tesseract"] = {
            "ok": True,
            "version": str(pytesseract.get_tesseract_version()),
            "languages": pytesseract.get_languages(config=""),
        }
    except Exception as exc:
        info["tesseract"] = {"ok": False, "error": "Tesseract introuvable : " + str(exc)[:150]}
    return info


@router.get("/system/ingestion")
def ingestion(user: User = Depends(get_current_user)):
    status = ingest_service.status()
    if user.role not in ("admin", "superviseur"):  # chemins et hôtes : détails d'infrastructure
        status["folder"].pop("path", None)
        status["email"].pop("host", None)
    return status


@router.get("/system/scanner")
def scanner_status(user: User = Depends(require_roles("admin", "superviseur"))):
    return {"available": scanner_service.scan_available()}


@router.post("/system/scanner/scan")
def scanner_scan(db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "superviseur"))):
    try:
        result = scanner_service.scan_and_ingest(db, user.id)
    except scanner_service.ScannerError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return result


@router.post("/system/self-test")
def self_test(user: User = Depends(require_roles("admin", "superviseur"))):
    out: dict = {}
    try:
        img = Image.new("RGB", (1100, 230), "white")
        draw = ImageDraw.Draw(img)
        font = ImageFont.load_default(size=44)
        draw.text((30, 30), "FACTURE N FA-2025-001", fill="black", font=font)
        draw.text((30, 120), "Montant TTC : 1 344 000 Ar", fill="black", font=font)
        t0 = time.time()
        ocr_out = pytesseract.image_to_string(img, lang=_langs())
        out["ocr"] = {
            "ok": "facture" in ocr_out.lower(),
            "seconds": round(time.time() - t0, 1),
            "text": ocr_out.strip()[:200],
        }
    except Exception as exc:
        out["ocr"] = {"ok": False, "error": str(exc)[:200]}
    try:
        r = quick_test()
        fields = r["result"].get("fields") if isinstance(r["result"], dict) else None
        out["llm"] = {
            "ok": bool(fields),
            "seconds": r["seconds"],
            "model": ai_config.active_model(),
            "result": r["result"],
        }
    except Exception as exc:
        out["llm"] = {"ok": False, "error": str(exc)[:200]}
    return out


def _metrics_scope(request: Request, db: Session) -> int | None:
    """Jeton Prometheus (METRICS_TOKEN) → métriques globales ; sinon admin/superviseur connecté → son tenant."""
    header = request.headers.get("Authorization", "")
    token = header.removeprefix("Bearer ").strip()
    if settings.METRICS_TOKEN and token and hmac.compare_digest(token, settings.METRICS_TOKEN):
        return None
    if not token:
        raise HTTPException(status_code=401, detail="Authentification requise", headers={"WWW-Authenticate": "Bearer"})
    user = get_current_user(token, db)
    if user.role not in ("admin", "superviseur"):
        raise HTTPException(status_code=403, detail="Accès refusé pour votre rôle")
    return user.tenant_id


@router.get("/metrics", response_class=PlainTextResponse)
def metrics(request: Request, db: Session = Depends(get_db)):
    tid = _metrics_scope(request, db)

    def scoped(q, model):
        return q if tid is None else q.filter(model.tenant_id == tid)

    lines = ["# TYPE documind_documents gauge"]
    for status, n in scoped(db.query(Document.status, func.count(Document.id)), Document).group_by(Document.status):
        lines.append(f'documind_documents{{status="{status}"}} {n}')
    open_anomalies = scoped(db.query(func.count(Anomaly.id)), Anomaly).filter(Anomaly.resolved.is_(False)).scalar() or 0
    audit_entries = scoped(db.query(func.count(AuditLog.id)), AuditLog).scalar() or 0
    lines += [
        "# TYPE documind_anomalies_open gauge",
        f"documind_anomalies_open {open_anomalies}",
        "# TYPE documind_audit_entries counter",
        f"documind_audit_entries {audit_entries}",
    ]
    return "\n".join(lines) + "\n"
