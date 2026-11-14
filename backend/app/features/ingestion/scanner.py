"""Scanner réseau natif via WIA (Windows) ou SANE (Linux/Mac).
Sur Windows, utilise `wia` (pip install wia) pour scanner via le pilote WIA.
Sur Linux/Mac, utilise `sane` (commande `scanimage`)."""

import logging
import platform
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from app.core.config import settings

log = logging.getLogger("documind.scanner")


class ScannerError(Exception):
    pass


def scan_available() -> bool:
    """Vérifie qu'un scanner est disponible."""
    if platform.system() == "Windows":
        try:
            import wia

            return len(wia.get_devices()) > 0
        except ImportError:
            return False
    return shutil.which("scanimage") is not None


def scan_to_file(output_path: str, dpi: int = 200) -> str:
    """Scanne une page et l'enregistre dans output_path (PDF ou PNG)."""
    output_path = str(Path(output_path).resolve())
    if platform.system() == "Windows":
        try:
            import wia

            devices = wia.get_devices()
            if not devices:
                raise ScannerError("Aucun scanner WIA détecté.")
            device = devices[0]
            item = device.items[0]
            image = item.transfer()
            image.save(output_path)
            return output_path
        except ImportError:
            raise ScannerError("wia non installé : pip install wia") from None
        except Exception as exc:
            raise ScannerError(f"Échec WIA : {exc}") from exc
    if platform.system() == "Linux" or platform.system() == "Darwin":
        if not shutil.which("scanimage"):
            raise ScannerError("scanimage non installé (apt install sane-utils).")
        cmd = ["scanimage", "--format=pdf", f"--resolution={dpi}", f"--output-file={output_path}"]
        subprocess.run(cmd, check=True, timeout=60)
        return output_path
    raise ScannerError(f"Système non supporté : {platform.system()}")


def scan_and_ingest(db, user_id: int | None = None) -> dict:
    """Scanne une page et l'ingère dans DocuMind (fichier temporaire hors du dossier surveillé)."""
    from app.features.extraction import jobs
    from app.features.ingestion.service import IngestError, ingest_bytes

    ext = ".png" if platform.system() == "Windows" else ".pdf"  # WIA renvoie une image, SANE un PDF
    with tempfile.TemporaryDirectory(prefix="documind_scan_") as folder:
        tmp = Path(folder) / f"scan_{int(time.time())}{ext}"
        scan_to_file(str(tmp), settings.SCANNER_DPI)
        try:
            doc = ingest_bytes(db, tmp.name, tmp.read_bytes(), "scanner", user_id)
        except IngestError as exc:
            raise ScannerError(exc.detail) from exc
    db.commit()
    jobs.enqueue(doc.id)
    return {"ok": True, "document_id": str(doc.uuid), "filename": doc.filename}
