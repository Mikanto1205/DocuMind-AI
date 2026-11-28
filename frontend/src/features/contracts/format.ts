import type { CheckResult, ContractRow, RiskLevel } from "@/features/contracts/types";

export const RISK: Record<RiskLevel, { label: string; tone: string; color: string }> = {
  faible: { label: "Faible", tone: "bg-emerald-50 text-emerald-700 ring-emerald-200", color: "#16a34a" },
  modere: { label: "Modéré", tone: "bg-amber-50 text-amber-700 ring-amber-200", color: "#f59e0b" },
  eleve: { label: "Élevé", tone: "bg-red-50 text-red-700 ring-red-200", color: "#dc2626" },
};

export const LIFECYCLE: Record<ContractRow["lifecycle"], { label: string; tone: string }> = {
  actif: { label: "Actif", tone: "bg-emerald-50 text-emerald-700" },
  a_venir: { label: "À venir", tone: "bg-blue-50 text-blue-700" },
  expire: { label: "Expiré", tone: "bg-slate-100 text-slate-600" },
  inconnu: { label: "Dates inconnues", tone: "bg-slate-100 text-slate-500" },
};

export const CHECK: Record<CheckResult, { label: string; tone: string }> = {
  ok: { label: "Conforme", tone: "text-emerald-600" },
  echec: { label: "Non conforme", tone: "text-red-600" },
  a_verifier: { label: "À vérifier", tone: "text-amber-600" },
  non_verifiable: { label: "Non vérifiable", tone: "text-slate-400" },
};

export const CATEGORY_COLORS = ["#2563eb", "#16a34a", "#f59e0b", "#7c3aed", "#0891b2", "#db2777", "#64748b", "#ea580c"];

export const day = (s?: string | null) =>
  s ? new Date(`${s.slice(0, 10)}T00:00:00`).toLocaleDateString("fr-FR") : "—";

export const monthLabel = (m: string) =>
  new Date(`${m}-01T00:00:00`).toLocaleDateString("fr-FR", { month: "short", year: "2-digit" });
