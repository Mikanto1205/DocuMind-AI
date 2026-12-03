import re, os, json, shutil, subprocess, importlib.metadata as md
from pathlib import Path
from collections import Counter

OUT = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); OUT.append(s)
def title(t): p("\n" + "=" * 92); p(t); p("=" * 92)
def sub(t): p("\n--- " + t)
def safe(label, fn):
    try: fn()
    except Exception as e: p(f"  [!] {label} : indisponible ({type(e).__name__}: {str(e)[:110]})")

BACK = Path.cwd(); ROOT = BACK.parent
SKIP = {"venv", ".venv", "env", "node_modules", "__pycache__", ".git", "dist", "build", ".mypy_cache", ".pytest_cache", "site-packages"}
def files(base, exts):
    for f in base.rglob("*"):
        if f.is_file() and f.suffix in exts and not (set(f.parts) & SKIP): yield f
SECRET = re.compile(r"(secret|password|passwd|api_?key|token|pwd)\w*\s*[:=]\s*['\"][^'\"]{3,}['\"]", re.I)
def mask(line):
    return re.sub(r"(['\"])[^'\"]*\1", "'***'", line) if SECRET.search(line) else line
def grep(pattern, base, exts, limit=3):
    rx = re.compile(pattern, re.I); hits = []
    for f in files(base, exts):
        try: lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
        except Exception: continue
        for i, l in enumerate(lines, 1):
            if rx.search(l): hits.append((str(f.relative_to(ROOT)), i, mask(l.strip())[:140]))
    return hits
def show_hits(label, pattern, base=None, exts=(".py",), limit=3):
    h = grep(pattern, base or BACK, exts)
    p(f"  {label} : {len(h)} occurrence(s)")
    for f, i, l in h[:limit]: p(f"      {f}:{i}  {l}")

# ---------- base de données
ENG = None; Q = None; INSP = None
def init_db():
    global ENG, Q, INSP
    import app.db_models, app.routers
    from sqlalchemy import inspect, text
    from app.core.database import engine
    ENG = engine; INSP = inspect(engine)
    def q(sql):
        with engine.connect() as cx: return cx.execute(text(sql)).fetchall()
    Q = q
safe("connexion à la base", init_db)
def qshow(label, sql, fmt=lambda r: " | ".join(str(x) for x in r), limit=15):
    if Q is None: p(f"  {label} : base non accessible"); return
    try:
        rows = Q(sql); p(f"  {label} :")
        if not rows: p("      (aucune ligne)")
        for r in rows[:limit]: p("      " + fmt(r))
    except Exception as e: p(f"  {label} : erreur ({str(e)[:100]})")

SAFE_NAMES = re.compile(r"(model|provider|storage|mode|max|allowed|algorithm|expire|cors|ocr|lang|chunk|dimension|debug|env|dpi|threshold|seuil|timeout|bucket)", re.I)
def show_settings():
    import importlib
    obj = None
    for mod in ("app.core.config", "app.config", "app.core.settings"):
        try:
            m = importlib.import_module(mod)
            obj = getattr(m, "settings", None) or getattr(m, "Settings", None)
            if obj is not None: p(f"  Configuration lue dans {mod}"); break
        except Exception: continue
    if obj is None: p("  Objet de configuration introuvable"); return
    names = [n for n in dir(obj) if not n.startswith("_") and not callable(getattr(obj, n, None))]
    for n in sorted(names):
        v = getattr(obj, n, None)
        if SAFE_NAMES.search(n) and not re.search(r"(key|secret|password|token)", n, re.I): p(f"      {n} = {str(v)[:80]}")
        else: p(f"      {n} = <défini>" if v not in (None, "") else f"      {n} = <vide>")
def show_env():
    for envf in [BACK / ".env", ROOT / ".env"]:
        if envf.exists():
            p(f"  Fichier {envf.relative_to(ROOT)} : variables définies")
            for l in envf.read_text(encoding="utf-8", errors="ignore").splitlines():
                if "=" in l and not l.strip().startswith("#"):
                    k, v = l.split("=", 1); k = k.strip()
                    p(f"      {k} = {v.strip()[:60]}" if SAFE_NAMES.search(k) and not re.search(r"(key|secret|password|token)", k, re.I) else f"      {k} = ***")

