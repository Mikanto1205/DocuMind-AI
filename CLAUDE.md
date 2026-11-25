# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

DocuMind AI is a document intelligence platform: OCR (Tesseract) + LLM extraction through the external Groq API + human validation, for business documents (invoices, contracts, CVs, purchase orders, delivery notes, receipts, bank statements…). The code, comments, UI strings, API error messages and docs are in **French**; keep new code consistent with that.

Stack: FastAPI + SQLAlchemy 2 + PostgreSQL (backend), React 18 + TypeScript + Vite + Tailwind v4 (frontend). Detailed docs live in `docs/` (DEPLOIEMENT.md, MAINTENANCE.md, INTEGRATION.md, SPECIFICATIONS.md).

## Commands

Backend (run from `backend/`; the working venv is `backend/venv/` — the repo-root `venv/` points to another machine's Python and is broken):
```
pip install -r requirements-dev.txt                           # requirements.txt + ruff
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload   # API docs: http://localhost:8000/docs
python -m pytest                                              # unit tests (integration tests auto-skip)
python -m pytest tests/test_rules.py::test_facture_correcte   # single test
python -m ruff check . && python -m ruff format --check .     # lint (PEP 8, isort, bugbear…) + formatting
python worker.py                                              # Kafka worker (only when KAFKA_ENABLED)
```
Unit tests (`tests/test_*.py`, incl. `test_security.py`) need no server or DB. Integration tests (`tests/integration/`) run the real app (TestClient + OCR) and only run when `DATABASE_URL` points to a database whose name contains `documind_test` — never the real DB:
```
docker run -d --name documind-pg-test -e POSTGRES_USER=documind -e POSTGRES_PASSWORD=test_pwd_local -e POSTGRES_DB=documind_test -p 55432:5432 postgres:16-alpine
$env:DATABASE_URL="postgresql+psycopg://documind:test_pwd_local@localhost:55432/documind_test"; python -m pytest tests/integration -v
```
Run them in a separate pytest invocation: settings are read once at import, so `DATABASE_URL` must be set before the process starts.

Frontend (run from `frontend/`):
```
npm install
npm run dev      # Vite on :5173, proxies /api to VITE_PROXY_TARGET or http://localhost:8000
npm run check    # tsc --noEmit + eslint (0 warning) + prettier --check
npm run format   # prettier --write
npm run build    # tsc --noEmit && vite build
```
`src/shared/api/client.ts` uses `VITE_API_URL` or same-origin `/api` (Vite proxy in dev, Caddy in prod). Demo-account shortcuts on the login page only exist in dev builds (`import.meta.env.DEV`).

Docker: `docker compose up` starts backend, frontend, rustfs (S3) and adminer. PostgreSQL is **not** in compose — it runs natively on the host and the backend reaches it via `host.docker.internal:5432`. The LLM needs `GROQ_API_KEY` and outbound internet access. `docker compose --profile kafka up` adds a single-node KRaft Kafka broker (host access on `127.0.0.1:19092`: 9092 is in a Hyper-V reserved range, and `localhost` resolves to IPv6 first on Windows) and a scalable `worker` service. Caddy (`Caddyfile`, routes `/api/*` → backend:8000, rest → frontend:5173, adds security headers) and Prometheus (`monitoring/prometheus.yml`) are not in compose either. Prometheus scrapes `/api/metrics` with a bearer token equal to `METRICS_TOKEN`. Without that token, the endpoint only serves a logged-in admin/supervisor, scoped to their own tenant.

## Code layout and standards

Both sides are organised **feature-first**: one folder per business feature holding everything it needs.

Backend (`backend/app/`):
- `core/` — infrastructure shared by all features: `config`, `database`, `deps` (auth, `get_owned`), `security`, `tenant_context`/`tenant_middleware`, `security_headers`, `migrate`, `seed`, `outbound` (SSRF guard), `storage`/`s3` (encrypted files), `kafka`, `orm` (`PublicId`, `utcnow`), `schemas` (`ORM`, `PublicUuid`, `FieldName`).
- `features/<feature>/` — `router.py` (FastAPI routes), `service.py` or descriptive modules (business logic), `models.py` (SQLAlchemy), `schemas.py` (Pydantic). Features: `auth`, `users`, `documents`, `extraction`, `rules`, `anomalies`, `exceptions`, `integrations`, `bank`, `dashboard`, `insights`, `quality`, `assistant`, `audit`, `notifications`, `ingestion`, `system`.
- `db_models.py` imports every feature's models (needed for `create_all` and name-based relationships; import it in any new entry point). `routers.py` lists every router; `main.py` only wires startup, middlewares and routers.
- Cross-feature imports of a module use the `service as <feature>_service` alias convention (e.g. `from app.features.quality import service as quality_service`). Models referenced across features use string relationship targets plus a `TYPE_CHECKING` import to avoid cycles.
- Ruff config is in `pyproject.toml` (line length 120, rules E/W/F/I/UP/B/SIM/N/C4/RET); `extraction/llm.py` is exempt from E501 because the prompt text's line breaks are part of the prompt.

Frontend (`frontend/src/`):
- `app/` — `App.tsx` (routes), `AppLayout.tsx`, `ProtectedRoute.tsx`; `main.tsx` is the Vite entry.
- `shared/` — `api/client.ts` (axios, JWT from `localStorage`, auto-logout on 401), `hooks/useFetch.ts`, generic `components/` (badges, StatCard, ProgressBar, `LimitPicker`, `TableLimits`: the row-count and period menu above every table), `utils.ts` (labels, formatting), `types.ts` (`Uuid`, `Role`).
- `features/<feature>/` — `pages/`, `components/`, `hooks/`, `types.ts`. Features: `auth` (`AuthProvider`, `useAuth`), `dashboard`, `documents`, `anomalies`, `exceptions`, `integrations`, `bank`, `insights`, `quality`, `assistant`, `settings`, `rules` (components only, no page: `RulesManager` is mounted by `settings/components/RulesTab.tsx`).
- Imports are absolute through the `@/` alias (`tsconfig.json` paths + `vite.config.ts`), never `../`. ESLint (`eslint.config.js`: typescript-eslint, react-hooks, react-refresh, `consistent-type-imports`) and Prettier (`.prettierrc.json`, width 120) must pass with zero warnings; a file exports either components or hooks/constants, not both (fast refresh).

## Configuration

`app/core/config.py` (pydantic-settings) loads `backend/.env` by absolute path regardless of cwd; relative paths in it (`UPLOAD_DIR`, `INBOX_DIR`, `FRAUD_ML_MODEL_PATH`) must be resolved with `resolve_path()` (relative to `backend/`). `ENVIRONMENT=production` makes `check_security()` refuse to start with weak/missing secrets, hides `/docs`, and replaces demo users with a single random-password admin in `core/seed.py`. Many subsystems are feature-flagged there (`S3_ENABLED`, `KAFKA_ENABLED`, `KEYCLOAK_ENABLED`, `EMBED_ENABLED`, `FRAUD_ML_ENABLED`, `TSA_ENABLED`, `ML_MAPPING_ENABLED`). Local-machine knob: `TESSDATA_DIR` (project `tessdata/` folder, e.g. to add `ara` without admin rights; applied through `TESSDATA_PREFIX` because pytesseract mangles paths with spaces). LLM: `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_MAX_TOKENS`, `GROQ_TIMEOUT`; never log or return the key. `FILE_ENCRYPTION_KEY` (Fernet, uploaded files are encrypted at rest) and `AUDIT_SIGNING_KEY` (audit seals; when empty it is derived from `SECRET_KEY`, so changing `SECRET_KEY` rotates it) must be preserved across restores, or files/seals become unreadable/unverifiable. After a signing-key change, declare the old public key in `AUDIT_RETIRED_KEYS`: each seal is verified with the key recorded on it if that key is current or declared (also in the export and `tools/verify_audit_export.py`).

## Architecture

**Startup (`app/main.py` lifespan)**: `Base.metadata.create_all` → `migrate.run()` → `seed()` (demo tenant/users/rules) → recover reference evaluations and re-enqueue documents stuck in `uploaded`/`processing` → start inbox/IMAP ingestion, and periodic audit sealing. All routers (`app/routers.py`) are mounted under `/api`.

**Schema migrations**: Alembic is not used (`backend/alembic/` is unused scaffolding with no versions; do not add revisions there). `app/core/migrate.py` is a list of idempotent raw SQL statements (`ADD COLUMN IF NOT EXISTS`, `CREATE TABLE IF NOT EXISTS`…) run at every startup. When adding a column to an existing model, add it to the feature's `models.py` **and** append an idempotent `ALTER TABLE` to `migrate.py`; a new model must also be imported in `app/db_models.py`.

**Public identifiers**: the API, URLs, exports, webhooks and the JWT `sub` only use UUIDs. Exposed models inherit `core.orm.PublicId` (`uuid` column; tables listed in `migrate.PUBLIC_ID_TABLES`, filled by `gen_random_uuid()`), response schemas map `id` from `uuid` (`core.schemas.PublicUuid`, `validation_alias`) and related ids through `*_uuid` model properties; routes take `UUID` path params and load rows with `core.deps.get_owned(db, Model, uid)` (tenant-scoped, 404). The integer `id` stays the internal key (foreign keys, job/Kafka queues) and is never exposed. Exception: `audit_logs` and `audit_seals` keep their integer ids, which are part of the signed hash chain and Merkle seals. The assistant cites sources as `[#1]…` (`ref`) because an LLM cannot be trusted to copy UUIDs.

**Multi-tenancy**: `TenantMiddleware` decodes the JWT `tenant` claim into a ContextVar (`core/tenant_context.py`: `get_tenant`/`require_tenant`); `get_current_user` rejects tokens whose tenant differs from the user's. There is no automatic query filter — every query on tenant-owned tables must explicitly filter on `tenant_id`, and new rows must set it. Middleware order in `main.py` matters (CORS is added last so it wraps tenant 401/403 responses). Auth/roles via `core/deps.py` (`get_current_user`, `require_roles(...)`).

Background threads (job worker, inbox/IMAP ingestion, auto-push to integrations, reference runs, Kafka worker) have **no request context**: wrap work in `tenant_scope(doc.tenant_id)` and pass `tenant_id=` to `log_action`. Never fall back to "the first active tenant" — `log_action` raises if the tenant is unknown, and unattended ingestion uses `default_tenant_id()` (`DEFAULT_TENANT_SLUG`). Per-tenant caches: `extraction/aliases`, `integrations/ml_mapping`; fraud models are one file per tenant (`anomalies/fraud_ml.model_path`) with an HMAC `.sig` checked before `joblib.load`.

**Security helpers**: outbound calls to user-supplied URLs go through `core/outbound.py` (`check_url`/`post_json`, SSRF guard). File storage (`core/storage.py`) always encrypts with Fernet before writing to disk or S3; use `delete_file` for removal. CSV/XLSX exports pass values through `integrations/export.spreadsheet_safe`. Rule regexes are validated by `rules/schemas.check_rule_regex` (length, compile, nested quantifiers).

**Business rules**: `rules/service` holds the rule engine (`check_rule`, `evaluate`, `REQUIRED`, operators per field kind) used by the pipeline; `rules/manage` is the management layer behind `/rules` (status/diagnosis, field catalog, history read from `rule.*` audit actions, `POST /rules/test` simulation). Keep the check logic in `service` so documents and the simulator agree.

**Document pipeline** (`features/extraction/pipeline.py: process_document`): upload → `extraction/jobs.enqueue` (Kafka topic `documind.process` consumed by `worker.py` when `KAFKA_ENABLED` and the broker acks; otherwise a local `ThreadPoolExecutor` of `JOB_WORKERS` threads). Both paths go through `jobs.run`, which skips documents no longer in `uploaded`/`processing` (replayed messages) → stages tracked in `Document.stage`:
1. `ocr` — `extraction/ocr.extract_text` returns text, method, OCR confidence and word boxes (each word carries its Tesseract confidence `c`; native PDF words get 100). Orientation is fixed by Tesseract OSD (`PREPROCESS_ROTATE`, on by default), skew by `_best_angle` (ignores dark columns/photos), and when `ara` is installed a page without a mostly-Arabic line is re-read in Latin languages only (`_has_arabic_line`: Arabic on dark backgrounds reversed digits).
2. `ia` — `extraction/llm.extract_with_llm` (Groq in JSON mode, with few-shot examples from validated docs; `_post_groq` retries a per-minute quota 429 or a 5xx following `Retry-After` up to `MAX_WAIT`, a daily quota fails at once, and `_salvage` keeps the complete fields of a truncated or `json_validate_failed` response). `_chat` is the only path to Groq and goes through `extraction/llm_guard`, which fails closed: an allow-list of types (`GROQ_ALLOWED_TYPES`; an uncertain type or a sensitive mention stays local, raising `LLMBlocked`, engine `heuristique (local)`), a per-call `Masker` (IBAN, e-mail, phone, and with `GROQ_MASK_NAMES` + `requirements-ner.txt` person names through local spaCy; also applied to few-shot examples and restored in the response), `GROQ_MODE=actif|simulation|coupe` + `GROQ_DISABLED_TENANTS`, and an audit entry written before sending (`llm.send`, `llm.blocked`, `llm.simulation`; metadata and SHA-256 only, never content). Never call Groq outside `_chat`. On any other failure, including an exhausted quota, falls back to `extraction/heuristics.heuristic_extract` (regex). Heuristic fields fill gaps in LLM output; heuristic doc types override the LLM for strongly keyworded types (cv, contrat, releve_bancaire). Failures are stored as user-facing messages (`pipeline.user_error`).
3. `regles` — fields are normalized, down-weighted if not grounded in the OCR text, located (bbox) for the viewer, required fields per type (`rules/service.REQUIRED`) are added empty; fields owned by another known type (`pipeline.TYPE_ONLY`) are dropped; line items extracted; `anomalies/service.refresh_anomalies` runs business rules + fraud scoring.
4. Result: `status="a_valider"` for human review; fields below `CONFIDENCE_THRESHOLD` get `status="a_verifier"`. Errors set `status="erreur"`.

Per-field confidence (`pipeline._build_fields`, documented in `reading_confidence`) is the minimum of the extractor's association confidence and the reading quality of the field's own words (`bbox.lecture`, the worst-read word; page confidence when the value is not located; no cap for native PDF), halved when the value is not found in the text. `Document.structured` (JSON, added by `migrate.py`) holds read-only detailed data for types that have it; flat `ExtractionField`s stay the corrected reference read by every other module, and `/documents/{id}/json` adds it as `donnees_structurees`. CVs never go to Groq: `extraction/cv.parse_cv` reads them locally by section (CONTACT, EXPÉRIENCE, FORMATION, COMPÉTENCES, LANGUES, CENTRES D'INTÉRÊT, INFORMATIONS COMPLÉMENTAIRES…), keeps every occurrence, assigns a phone by its section (a third party's phone goes to `coordonnees_tierces`, never `telephone`), never splits an ambiguous first/last name, and projects flat fields that copy the document text.

The extraction feature is split by role: `llm` (Groq client, prompts, few-shot), `cv` (section-based CV reading), `classification` (title/keyword typing, `field_name`, `DOC_NOUNS`), `forms` (layout-based form reading), `heuristics` (dates, structure, general info, regex extraction), `aliases`, `fewshot`, `doctypes` (`EXTRA_TYPES`), `lines`, `ocr`, `jobs`, `pipeline`.

**Search**: `GET /documents?search=` uses PostgreSQL full-text search on the generated column `documents.search_vector` and on an expression index over `extraction_fields.value`, with the text search config `documind_search` (`simple` + `unaccent`, created in `migrate.py`; prefix matching via `_tsquery`), plus a filename substring match. Queries must use the exact index expression with the config as a literal (`migrate.SEARCH_CONFIG`), or the GIN indexes are not used.

**Open document types**: besides the known types (`pipeline.DOC_TYPES`, which drive business rules and reconciliation), a document can get any type named by its title (`classification.title_type`: a line opening with a document noun from `DOC_NOUNS`, e.g. « AUTORISATION D'ORDRE DE VIREMENT » → `autorisation_d_ordre_de_virement`) or by the LLM (`is_named_type`); the readable title goes to `Document.doc_type_label`. The title beats the LLM and the body keywords (a « Règlement facture … » line must not make it an invoice). Extraction keeps every piece of information: LLM fields plus every labelled field read from the layout (`forms.form_fields`: « Nom* : », « Code postal * : », several per line; a field is "" when blank, dotted, only unticked options, or implausible for its label), deduplicated by value. A field blank on the document stays blank whatever the LLM says, and a form with ≥ `BLANK_FORM_PCT` % blank fields keeps only written values (the LLM can only copy printed text: header, options, footer); `rules/service.evaluate` then raises `document_incomplet` (« Document non rempli », haute ≥ 80 %, else moyenne); short values (≤ `SHORT_VALUE`) not found in the OCR text are dropped as invented. Expected-but-absent fields are added empty (`expected_fields`: `REQUIRED` for known types; for other types, fields present in at least half of the validated documents of that type, plus the LLM's `champs_attendus`). Alias mapping (`aliases.apply`) only renames fields for known types.

The Assistant page (`assistant/service`) finds documents by keywords. Groq has no embeddings, so vector search (`assistant/embeddings`) only runs when `EMBED_ENABLED` and an OpenAI-compatible `EMBED_BASE_URL` and `EMBED_MODEL` are set. Document types beyond the core set are declared in `extraction/doctypes.py` (`EXTRA_TYPES`), with aliases in `pipeline.TYPE_ALIASES`.

**Human validation & learning**: corrections are tracked as `ValidationEvent`s; `insights/learning`, `extraction/aliases` and `extraction/fewshot` reuse validated documents to improve future extraction. `quality/service` maintains a reference set used to evaluate a model before switching `GROQ_MODEL` (see docs/MAINTENANCE.md). Learning loop: after `LEARNING_TRIGGER` corrected documents are validated, `maybe_start_learning` runs an `apprentissage`-mode evaluation (LLM with few-shot examples validated up to the run start, each case excluding its own document). Only a run with no regression versus the previous promoted one is promoted; `fewshot.build` only uses documents validated before the latest promoted run (`promoted_cutoff`), or all of them if no run was ever promoted.

**Audit**: `audit/service.log_action` writes a hash-chained, append-only audit log (enforced by a PostgreSQL trigger); `audit/seal` signs it periodically, `audit/tsa` adds RFC 3161 timestamps. The `prev_hash` chain is **per tenant**, while Merkle seals cover all tenants; `/integrity/export` (`audit/integrity_router.py`) shows other tenants' entries only as `{"id","leaf"}` hashes (format 2). `tools/verify_audit_export.py`, `tools/verify_tsa.py`, `tools/check_chaine.py` verify exports offline. Never write UPDATE/DELETE against `audit_logs`.

**Integrations**: human-readable CSV/XLSX exports via `integrations/spreadsheet` (French columns grouping equivalent fields, nothing lost: `Autres informations` in CSV, `Détail des champs` sheet in Excel; the JSON export stays technical), ERP export via `integrations/export`, native `integrations/odoo` (XML-RPC) and `integrations/dolibarr` (REST), field mapping via `integrations/mapping`/`ml_mapping`; bank reconciliation in `bank/service` and `anomalies/reconcile`. Every send attempt (manual `send` route or automatic `export.push_to_integrations`, success or failure) is stored as an `IntegrationDelivery` and listed per target system by `GET /integrations/deliveries` (Données & intégrations → Historique des envois); `migrate.py` backfilled it once from `validation_events` (sends) and `audit_logs` (`integration.error`).

**Frontend**: `app/App.tsx` routes → `features/*/pages/*`, all wrapped in `app/AppLayout.tsx` and `ProtectedRoute`. The import page (`documents/pages/Upload.tsx`) validates files client-side, opens the document page for a single file (live scan + results) and tracks a batch per file with error messages.

## Repo hygiene

Old manual backups (`*.bak_*`, `*.casse_*`, `_archives/backend_bak/`), the pre-refactor snapshot (`_archives/avant_refonte_20261030.zip`) and the root `_sauvegarde_avant_audit_*.zip` are not live code; ignore them when searching. `storage/uploads/` holds (encrypted) uploaded documents. The security audit report is `docs/RAPPORT_AUDIT_SECURITE.pdf`.
