import type { Category, Operator, RuleStatus, Severity, TestOutcome } from "@/features/rules/types";

export const CATEGORIES: Record<Category, { label: string; tone: string; color: string }> = {
  validation: { label: "Validation", tone: "bg-blue-50 text-blue-700 ring-blue-200", color: "#3b82f6" },
  finance: { label: "Finance", tone: "bg-emerald-50 text-emerald-700 ring-emerald-200", color: "#10b981" },
  dates: { label: "Dates", tone: "bg-violet-50 text-violet-700 ring-violet-200", color: "#8b5cf6" },
  format: { label: "Format", tone: "bg-amber-50 text-amber-700 ring-amber-200", color: "#f59e0b" },
  conformite: { label: "Conformité", tone: "bg-slate-100 text-slate-700 ring-slate-200", color: "#94a3b8" },
};

/** Gravités du moteur : « Élevée » bloque la validation tant que l'anomalie n'est pas résolue. */
export const SEVERITIES: Record<Severity, { label: string; tone: string; help: string }> = {
  info: { label: "Faible", tone: "bg-slate-100 text-slate-600", help: "Signalée, sans bloquer le document" },
  moyenne: { label: "Moyenne", tone: "bg-amber-50 text-amber-700", help: "À examiner par l'opérateur" },
  haute: {
    label: "Élevée",
    tone: "bg-red-50 text-red-700",
    help: "Bloque la validation tant qu'elle n'est pas résolue",
  },
};

export const STATUSES: Record<RuleStatus, { label: string; tone: string; dot: string }> = {
  active: { label: "Active", tone: "bg-emerald-50 text-emerald-700", dot: "bg-emerald-500" },
  desactivee: { label: "Désactivée", tone: "bg-slate-100 text-slate-600", dot: "bg-slate-400" },
  erreur: { label: "Erreur", tone: "bg-red-50 text-red-700", dot: "bg-red-500" },
};

export const OPERATORS: Record<Operator, string> = {
  eq: "Égal à",
  neq: "Différent de",
  gt: "Supérieur à",
  gte: "Supérieur ou égal à",
  lt: "Inférieur à",
  lte: "Inférieur ou égal à",
  contains: "Contient",
  regex: "Correspond au motif",
  required: "N'est pas vide (obligatoire)",
  empty: "Est vide",
};

/** Opérateurs qui comparent à une valeur (les autres portent sur la présence du champ). */
export const VALUE_OPERATORS: Operator[] = ["gt", "gte", "lt", "lte", "eq", "neq", "contains", "regex"];
export const NUMERIC_OPERATORS: Operator[] = ["gt", "gte", "lt", "lte"];

export const OUTCOMES: Record<TestOutcome, { label: string; tone: string }> = {
  respectee: { label: "Condition respectée", tone: "border-emerald-200 bg-emerald-50 text-emerald-800" },
  non_respectee: { label: "Condition non respectée", tone: "border-red-200 bg-red-50 text-red-800" },
  champ_absent: { label: "Champ absent", tone: "border-amber-200 bg-amber-50 text-amber-800" },
  donnees_insuffisantes: { label: "Données insuffisantes", tone: "border-amber-200 bg-amber-50 text-amber-800" },
  non_applicable: { label: "Règle non applicable à ce document", tone: "border-slate-200 bg-slate-50 text-slate-700" },
  erreur_config: { label: "Règle mal configurée", tone: "border-red-200 bg-red-50 text-red-800" },
};

export const categoryLabel = (c: Category | null) => (c ? (CATEGORIES[c]?.label ?? c) : "Sans catégorie");

export const fmtDateTime = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" }) : "—";
