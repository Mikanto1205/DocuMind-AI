import type { Uuid } from "@/shared/types";

export interface Suggestion {
  key: string;
  name: string;
  doc_type: string;
  field: string;
  operator: string;
  value: string | null;
  severity: string;
  reason: string;
  /** Documents validés qui justifient la règle */
  occurrences: number;
}

export interface LearningLoop {
  enabled: boolean;
  trigger: number;
  corrections_pending: number;
  promoted_at: string | null;
  last_run: {
    id: Uuid;
    status: string;
    verdict: string | null;
    precision: number | null;
    started_at: string;
    // CORRECTION : summary rendu optionnel pour éviter des erreurs si absent
    summary?: {
      delta?: number;
      regressions?: number;
      improvements?: number;
      compared_fields?: number;
    } | null;
  } | null;
}

export interface Learning {
  stats: { doc_type: string; field: string; total: number; corrections: number; error_rate: number }[];
  suggestions: Suggestion[];
  drift: {
    series: { week: string; docs: number; avg_confidence: number | null; correction_rate: number | null }[];
    alerts: string[];
  };
  loop: LearningLoop;
}

// ============================================================
// Rapport d'évaluation (GET /insights/evaluation/report et /insights/evaluation/field)
// Une mesure impossible vaut null : elle s'affiche « non disponible », jamais 0.
// ============================================================

/** Filtres envoyés au serveur : période glissante ou dates, et type de document. */
export type ReportParams = Record<string, string | number>;

export interface ReportIndicator {
  valeur: number | null;
  precedente: number | null;
  /** Écart en points avec la période précédente de même durée. */
  evolution: number | null;
}

export type Granularity = "jour" | "semaine" | "mois";
export type FieldStatus = "critique" | "surveiller" | "amelioration" | "stable";

export interface TypeQuality {
  doc_type: string;
  label: string | null;
  documents: number;
  valeurs: number;
  erreurs: number;
  precision: number | null;
  taux_erreur: number | null;
  taux_corrects: number | null;
  evolution: number | null;
}

export interface FieldQuality {
  champ: string;
  doc_type: string;
  type_label: string | null;
  valeurs: number;
  documents: number;
  erreurs: number;
  precision: number | null;
  precision_precedente: number | null;
  evolution: number | null;
  statut: FieldStatus;
}

export interface EvaluationReport {
  periode: { debut: string; fin: string; debut_precedente: string };
  filtres: {
    types: { doc_type: string; label: string | null; documents: number }[];
  };
  indicateurs: {
    precision: ReportIndicator;
    taux_corrects: ReportIndicator;
    taux_erreur: ReportIndicator;
    documents: { valeur: number; valides: number; valeurs: number; traites: number };
  };
  evolution: {
    granularite: Granularity;
    points: { debut: string; precision: number | null; taux_corrects: number | null; documents: number }[];
  };
  par_type: TypeQuality[];
  champs: FieldQuality[];
}

export interface FieldDetail {
  champ: string;
  documents: number;
  valeurs: number;
  correctes: number;
  incorrectes: number;
  precision: number | null;
  precision_precedente: number | null;
  evolution: number | null;
  statut: FieldStatus;
  granularite: Granularity;
  serie: { debut: string; precision: number | null; valeurs: number }[];
  repartition_erreurs: { cle: string; label: string; nombre: number }[];
  types: { doc_type: string; label: string | null; valeurs: number; erreurs: number; precision: number | null }[];
}

// ============================================================
// Activité documentaire
// ============================================================

export type DocumentStatus = "Reçu" | "En analyse" | "Validé" | "Rejeté" | "Exception";
export type DocumentKind = "PDF" | "JPG" | "DOCX" | "XLSX";

export interface ActivityDocument {
  id: string;
  name: string;
  type: DocumentKind;
  status: DocumentStatus;
  date: string;
  source: string;
  details: string;
}

export interface Activity {
  stats: {
    total_docs: number;
    total_valides: number;
    total_en_attente: number;
    total_en_erreur: number;
    total_rejetes: number;
    taux_traitement: number;
    temps_moyen: number;
    variation_docs: string;
    variation_valides: string;
    variation_attente: string;
    variation_erreur: string;
    variation_rejetes: string;
    variation_traitement: string;
    variation_temps: string;
  };
  evolution: {
    date: string;
    recus: number;
    traites: number;
    attente: number;
  }[];
  anomalies_repartition: {
    name: string;
    value: number;
  }[];
  priorities: {
    id: string;
    name: string;
    details: string;
    level: string;
    color: string;
  }[];
  priorities_pagination: {
    page: number;
    per_page: number;
    total: number;
    total_pages: number;
  };
}

// ============================================================
// Page Apprentissage (insights/learning.py) : null = non calculable, jamais une valeur par défaut
// ============================================================

export interface TrendPoint {
  date: string;
  valeur: number | null;
}

export interface KpiCard {
  valeur: number | null;
  /** Activité de la période choisie et de la période précédente de même durée */
  periode: number | null;
  precedente: number | null;
  /** Évolution en % (en points pour la précision) ; null si la période précédente est vide */
  variation: number | null;
  serie: TrendPoint[];
}

export interface LearningKpis {
  periode_jours: number;
  corrections: KpiCard;
  exemples: KpiCard & { integres: number };
  regles: KpiCard;
  precision: KpiCard;
}

export interface QualityProgression {
  periode_jours: number;
  // CORRECTION : precision peut être null si aucune donnée
  series: { date: string; precision: number | null; documents: number }[];
  evaluations: {
    date: string;
    mode: "complet" | "apprentissage";
    precision: number;
    verdict: string | null;
    cas: number;
  }[];
  avant: { precision: number; date: string } | null;
  apres: { precision: number; date: string } | null;
  amelioration: number | null;
}

export interface KnowledgeByType {
  doc_type: string;
  label: string | null;
  exemples: number;
  integres: number;
  corriges: number;
  cas_reference: number;
  utilise_par_ia: boolean;
}

export interface Improvement {
  date: string;
  categorie: string;
  domaine: string;
  titre: string;
  description: string | null;
  origine: string;
  statut: "appliquee" | "refusee" | "mesuree" | "echec";
}
