import logging
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# Dossier backend/ : les chemins relatifs du .env sont résolus depuis ici, quel que soit le cwd d'uvicorn
BASE_DIR = Path(__file__).resolve().parents[2]
_ENV_FILE = BASE_DIR / ".env"
WEAK_SECRETS = {
    "",
    "change-me",
    "change-me-in-dev",
    "remplacez-par-une-longue-valeur-aleatoire",
    "remplacez-par-une-longue-valeur-aleatoire-64-caracteres-minimum",
}

log = logging.getLogger("documind.config")


def resolve_path(value: str) -> Path:
    """Chemin absolu : relatif au dossier backend/ s'il n'est pas déjà absolu."""
    p = Path(value)
    return p if p.is_absolute() else (BASE_DIR / p).resolve()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_ENV_FILE, extra="ignore")

    # ─── Environnement : "production" active les contrôles bloquants ───
    ENVIRONMENT: str = "development"

    # ─── Base de données ───
    DATABASE_URL: str = "postgresql+psycopg://documind:documind_pwd@localhost:5432/documind"

    # ─── Sécurité ───
    SECRET_KEY: str = "change-me"
    FILE_ENCRYPTION_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15
    # Jeton statique pour Prometheus (vide = /api/metrics réservé aux admins/superviseurs connectés)
    METRICS_TOKEN: str = ""
    # Webhooks : autoriser les adresses du réseau privé (ERP interne). Boucle locale et métadonnées cloud
    # restent toujours interdites (protection SSRF).
    WEBHOOK_ALLOW_PRIVATE: bool = True
    # Tenant utilisé par l'ingestion sans utilisateur (dossier surveillé, e-mail)
    DEFAULT_TENANT_SLUG: str = "default"

    # ─── LLM (Groq, service externe : le texte des documents lui est envoyé) ───
    GROQ_API_KEY: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_MODEL: str = "qwen/qwen3.8-27b"
    # Longueur maximale d'une réponse (jetons)
    GROQ_MAX_TOKENS: int = 4096
    GROQ_TIMEOUT: int = 120
    # actif : envoi ; simulation : trace ce qui partirait, sans rien envoyer ; coupe : aucun envoi
    GROQ_MODE: Literal["actif", "simulation", "coupe"] = "actif"
    # Slugs des clients qui ne doivent jamais passer par Groq, séparés par des virgules
    GROQ_DISABLED_TENANTS: str = ""
    # Seuls ces types partent vers Groq ; tout autre type, ou un type incertain, reste en extraction locale
    GROQ_ALLOWED_TYPES: str = "facture,bon_commande,bon_livraison,recu"
    # Masquage local des noms de personnes : nécessite requirements-ner.txt, sinon plus aucun envoi
    GROQ_MASK_NAMES: bool = False
    GROQ_NER_MODEL: str = "fr_core_news_sm"
    FEWSHOT_EXAMPLES: int = 2

    # ─── Embeddings : Groq n'en propose pas. Désactivés sauf fournisseur compatible OpenAI (/embeddings) ───
    EMBED_ENABLED: bool = False
    EMBED_BASE_URL: str = ""
    EMBED_API_KEY: str = ""
    EMBED_MODEL: str = ""
    EMBED_TIMEOUT: int = 60
    # Fournisseur d'embeddings local (http://localhost…, ex. Ollama) : autorisé hors production par défaut
    EMBED_ALLOW_LOCAL: bool | None = None

    # ─── Tesseract OCR ───
    TESSERACT_CMD: str = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    OCR_LANGS: str = "fra+eng+ara"
    # Dossier tessdata à utiliser à la place de celui de Tesseract (relatif à backend/) ; vide = celui de Tesseract
    TESSDATA_DIR: str = ""
    OCR_DPI: int = 200
    MAX_PAGES: int = 10
    PREPROCESS: bool = True
    # Orientation (90°, 180°, 270°) détectée par Tesseract OSD : une page tournée était illisible (0 champ)
    PREPROCESS_ROTATE: bool = True

    # ─── Stockage local (fallback si S3 désactivé) ───
    UPLOAD_DIR: str = "../storage/uploads"
    # Exports de fine-tuning : fichier chiffré conservé ce nombre de jours, puis supprimé (historique conservé)
    FINETUNE_RETENTION_DAYS: int = 30
    MAX_UPLOAD_MB: int = 10

    # ─── Seuils ───
    CONFIDENCE_THRESHOLD: float = 0.85
    EXCEPTION_CONFIDENCE: float = 0.6
    RETENTION_YEARS: int = 10

    # ─── Audit ───
    AUDIT_SIGNING_KEY: str = ""
    # Anciennes clés publiques de signature (hex, séparées par des virgules) : leurs scellés restent vérifiables
    AUDIT_RETIRED_KEYS: str = ""
    AUDIT_SEAL_INTERVAL: int = 300

    # ─── Jeu de référence ───
    REFERENCE_TOLERANCE: float = 1.0
    # Boucle d'apprentissage : évaluation automatique après N documents corrigés puis validés (0 = désactivée)
    LEARNING_TRIGGER: int = 20

    # ─── Gain de temps ───
    MANUAL_MINUTES_PER_DOC: float = 6.0
    REVIEW_SECONDS_CLEAN: int = 45
    REVIEW_SECONDS_CORRECTED: int = 150

    # ─── Trésorerie ───
    CASHFLOW_ALERT_RATIO: float = 1.3
    # Analyse financière : noms ou NIF de votre organisation, séparés par des virgules. Une facture dont
    # l'émetteur est votre organisation est une facture client (encaissement attendu) ; vide = toutes les
    # factures sont traitées comme des factures fournisseurs (à payer), comme dans le reste de DocuMind.
    FINANCE_OWN_NAMES: str = ""

    # ─── Ingestion ───
    INBOX_DIR: str = "../storage/inbox"
    INBOX_INTERVAL: int = 10
    IMAP_HOST: str = ""
    IMAP_PORT: int = 993
    IMAP_USER: str = ""
    IMAP_PASSWORD: str = ""
    IMAP_FOLDER: str = "INBOX"
    IMAP_INTERVAL: int = 60

    # ─── CORS ───
    CORS_ORIGINS: str = "http://localhost:5173,http://172.21.240.1:5173"

    # ─── Fraude ML (Isolation Forest) ───
    FRAUD_ML_ENABLED: bool = True
    FRAUD_ML_THRESHOLD: float = 0.65
    FRAUD_ML_MODEL_PATH: str = "./models/fraud_iforest.joblib"

    # ─── Connecteurs ERP natifs ───
    # Odoo (XML-RPC)
    # ERP local (http://localhost:8069…) : accepté hors production par défaut ; True/False pour forcer
    ERP_ALLOW_LOCAL: bool | None = None
    ODOO_URL: str = ""
    ODOO_DB: str = ""
    ODOO_USER: str = ""
    ODOO_PASSWORD: str = ""
    # Dolibarr (REST)
    DOLIBARR_URL: str = ""
    DOLIBARR_API_KEY: str = ""

    # ─── Horodatage RFC 3161 (TSA) ───
    TSA_URL: str = ""
    TSA_ENABLED: bool = True
    TSA_TIMEOUT: int = 20

    # ─── Scanner réseau ───
    SCANNER_DPI: int = 200

    # ─── Tableaux multi-lignes ───
    LINE_MAX: int = 200

    # ─── ML mapping ERP ───
    ML_MAPPING_ENABLED: bool = True

    # ─── Kafka ───
    # Nombre de documents traités en parallèle par le pool local (si Kafka est désactivé ou injoignable)
    JOB_WORKERS: int = 1
    KAFKA_BOOTSTRAP: str = "localhost:9092"
    KAFKA_ENABLED: bool = False

    # ─── S3 / MinIO ───
    S3_ENDPOINT: str = "http://localhost:9000"
    S3_ACCESS_KEY: str = "documind"
    S3_SECRET_KEY: str = "documind_secret"
    S3_BUCKET: str = "documind"
    S3_ENABLED: bool = False

    # ─── Keycloak ───
    KEYCLOAK_URL: str = "http://localhost:8081"
    KEYCLOAK_REALM: str = "documind"
    KEYCLOAK_CLIENT_ID: str = "documind-backend"
    KEYCLOAK_ENABLED: bool = False

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() in ("production", "prod")


settings = Settings()


def security_problems() -> list[str]:
    """Secrets faibles ou manquants (ISO 27001 A.8.24 / OWASP A02). Bloquant en production."""
    out = []
    if settings.SECRET_KEY.strip() in WEAK_SECRETS or len(settings.SECRET_KEY.strip()) < 32:
        out.append("SECRET_KEY absente, par défaut ou trop courte (32 caractères minimum)")
    if not settings.FILE_ENCRYPTION_KEY.strip():
        out.append("FILE_ENCRYPTION_KEY vide : la clé des fichiers est dérivée de SECRET_KEY")
    if not settings.AUDIT_SIGNING_KEY.strip():
        out.append("AUDIT_SIGNING_KEY vide : la clé de signature d'audit est dérivée de SECRET_KEY")
    if "documind_pwd" in settings.DATABASE_URL:
        out.append("DATABASE_URL utilise le mot de passe PostgreSQL par défaut")
    return out


def check_security() -> None:
    problems = security_problems()
    for p in problems:
        log.warning("SÉCURITÉ : %s", p)
    if problems and settings.is_production:
        raise RuntimeError("Configuration non sûre pour la production : " + " ; ".join(problems))
