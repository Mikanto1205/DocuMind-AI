import email
import hashlib
import imaplib
import logging
import shutil
import threading
import time
from email import policy
from pathlib import Path

from app.core.config import resolve_path, settings
from app.core.database import SessionLocal
from app.core.storage import save_file
from app.core.tenant_context import default_tenant_id, get_tenant
from app.features.audit import service as audit_service
from app.features.documents.models import Document, ValidationEvent
from app.features.extraction import jobs

log = logging.getLogger("documind.ingest")
EXT_MIME = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".webp": "image/webp",
}
# Signatures binaires : le contenu doit correspondre à l'extension (OWASP « Unrestricted File Upload »)
MAGIC = {
    "application/pdf": (b"%PDF",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/tiff": (b"II*\x00", b"MM\x00*"),
    "image/webp": (b"RIFF",),
}
_stop = threading.Event()


class IngestError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


def validate(name: str | None, content: bytes) -> tuple[str, str, str]:
    name = Path(name or "document").name
    ext = Path(name).suffix.lower()
    mime = EXT_MIME.get(ext)
    if not mime:
        raise IngestError(415, f"Format non pris en charge : {name} (PDF, PNG, JPG, TIFF, WEBP)")
    if not content:
        raise IngestError(400, f"{name} est vide")
    if len(content) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise IngestError(413, f"{name} dépasse {settings.MAX_UPLOAD_MB} Mo")
    if not content.startswith(MAGIC[mime]) or (mime == "image/webp" and content[8:12] != b"WEBP"):
        raise IngestError(400, f"{name} : le contenu ne correspond pas à un fichier {ext[1:].upper()} valide")
    return name[-255:], ext, mime


def _resolve_tenant(db, tenant_id: int | None) -> int:
    """Retourne le tenant_id : explicite, sinon celui de la requête, sinon le tenant par défaut configuré."""
    if tenant_id is not None:
        return tenant_id
    tid = get_tenant()
    if tid is not None:
        return tid
    try:
        return default_tenant_id(db)
    except RuntimeError as exc:
        raise IngestError(500, str(exc)) from exc


def ingest_bytes(
    db, name: str | None, content: bytes, source: str, user_id: int | None = None, tenant_id: int | None = None
) -> Document:
    """Valide, chiffre, enregistre. Le commit et la mise en file sont faits par l'appelant."""
    tid = _resolve_tenant(db, tenant_id)
    name, ext, mime = validate(name, content)
    doc = Document(
        tenant_id=tid,
        filename=name,
        stored_path=save_file(content, ext),
        mime_type=mime,
        size_bytes=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        status="uploaded",
        source=source,
        uploaded_by=user_id,
    )
    db.add(doc)
    db.flush()
    db.add(
        ValidationEvent(
            tenant_id=tid,
            document_id=doc.id,
            user_id=user_id,
            action="upload",
            details={"fichier": name, "source": source},
        )
    )
    # Empreinte plutôt que nom de fichier (souvent nominatif : CV_Prénom_Nom.pdf) dans le journal inaltérable
    audit_service.log_action(
        db, user_id, "document.upload", "document", doc.id, {"sha256": doc.sha256[:16], "source": source}, tenant_id=tid
    )
    return doc


def _scan_inbox() -> None:
    inbox = resolve_path(settings.INBOX_DIR)
    inbox.mkdir(parents=True, exist_ok=True)
    for p in sorted(inbox.iterdir()):
        if not p.is_file() or p.suffix.lower() not in EXT_MIME or time.time() - p.stat().st_mtime < 3:
            continue
        dest = "traites"
        try:
            with SessionLocal() as db:
                doc = ingest_bytes(db, p.name, p.read_bytes(), "dossier", tenant_id=default_tenant_id(db))
                db.commit()
                doc_id = doc.id
            jobs.enqueue(doc_id)
        except Exception as exc:
            log.warning("Fichier ignoré %s : %s", p.name, exc)
            dest = "erreurs"
        target = inbox / dest
        target.mkdir(exist_ok=True)
        shutil.move(str(p), str(target / f"{int(time.time())}_{p.name}"))


def _poll_mail() -> None:
    with imaplib.IMAP4_SSL(settings.IMAP_HOST, settings.IMAP_PORT) as imap:
        imap.login(settings.IMAP_USER, settings.IMAP_PASSWORD)
        imap.select(settings.IMAP_FOLDER)
        _, data = imap.search(None, "UNSEEN")
        for num in data[0].split():
            _, parts = imap.fetch(num, "(RFC822)")
            msg = email.message_from_bytes(parts[0][1], policy=policy.default)
            for att in msg.iter_attachments():
                name = att.get_filename() or ""
                if Path(name).suffix.lower() not in EXT_MIME:
                    continue
                try:
                    with SessionLocal() as db:
                        doc = ingest_bytes(
                            db, name, att.get_payload(decode=True) or b"", "email", tenant_id=default_tenant_id(db)
                        )
                        db.commit()
                        doc_id = doc.id
                    jobs.enqueue(doc_id)
                except Exception as exc:
                    log.warning("Pièce jointe ignorée %s : %s", name, exc)


def _loop() -> None:
    last_mail = 0.0
    while not _stop.wait(settings.INBOX_INTERVAL):
        try:
            _scan_inbox()
        except Exception:
            log.exception("Erreur du dossier surveillé")
        if settings.IMAP_HOST and time.time() - last_mail >= settings.IMAP_INTERVAL:
            last_mail = time.time()
            try:
                _poll_mail()
            except Exception:
                log.exception("Erreur de lecture e-mail")


def start() -> None:
    threading.Thread(target=_loop, daemon=True, name="ingest").start()


def stop() -> None:
    _stop.set()


def status() -> dict:
    return {
        "folder": {"enabled": True, "path": str(resolve_path(settings.INBOX_DIR))},
        "email": {"enabled": bool(settings.IMAP_HOST), "host": settings.IMAP_HOST or None},
    }
