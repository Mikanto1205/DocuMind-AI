# Guide d'intégration : DocuMind AI

L'API est documentée automatiquement : `http://<serveur>:8000/docs` (OpenAPI). Cette page résume l'essentiel ; pour l'URL et le format exacts de connexion, se référer à Swagger.

## Authentification
Une connexion retourne un jeton JWT (`access_token`). Il se transmet ensuite dans l'en-tête `Authorization: Bearer <jeton>`. Les droits dépendent du rôle (opérateur, superviseur, admin, auditeur).

## Déposer un document
```
curl -X POST https://serveur/api/documents/upload -H "Authorization: Bearer <jeton>" -F "files=@facture.pdf"
```
Formats : PDF, PNG, JPG, TIFF, WEBP, 10 Mo maximum. Autres canaux : dossier surveillé (`INBOX_DIR`), e-mail (IMAP).

## Récupérer les données
Tous les identifiants de l'API (`{id}`, `document_id`, `user_id`…) sont des UUID, par exemple
`00d56693-7c1c-4b01-ab53-a1828666c5d5`. Un identifiant entier est refusé (HTTP 422).
- `GET /api/documents/{id}` : détail, champs, confiance, anomalies
- `GET /api/documents/{id}/json` : données structurées standard
- `GET /api/export?format=json` : documents validés au format technique, à utiliser pour une intégration logicielle
- `GET /api/export?format=csv|xlsx` : mêmes documents, mis en forme pour être lus dans un tableur. CSV séparé par `;`, avec virgule décimale et dates JJ/MM/AAAA ; Excel avec une feuille « Documents » et une feuille « Détail des champs ». Les colonnes sont en français et peuvent évoluer : ne pas les utiliser pour un traitement automatique

## Webhook (envoi automatique)
Configurer l'URL dans « Données & intégrations » et cocher l'envoi automatique : un POST JSON est émis à chaque validation.
```
{"id": "00d56693-7c1c-4b01-ab53-a1828666c5d5", "type": "facture", "fichier": "fa.pdf", "statut": "valide", "confiance": 0.93, "risque": 0,
 "fournisseur": "ACME", "numero_facture": "FA-2025-001", "montant_ttc": 1344000, "date_emission": "2025-10-10"}
```
Avec un mapping, le corps devient `{"id", "type", <champ cible>: <valeur>...}`. Modèles Odoo et Dolibarr disponibles dans « Qualité & conformité ».

## Bonnes pratiques
- Le système cible doit répondre en moins de 20 s avec un code 2xx, sinon l'envoi est journalisé en erreur.
- Rendre l'import idempotent avec le champ `id`.
- Les montants sont numériques, les dates au format AAAA-MM-JJ.