import type { Control, DeliveryStatus } from "@/features/deliveries/types";

export { day } from "@/features/purchases/format";

export const STATUS: Record<DeliveryStatus, { label: string; tone: string; color: string }> = {
  livree: { label: "Livrée", tone: "bg-emerald-50 text-emerald-700", color: "#16a34a" },
  en_cours: { label: "En cours", tone: "bg-blue-50 text-blue-700", color: "#2563eb" },
  partielle: { label: "Partiellement livrée", tone: "bg-amber-50 text-amber-700", color: "#f59e0b" },
  en_retard: { label: "En retard", tone: "bg-red-50 text-red-700", color: "#dc2626" },
  annulee: { label: "Annulée", tone: "bg-slate-100 text-slate-600", color: "#64748b" },
};

export const CONTROL: Record<Control, { label: string; tone: string }> = {
  conforme: { label: "Conforme", tone: "bg-emerald-50 text-emerald-700" },
  a_verifier: { label: "À vérifier", tone: "bg-amber-50 text-amber-700" },
  ecart: { label: "Écart détecté", tone: "bg-red-50 text-red-700" },
};

export const FLOW = {
  entrante: { label: "Entrante", tone: "bg-indigo-50 text-indigo-700" },
  sortante: { label: "Sortante", tone: "bg-cyan-50 text-cyan-700" },
} as const;

/** Libellé d'une période du graphique d'évolution selon son pas (jour, semaine, mois). */
export const periodLabel = (p: string, unit: "day" | "week" | "month") => {
  const d = new Date(`${p.slice(0, 10)}T00:00:00`);
  if (unit === "month") return d.toLocaleDateString("fr-FR", { month: "short", year: "2-digit" });
  const short = d.toLocaleDateString("fr-FR", { day: "2-digit", month: "2-digit" });
  return unit === "week" ? `sem. ${short}` : short;
};

export const days = (n: number | null | undefined) =>
  n === null || n === undefined ? "Données insuffisantes" : `${n.toLocaleString("fr-FR")} jour${n > 1 ? "s" : ""}`;