def versions(names):
    for n in names:
        try: p(f"      {n} {md.version(n)}")
        except Exception: p(f"      {n} : non installé")

# =====================================================================================
title("0. CONTEXTE TECHNIQUE")
p("  Dossier backend :", BACK)
safe("versions", lambda: versions(["fastapi", "uvicorn", "sqlalchemy", "pydantic", "alembic", "psycopg2-binary", "psycopg", "pytesseract", "cryptography", "pyjwt", "python-jose", "passlib", "bcrypt", "scikit-learn", "groq", "openai", "httpx", "boto3", "pytest"]))
qshow("Version PostgreSQL", "select version()", lambda r: r[0][:90])
qshow("Extensions PostgreSQL", "select extname from pg_extension", lambda r: r[0])

# =====================================================================================
title("1. AUTHENTIFICATION ET SÉCURITÉ")
sub("Mécanismes présents dans le code")
for lab, pat in [("JWT", r"\bjwt\b|jose|pyjwt"), ("Hachage des mots de passe", r"bcrypt|argon2|passlib|pbkdf2"), ("Schéma OAuth2 / Bearer", r"OAuth2PasswordBearer|HTTPBearer"),
                 ("Contrôle des rôles", r"require_role|require_roles|has_role|allowed_roles|role\s*(==|in|not in)\s"), ("Chiffrement Fernet", r"Fernet"),
                 ("CORS", r"CORSMiddleware"), ("Limitation de débit", r"slowapi|rate_?limit|Limiter\("), ("HTTPS / hôtes de confiance", r"HTTPSRedirect|TrustedHost"),
                 ("Expiration du jeton", r"expire|exp\b|timedelta")]:
    safe(lab, lambda lab=lab, pat=pat: show_hits(lab, pat))
sub("Routes de l'API (décorateurs FastAPI) par fichier")
def routes():
    rx = re.compile(r"@\w+\.(get|post|put|patch|delete)\(", re.I); tot = 0
    for f in files(BACK, (".py",)):
        n = len(rx.findall(f.read_text(encoding="utf-8", errors="ignore")))
        if n: p(f"      {str(f.relative_to(BACK)):55s} {n}"); tot += n
    p(f"  Total de routes : {tot}")
safe("routes", routes)
sub("Comptes et rôles en base")
qshow("Utilisateurs par rôle et état", "select role, is_active, count(*) from users group by 1,2 order by 1,2")
qshow("Algorithme de hachage (préfixe uniquement)", "select substring(hashed_password from 1 for 4) as prefixe, count(*) from users group by 1")
qshow("Organisations", "select count(*), sum(case when is_active then 1 else 0 end) from tenants", lambda r: f"total={r[0]}, actives={r[1]}")
sub("Configuration (valeurs sensibles masquées)")
safe("configuration", show_settings); safe("env", show_env)

# =====================================================================================
title("2. GESTION ET VALIDATION DES DONNÉES")
def schema_summary():
    t_ = c_ = fk_ = uq_ = ck_ = ix_ = nn_ = 0
    for t in sorted(INSP.get_table_names()):
        cols = INSP.get_columns(t); fks = INSP.get_foreign_keys(t)
        uqs = {tuple(u["column_names"]) for u in INSP.get_unique_constraints(t)} | {tuple(i["column_names"]) for i in INSP.get_indexes(t) if i.get("unique")}
        cks = INSP.get_check_constraints(t); ixs = INSP.get_indexes(t)
        t_ += 1; c_ += len(cols); fk_ += len(fks); uq_ += len(uqs); ck_ += len(cks); ix_ += len(ixs); nn_ += sum(1 for c in cols if not c["nullable"])
        for ck in cks: p(f"      CHECK {t}: {str(ck.get('sqltext'))[:100]}")
    p(f"  Tables={t_}  colonnes={c_}  NOT NULL={nn_}  clés étrangères={fk_}  unicités={uq_}  contraintes CHECK={ck_}  index={ix_}")
