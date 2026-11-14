"""Point d'entrée de l'API : démarrage (schéma, données initiales, tâches de fond), middlewares et routeurs."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import db_models  # noqa: F401  (enregistre toutes les tables)
from app.core import migrate
from app.core.config import check_security, settings
from app.core.database import Base, SessionLocal, engine
from app.core.security_headers import SecurityHeadersMiddleware
from app.core.seed import seed
from app.core.tenant_middleware import TenantMiddleware
from app.features.audit import seal as audit_seal
from app.features.extraction import jobs
from app.features.ingestion import service as ingest_service
from app.features.quality import service as quality_service
from app.routers import ROUTERS

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(name)s: %(message)s")
logger = logging.getLogger("documind")


@asynccontextmanager
async def lifespan(app: FastAPI):
    check_security()
    Base.metadata.create_all(bind=engine)
    migrate.run()
    with SessionLocal() as db:
        seed(db)
    quality_service.recover()
    n = jobs.recover()
    if n:
        logger.info("%s document(s) remis en file", n)
    ingest_service.start()
    audit_seal.start()
    yield
    audit_seal.stop()
    ingest_service.stop()
    jobs.shutdown()


# Documentation interactive : désactivée en production (réduction de la surface d'attaque)
_docs = {} if not settings.is_production else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="DocuMind AI", version="1.7.0", lifespan=lifespan, **_docs)

# Ordre : le dernier ajouté s'exécute en premier côté requête.
# 1. Tenant ajouté en premier → s'exécute en dernier (côté requête)
app.add_middleware(TenantMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

# 2. CORS ajouté en dernier → s'exécute en premier (côté requête)
#    et en dernier (côté réponse), donc il ajoute toujours les en-têtes
#    Access-Control-Allow-* même si TenantMiddleware renvoie 401/403.
_cors_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip() and o.strip() != "*"]
logger.info("CORS origines autorisées : %s", _cors_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition", "Retry-After"],
)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    """Pas de trace technique renvoyée au client (OWASP A05) ; le détail reste dans les journaux serveur."""
    logger.exception("Erreur non gérée sur %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Erreur interne du serveur"})


for router in ROUTERS:
    app.include_router(router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok"}
