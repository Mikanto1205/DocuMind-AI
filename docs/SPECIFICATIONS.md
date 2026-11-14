# Spécifications fonctionnelles et techniques — DocuMind AI

## 1. Objet
Plateforme d'intelligence documentaire : OCR + IA (Groq) + validation humaine + intégration ERP/CRM.

## 2. Acteurs
- **Opérateur** : importe, corrige, valide (bloqué si anomalie haute).
- **Superviseur** : valide malgré anomalie, escalade, envoie ERP/CRM.
- **Administrateur** : utilisateurs, règles, intégrations, RGPD, audit.
- **Auditeur** : lecture seule, vérification intégrité, export signé.

## 3. Flux
Document → Ingestion → OCR → Classification/Extraction (Groq) → Règles + Anomalies + Fraude ML → Validation humaine → Export → ERP/CRM → Audit Merkle+Ed25519.

## 4. Fonctionnalités socles (§5.1)
| Fonctionnalité | Implémentation |
|---|---|
| Ingestion | Web, API, dossier, e-mail IMAP |
| OCR | PyMuPDF + Tesseract |
| Classification | LLM + heuristique |
| Extraction | LLM + regex + bbox |
| Règles | `rules_service.evaluate()`, IBAN modulo 97 |
| Correction | DocumentDetail + DocumentViewer |
| Export | JSON/CSV/XLSX, webhook, **Odoo XML-RPC, Dolibarr REST** |
| Recherche | Texte intégral PostgreSQL ; embeddings désactivés (Groq n'en propose pas) |
| RBAC | 4 rôles JWT |
| Dashboard | `/dashboard/stats` |

## 5. Fonctionnalités innovantes (§5.2)
1. Réconciliation facture ↔ commande ↔ livraison ✅ (1 ligne)
2. Fraude : doublons, RIB, rafales, **Isolation Forest** ✅
3. Extraction explicable : score + bbox ✅
4. Apprentissage : few-shot + JSONL + drift ⚠️ (pas de fine-tuning)
5. Génération de règles ✅
6. Connecteur multi-ERP : **Odoo XML-RPC, Dolibarr REST** ✅
7. Assistant RAG ✅
8. Multilingue FR/EN/AR + RTL ✅
9. Audit Merkle + Ed25519 + trigger ✅
10. Prévision trésorerie ✅

## 6. Architecture
- Backend FastAPI + SQLAlchemy 2 + PostgreSQL 17
- Frontend React 18 + TypeScript + Tailwind 4 + Vite
- OCR Tesseract 5 (fra+eng+ara)
- IA Groq (service externe, `qwen/qwen3.8-27b` par défaut)
- Chiffrement Fernet (fichiers), Ed25519 (audit)
- **HTTPS via Caddy**
- Tests pytest (28 tests)

## 7. Sécurité
- JWT HS256, bcrypt
- Fernet (fichiers), Ed25519 (audit)
- Trigger PostgreSQL (audit en ajout seul)
- **HTTPS Caddy** (HSTS, X-Content-Type-Options, X-Frame-Options)
- RGPD : suppression + rétention

## 8. Limites connues
- Tableaux multi-articles, multi-tenant, Kafka/ES/S3/K8s, fine-tuning CamemBERT, RFC 3161

## 9. Déploiement
- Dev : `uvicorn` + `npm run dev`
- Prod : `docker compose up --build` + Caddy
- Base : `docker compose up -d db`
- Groq : clé `GROQ_API_KEY` dans `.env`, accès internet sortant

## 10. Tests
```bash
cd backend && venv\Scripts\activate && python -m pytest -v