safe("schéma", schema_summary)
sub("Validation côté code")
for lab, pat in [("Modèles Pydantic (BaseModel)", r"class \w+\(.*BaseModel.*\)"), ("Validateurs Pydantic", r"field_validator|@validator|model_validator"), ("Contraintes Field(...)", r"Field\("),
                 ("Types énumérés (Enum / Literal)", r"\(Enum\)|Literal\["), ("Erreurs HTTP levées (HTTPException)", r"HTTPException"), ("Migrations Alembic", r"alembic")]:
    safe(lab, lambda lab=lab, pat=pat: show_hits(lab, pat, limit=1))
sub("Intégrité en pratique")
qshow("Documents sans champ extrait", "select count(*) from documents d where not exists (select 1 from extraction_fields e where e.document_id=d.id)", lambda r: f"{r[0]} document(s)")
qshow("Statuts des documents", "select status, count(*) from documents group by 1 order by 2 desc")
qshow("Statuts des champs extraits", "select status, count(*) from extraction_fields group by 1 order by 2 desc")

# =====================================================================================
title("3. GESTION DES DOCUMENTS")
sub("Formats, tailles et stockage dans le code")
for lab, pat in [("Formats / types MIME acceptés", r"allowed|mime|content_type|\.pdf|\.png|\.jpe?g|\.tiff?"), ("Taille maximale", r"max_?(upload|size|file)|MAX_[A-Z_]*SIZE"),
                 ("Calcul d'empreinte SHA-256", r"sha256"), ("Stockage S3 / RustFS / MinIO", r"boto3|s3|rustfs|minio"), ("Stockage local", r"UPLOAD|storage_path|STORAGE_DIR|open\(.*wb"), ("Chiffrement des fichiers", r"Fernet|encrypt|decrypt")]:
    safe(lab, lambda lab=lab, pat=pat: show_hits(lab, pat, limit=4))
sub("Documents en base")
qshow("Nombre de documents par organisation", "select tenant_id, count(*) from documents group by 1 order by 1")
qshow("Types MIME", "select mime_type, count(*) from documents group by 1 order by 2 desc")
qshow("Canaux d'ingestion", "select source, count(*) from documents group by 1 order by 2 desc")
qshow("Taille des fichiers (Mo) min / moyenne / max", "select round(min(size_bytes)/1048576.0,3), round(avg(size_bytes)/1048576.0,3), round(max(size_bytes)/1048576.0,3) from documents", lambda r: f"{r[0]} / {r[1]} / {r[2]}")
qshow("Empreintes dupliquées", "select count(*) from (select sha256 from documents group by tenant_id, sha256 having count(*)>1) t", lambda r: f"{r[0]} groupe(s) de doublons")
qshow("Emplacement de stockage (premier segment du chemin)", "select split_part(replace(stored_path,'\\','/'),'/',1) as dossier, count(*) from documents group by 1 order by 2 desc")
qshow("Documents rattachés à des conversations", "select count(*) from assistant_conversation_documents", lambda r: str(r[0]))

