# Plan de déploiement : DocuMind AI

## Prérequis
- Windows ou Linux, Python 3.11+, Node 20+
- PostgreSQL 16 (Docker ou installation native), Tesseract OCR (fra, eng, ara)
- Une clé d'API Groq et un accès internet sortant vers `api.groq.com`

## Installation
1. Inscrire la clé dans `.env` : `GROQ_API_KEY` (et `GROQ_MODEL` pour changer de modèle)
2. Base : `docker compose up -d db` (ou PostgreSQL natif, utilisateur et base `documind`)
3. Backend : `python -m venv venv`, `pip install -r requirements.txt`, copier `.env.example` vers `.env`
4. Générer les clés et les inscrire dans `.env` :
   - `FILE_ENCRYPTION_KEY` : `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`
   - `AUDIT_SIGNING_KEY` : `python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"`
   - `SECRET_KEY` : longue valeur aléatoire
5. `python -m pytest`, puis `uvicorn app.main:app --host 127.0.0.1 --port 8000`
6. Frontend : `npm install`, `npm run build` (vérifier la `baseURL` dans `src/shared/api/client.ts`)
7. Changer les mots de passe des comptes de démonstration créés par `seed.py` dès la première connexion.

## HTTPS (chiffrement en transit)
Placer un reverse proxy devant l'application. Exemple Caddy (certificat automatique) :
```
documind.exemple.com {
    handle /api/* {
        reverse_proxy 127.0.0.1:8000
    }
    handle {
        root * C:\Projets\DocuMind-AI\frontend\dist
        try_files {path} /index.html
        file_server
    }
}
```
Mettre `CORS_ORIGINS=https://documind.exemple.com` dans `.env`. Ne jamais exposer le port 8000 directement.

## Sauvegarde et restauration
- Base : `pg_dump -U documind documind > sauvegarde.sql` (quotidien)
- Fichiers : copier `storage/uploads` (ils sont chiffrés)
- Clés : conserver `FILE_ENCRYPTION_KEY` et `AUDIT_SIGNING_KEY` **séparément** des sauvegardes. Sans la première, les fichiers sont illisibles ; sans la seconde, les scellés d'audit ne se vérifient plus.
- Restauration : base, puis fichiers, puis `.env` avec les mêmes clés, puis démarrage.

## Disque
Activer BitLocker (Windows) ou LUKS (Linux) : la base n'est pas chiffrée par l'application.