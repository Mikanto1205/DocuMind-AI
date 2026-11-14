# TODO - DocuMind AI

## 🎯 Historique des améliorations (`RecentImprovements`)

### Contexte
La carte "Dernières améliorations" affiche actuellement uniquement les données **réellement disponibles** dans `/insights/learning`. Elle est **honnête** : elle ne génère aucune date fictive ni statut inventé.

Pour avoir un véritable journal chronologique, le backend doit être enrichi.

---

### 📋 Données manquantes

#### 1. Table `learning_events` (nouvelle)

Enregistrer chaque événement d'apprentissage avec :
- `id` (UUID)
- `tenant_id` (FK)
- `event_type` : `"suggestion_created"` | `"suggestion_approved"` | `"suggestion_rejected"` | `"version_promoted"` | `"version_rejected"`
- `title` (string) : nom de l'amélioration
- `domain` (string) : `"extraction"` | `"classification"` | `"ocr"` | `"rules"`
- `description` (text) : ce qui a changé concrètement
- `origin` (string) : nombre de corrections ayant déclenché l'événement
- `status` (string) : `"pending"` | `"evaluating"` | `"actived"` | `"rejected"`
- `created_at` (timestamp) : date **réelle** de l'événement
- `related_suggestion_id` (FK, optionnel)
- `related_reference_run_id` (FK, optionnel)

#### 2. Nouvelle route API

`GET /api/insights/learning/improvements`

**Réponse attendue :**
```json
{
  "improvements": [
    {
      "id": "uuid",
      "title": "Amélioration de l'extraction des factures",
      "domain": "extraction",
      "description": "Meilleure reconnaissance des montants TTC.",
      "origin": "12 corrections validées",
      "status": "actived",
      "created_at": "2026-11-12T10:30:00Z"
    }
  ]
}