"""Stockage des fichiers déposés, toujours chiffrés (Fernet) : sur S3 si activé et joignable, sinon sur disque."""

import base64
import hashlib
import uuid
from pathlib import Path

from cryptography.fernet import Fernet

from app.core.config import resolve_path, settings

MAGIC = b"DMENC1"
LOCAL = "local://"


def _fernet() -> Fernet:
    key = settings.FILE_ENCRYPTION_KEY.strip()
    if not key:
        key = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest()).decode()
    return Fernet(key.encode())


def encrypt(content: bytes) -> bytes:
    return MAGIC + _fernet().encrypt(content)


def decrypt(data: bytes) -> bytes:
    """Les fichiers antérieurs au chiffrement (sans en-tête) sont rendus tels quels."""
    return _fernet().decrypt(data[len(MAGIC) :]) if data.startswith(MAGIC) else data


def _local_path(stored: str) -> Path:
    return resolve_path(stored.removeprefix(LOCAL))


def save_file(content: bytes, ext: str) -> str:
    """Chiffre puis enregistre ; retourne la référence à conserver en base."""
    blob = encrypt(content)
    name = f"{uuid.uuid4().hex}{ext}"
    if settings.S3_ENABLED:
        from app.core import s3 as s3_service

        ref = s3_service.put(blob, name)
        if ref:
            return ref
    folder = resolve_path(settings.UPLOAD_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(blob)
    return str(path)


def read_file(stored: str) -> bytes:
    """Lit et déchiffre depuis S3 ou le disque."""
    if stored.startswith("s3://"):
        from app.core import s3 as s3_service

        return decrypt(s3_service.get(stored))
    return decrypt(_local_path(stored).read_bytes())


def delete_file(stored: str) -> None:
    """Droit à l'oubli : retire le fichier du support (S3 ou disque)."""
    if stored.startswith("s3://"):
        from app.core import s3 as s3_service

        s3_service.delete(stored)
    else:
        _local_path(stored).unlink(missing_ok=True)
