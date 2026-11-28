import type { Category, PeriodKey, Verdict } from "@/features/finance/types";

export const NO_CURRENCY = "devise non précisée";

/** Montant avec sa devise ; une devise inconnue est dite, jamais supposée. */
export function money(n: number | null | undefined, currency?: string | null, compact = false): string {
  if (n === null || n === undefined) return "—";
  const value = n.toLocaleString("fr-FR", {
    maximumFractionDigits: compact ? 1 : 2,
    minimumFractionDigits: compact ? 0 : Number.isInteger(n) ? 0 : 2,
    notation: compact ? "compact" : "standard",
  });
  if (!currency || currency === NO_CURRENCY) return `${value}${compact ? "" : " (devise non précisée)"}`;
  return `${value} ${currency === "MGA" ? "Ar" : currency}`;
}

export const dateOnly = (s?: string | null) =>
  s ? new Date(s.length === 10 ? `${s}T00:00:00` : s).toLocaleDateString("fr-FR") : "—";

export const VERDICTS: Record<Verdict, { label: string; tone: string; color: string }> = {
  conforme: { label: "Conforme", tone: "bg-emerald-50 text-emerald-700 ring-emerald-200", color: "#16a34a" },
  a_verifier: { label: "À vérifier", tone: "bg-amber-50 text-amber-700 ring-amber-200", color: "#f59e0b" },
  anomalie: { label: "Anomalie", tone: "bg-red-50 text-red-700 ring-red-200", color: "#dc2626" },
};

export const CATEGORY_LABELS: Record<Category, string> = {
  facture: "Factures",
  avoir: "Avoirs",
  paiement: "Paiements",
  depense: "Dépenses",
  releve: "Relevés bancaires",
};

export const SERIES = [
  { key: "facture", label: "Factures", color: "#2563eb" },
  { key: "paiement", label: "Paiements", color: "#16a34a" },
  { key: "depense", label: "Dépenses", color: "#f59e0b" },
  { key: "avoir", label: "Avoirs", color: "#7c3aed" },
] as const;

export const PERIODS: [PeriodKey, string][] = [
  ["7", "7 derniers jours"],
  ["30", "30 derniers jours"],
  ["90", "90 derniers jours"],
  ["365", "12 derniers mois"],
  ["all", "Toute la période"],
  ["custom", "Période personnalisée"],
];

/** Libellé court d'une période du graphique (jour, semaine ou mois). */
export function bucketLabel(iso: string, unit: "day" | "week" | "month"): string {
  const d = new Date(`${iso}T00:00:00`);
  if (unit === "month") return d.toLocaleDateString("fr-FR", { month: "short", year: "2-digit" });
  return d.toLocaleDateString("fr-FR", { day: "2-digit", month: "short" });
}
