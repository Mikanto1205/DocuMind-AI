"""Stockage objet S3 / RustFS / MinIO. Ne reçoit que des contenus déjà chiffrés par storage_service."""

import logging

from app.core.config import settings

log = logging.getLogger("documind.s3")
_client = None


def _get_client():
    global _client
    if _client is not None:
        return _client
    if not settings.S3_ENABLED:
        return None
    try:
        import boto3
        from botocore.exceptions import ClientError

        client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            region_name="us-east-1",
        )
        try:
            client.head_bucket(Bucket=settings.S3_BUCKET)
        except ClientError:
            client.create_bucket(Bucket=settings.S3_BUCKET)
        log.info("S3 connecté : %s / %s", settings.S3_ENDPOINT, settings.S3_BUCKET)
        _client = client
        return _client
    except Exception as exc:
        log.warning("S3 indisponible (%s) → stockage sur disque", exc)
        return None


def _split(stored: str) -> tuple[str, str]:
    bucket, key = stored.removeprefix("s3://").split("/", 1)
    return bucket, key


def put(blob: bytes, key: str) -> str | None:
    """Retourne la référence s3://… ou None si S3 est indisponible (l'appelant bascule sur le disque)."""
    c = _get_client()
    if c is None:
        return None
    c.put_object(Bucket=settings.S3_BUCKET, Key=key, Body=blob)
    return f"s3://{settings.S3_BUCKET}/{key}"


def get(stored: str) -> bytes:
    c = _get_client()
    if c is None:
        raise FileNotFoundError("S3 indisponible")
    from botocore.exceptions import ClientError

    bucket, key = _split(stored)
    try:
        return c.get_object(Bucket=bucket, Key=key)["Body"].read()
    except ClientError as exc:
        raise FileNotFoundError(f"Objet S3 introuvable : {key}") from exc


def delete(stored: str) -> None:
    c = _get_client()
    if c is None:
        log.warning("S3 indisponible : objet %s non supprimé", stored)
        return
    bucket, key = _split(stored)
    c.delete_object(Bucket=bucket, Key=key)
