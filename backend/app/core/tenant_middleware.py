"""Middleware qui extrait le tenant_id du JWT et le stocke dans le ContextVar."""

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.security import decode_token
from app.core.tenant_context import clear_tenant, set_tenant


class TenantMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        clear_tenant()
        header = request.headers.get("Authorization", "")
        if header.startswith("Bearer "):
            token = header.removeprefix("Bearer ").strip()
            if token:
                try:
                    payload = decode_token(token)
                    tenant_id = payload.get("tenant")
                    if isinstance(tenant_id, int):
                        set_tenant(tenant_id)
                except Exception:
                    pass
        try:
            response = await call_next(request)
        finally:
            clear_tenant()
        return response