# =====================================================================================
title("4. TRAITEMENT DOCUMENTAIRE ET INTELLIGENCE ARTIFICIELLE")
sub("OCR (Tesseract)")
def tess():
    exe = shutil.which("tesseract") or next((x for x in [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"] if os.path.exists(x)), None)
    if not exe: p("  Tesseract : exécutable introuvable dans le PATH"); return
    v = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20); p("  Version :", (v.stdout or v.stderr).splitlines()[0])
    l = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=20); p("  Langues installées :", ", ".join(x.strip() for x in l.stdout.splitlines()[1:]))
safe("tesseract", tess)
sub("Traitement et IA dans le code")
for lab, pat in [("OCR (pytesseract / pdf2image / fitz)", r"pytesseract|pdf2image|fitz|pdfplumber|PyPDF"), ("Fournisseur LLM (Groq / Qwen / OpenAI / Ollama)", r"groq|qwen|openai|ollama"),
                 ("Embeddings / RAG", r"embedding|chunk|rag\b|cosine"), ("Machine Learning (scikit-learn)", r"sklearn|scikit|IsolationForest|LogisticRegression|TfidfVectorizer"),
                 ("Score de fraude", r"fraud"), ("Règles métier (moteur)", r"business_rule|BusinessRule|operator"), ("Classification des documents", r"classif|doc_type")]:
    safe(lab, lambda lab=lab, pat=pat: show_hits(lab, pat, limit=2))
sub("Résultats en base")
qshow("Types de documents reconnus", "select doc_type, count(*) from documents group by 1 order by 2 desc")
qshow("Langues détectées", "select coalesce(language,'(non renseignée)'), count(*) from documents group by 1 order by 2 desc")
qshow("Méthodes d'OCR", "select coalesce(ocr_method,'(aucune)'), count(*), round(avg(ocr_confidence)::numeric,3) from documents group by 1 order by 2 desc")
qshow("Moteurs d'extraction (moteur, nombre, confiance globale moyenne)", "select coalesce(engine,'(aucun)'), count(*), round(avg(global_confidence)::numeric,3) from documents group by 1 order by 2 desc")
qshow("Règles métier (actives, origine)", "select active, origin, count(*) from business_rules group by 1,2")
qshow("Suggestions de règles (statut)", "select status, count(*) from rule_suggestions group by 1")
qshow("Alias de champs (statut, source)", "select status, source, count(*) from field_aliases group by 1,2")
qshow("Segments vectorisés (modèle, dimension)", "select model, dimension, count(*) from document_chunks group by 1,2")
qshow("Configuration d'embeddings (fournisseur, modèle, activée)", "select provider, model, enabled from embedding_configs")
qshow("Modèles d'IA adoptés", "select model, prompt_version, active from ai_configurations order by adopted_at desc", limit=8)
qshow("Évaluations (mode, précision, verdict)", "select mode, round(precision::numeric,3), verdict from reference_runs order by started_at desc", limit=8)
qshow("Anomalies (type, gravité, nombre)", "select kind, severity, count(*) from anomalies group by 1,2 order by 3 desc")

# =====================================================================================
title("5. TRAÇABILITÉ ET AUDIT")
sub("Journalisation dans le code")
for lab, pat in [("Écriture dans le journal d'audit", r"audit_log|AuditLog|log_audit|write_audit"), ("Chaînage / hachage", r"prev_hash|hashlib|sha256\("), ("Scellés / Merkle / signature", r"merkle|seal|ed25519|signature"), ("Événements de validation", r"ValidationEvent|validation_event")]:
    safe(lab, lambda lab=lab, pat=pat: show_hits(lab, pat, limit=2))
sub("Journal en base")
qshow("Entrées du journal par organisation", "select tenant_id, count(*) from audit_logs group by 1 order by 1")
qshow("Actions les plus fréquentes", "select action, entity, count(*) from audit_logs group by 1,2 order by 3 desc", limit=15)
def chain():
    rows = Q("select tenant_id, id, prev_hash, hash from audit_logs order by tenant_id, id"); breaks = 0; prev = {}; total = len(rows)
    for t, i, ph, h in rows:
        if t in prev and ph != prev[t]: breaks += 1
        prev[t] = h
    p(f"  Continuité de la chaîne (prev_hash = hash précédent, par organisation) : {total} entrées, {breaks} rupture(s)")
    s = Q("select id, prev_seal_hash, seal_hash, entry_count from audit_seals order by id"); sb = 0; ps = None
    for i, pr, h, n in s:
        if ps is not None and pr != ps: sb += 1
        ps = h
    p(f"  Scellés : {len(s)} scellé(s), {sb} rupture(s) de chaînage ; dernier scellé couvre {s[-1][3] if s else 0} entrée(s)")
safe("vérification de la chaîne", chain)
qshow("Historique des validations (action, nombre)", "select action, count(*) from validation_events group by 1 order by 2 desc")
qshow("Notifications (type, priorité)", "select type, priority, count(*) from notifications group by 1,2 order by 3 desc")

# =====================================================================================
title("6. BESOINS NON FONCTIONNELS")
sub("Performance : index et temps de traitement")
def idx():
    for t in ["documents", "extraction_fields", "audit_logs", "document_chunks", "notifications", "anomalies"]:
        ixs = INSP.get_indexes(t); p(f"      {t} : {len(ixs)} index")
        for i in ixs: p(f"          {i['name']} ({', '.join(str(c) for c in i['column_names'])}){' UNIQUE' if i.get('unique') else ''}")
safe("index", idx)
qshow("Durée de traitement par document (s) : min / moyenne / p95 / max", "select round(min(processing_seconds)::numeric,2), round(avg(processing_seconds)::numeric,2), round((percentile_cont(0.95) within group (order by processing_seconds))::numeric,2), round(max(processing_seconds)::numeric,2) from documents where processing_seconds is not null", lambda r: f"{r[0]} / {r[1]} / {r[2]} / {r[3]}")
qshow("Part des documents traités en moins de 10 s", "select count(*) filter (where processing_seconds < 10), count(*) from documents where processing_seconds is not null", lambda r: f"{r[0]} sur {r[1]}")
sub("Disponibilité, déploiement, maintenabilité")
def infra():
    for pat in ["Dockerfile*", "docker-compose*.yml", "docker-compose*.yaml", ".gitlab-ci.yml", ".github/workflows/*.yml", "alembic.ini", "requirements*.txt", "pyproject.toml"]:
        found = [f for f in ROOT.glob("**/" + pat) if not (set(f.parts) & SKIP)]
        for f in found[:6]: p(f"      trouvé : {f.relative_to(ROOT)}")
    for f in [x for x in ROOT.glob("**/docker-compose*.y*ml") if not (set(x.parts) & SKIP)][:2]:
        svc = re.findall(r"^  ([A-Za-z0-9_-]+):\s*$", f.read_text(encoding="utf-8", errors="ignore"), re.M); p(f"      services de {f.name} : {', '.join(svc)}")
    mig = [f for f in ROOT.glob("**/versions/*.py") if not (set(f.parts) & SKIP)]; p(f"      migrations Alembic : {len(mig)} fichier(s)")
    tests = [f for f in files(ROOT, (".py", ".ts", ".tsx")) if re.search(r"(test_|\.test\.|\.spec\.|/tests?/|\\tests?\\)", str(f))]; p(f"      fichiers de tests : {len(tests)}")
safe("infrastructure", infra)
for lab, pat in [("Point de contrôle de santé (/health)", r"/health|healthcheck"), ("Journalisation applicative (logging)", r"logging\.getLogger|loguru"), ("Tâches asynchrones (async def)", r"async def")]:
    safe(lab, lambda lab=lab, pat=pat: show_hits(lab, pat, limit=1))
def app_layout():
    d = BACK / "app"
    if d.exists():
        p("      sous-dossiers de app/ : " + ", ".join(sorted(x.name for x in d.iterdir() if x.is_dir() and x.name not in SKIP)))
    n = sum(len(f.read_text(encoding="utf-8", errors="ignore").splitlines()) for f in files(BACK, (".py",))); p(f"      lignes de code Python (backend) : {n}")
safe("organisation du code", app_layout)
sub("Interface (frontend)")
def front():
    pk = [f for f in ROOT.glob("**/package.json") if not (set(f.parts) & SKIP)]
    for f in pk[:2]:
        d = json.loads(f.read_text(encoding="utf-8")); deps = {**d.get("dependencies", {}), **d.get("devDependencies", {})}
        p(f"      {f.relative_to(ROOT)} : " + ", ".join(f"{k} {deps[k]}" for k in ["react", "react-dom", "typescript", "vite", "tailwindcss", "react-router-dom", "axios"] if k in deps))
        p("      scripts : " + ", ".join(d.get("scripts", {}).keys()))
    fe = pk[0].parent if pk else None
    if fe:
        src = [f for f in files(fe, (".tsx", ".ts", ".css"))]
        txt = "\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in src)
        p(f"      fichiers source : {len(src)} ; lignes : {len(txt.splitlines())}")
        n_aria = len(re.findall("aria-", txt)); n_resp = len(re.findall(r"\b(?:sm|md|lg|xl):", txt)); n_err = len(re.findall("loading|isLoading|toast|error", txt, re.I))
        p("      attributs d'accessibilité aria-* : " + str(n_aria) + " ; classes responsive Tailwind (sm:/md:/lg:) : " + str(n_resp))
        p("      états de chargement / messages d'erreur (loading, error, toast) : " + str(n_err))
safe("frontend", front)

title("FIN")
try:
    (BACK / "verification_besoins_techniques.txt").write_text("\n".join(OUT), encoding="utf-8")
    p("Rapport enregistré dans :", BACK / "verification_besoins_techniques.txt")
except Exception as e: p("Impossible d'enregistrer le rapport :", e)