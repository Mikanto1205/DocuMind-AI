# Plan de maintenance : DocuMind AI

## Surveillance
- `GET /api/health` (disponibilité) et `GET /api/metrics` (format Prometheus, à protéger par le réseau)
- Paramètres, onglet « OCR & IA » : état de PostgreSQL, Groq, Tesseract et auto-test
- « Qualité & conformité », onglet Audit : vérification d'intégrité (à consulter chaque semaine)

## Contrôles périodiques
| Fréquence | Action |
|---|---|
| Quotidienne | Sauvegarde de la base et de `storage/uploads` |
| Hebdomadaire | Vérifier l'intégrité de l'audit, traiter les exceptions, regarder la dérive (Analytique) |
| Mensuelle | Faire un export d'audit signé et l'archiver hors serveur avec la clé publique |
| Avant tout changement de modèle ou de prompt | Lancer une évaluation sur le jeu de référence et n'adopter que si le verdict est « Adoptable » |

## Changer de modèle (validation avant mise en production)
1. Enrichir le jeu de référence (au moins 30 documents validés, variés).
2. Lancer une évaluation « complet » avec le modèle actuel, la définir comme référence.
3. Lancer une évaluation en indiquant le nom du nouveau modèle Groq (liste : `GET https://api.groq.com/openai/v1/models`). Elle consomme le quota Groq.
4. Dans Qualité & conformité → Jeu de référence → « Évaluations et validation avant adoption », choisir cette évaluation comme candidate, lire « Voir le détail des résultats », puis « Adopter cette configuration » (administrateur) ou « Refuser ». L'adoption est immédiate et sans redémarrage : le modèle adopté devient la configuration active du tenant (table `ai_configurations`, lue par l'extraction ; les autres processus la voient en 30 s au plus). `GROQ_MODEL` reste le modèle par défaut tant qu'aucune configuration n'a été adoptée. Une adoption malgré une régression exige une confirmation explicite ; chaque décision est tracée dans le journal d'audit (`quality.adopt`, `quality.reject`).

## Fiche modèle (à tenir à jour)
Modèle d'extraction : `GROQ_MODEL` (service externe Groq). Quand Groq est indisponible ou que son quota est épuisé, l'extraction passe par les expressions régulières (moteur « heuristique ») et l'assistant répond par la recherche seule. Quota gratuit mesuré : environ 4 documents simples par minute et 1 000 requêtes par jour ; au-delà du quota par minute, les imports attendent automatiquement. Aucun modèle n'est entraîné par le projet. Les performances se lisent dans l'évaluation de référence (précision par champ, classification). Limites connues : documents à lignes multiples, écriture manuscrite, arabe (précision plus faible que sur le français).

## Conservation et RGPD
- Sous-traitant : le texte OCR des documents autorisés et les questions de l'assistant sont envoyés à Groq (service externe). **Bloquant avant tout usage sur des données réelles** : obtenir par écrit la durée de conservation, le pays de traitement, la non-utilisation pour l'entraînement et les sous-traitants ; déclarer le traitement au registre.
- Contrôle des envois (`extraction/llm_guard`) :
  - Types : seuls ceux de `GROQ_ALLOWED_TYPES` partent. Un type incertain ou une mention sensible (paie, CV, relevé bancaire, pièce d'identité, médical) reste en extraction locale : moteur « heuristique (local) ».
  - Masquage : IBAN, e-mails et téléphones. Les noms de personnes nécessitent `pip install -r requirements-ner.txt` et `GROQ_MASK_NAMES=true` ; le modèle est français, donc moins fiable sur l'anglais et l'arabe. Les noms de sociétés, adresses et montants restent visibles par Groq.
  - Interrupteur : `GROQ_MODE=actif|simulation|coupe`, `GROQ_DISABLED_TENANTS`. Redémarrer après tout changement.
  - Traçage : chaque décision est écrite dans le journal d'audit (`llm.send`, `llm.blocked`, `llm.simulation`) avec la finalité, le modèle, la taille, une empreinte SHA-256 et le nombre de valeurs masquées, jamais le contenu. Si l'écriture échoue, rien ne part.
  - Pare-feu : n'autoriser que `api.groq.com` en sortie, à mettre en place côté infrastructure.
- Pièces comptables validées : suppression bloquée pendant `RETENTION_YEARS` (à faire valider par votre conseil juridique).
- Autres documents : suppression par l'admin (droit à l'oubli). Elle retire aussi le fichier chiffré, les embeddings et le cas du jeu de référence.
- Le journal d'audit est conservé : il est en ajout seul (trigger PostgreSQL) et ne contient pas le contenu des documents.

## Incident d'intégrité
Si la vérification d'audit échoue : isoler le serveur, exporter les entrées (`/api/integrity/export`), comparer avec la dernière sauvegarde de la base, identifier la plage d'entrées indiquée, puis restaurer depuis la sauvegarde saine.

## Mises à jour
Sauvegarder, lancer `pip install -r requirements.txt`, `python -m pytest`, redémarrer. Les colonnes et tables sont migrées au démarrage.