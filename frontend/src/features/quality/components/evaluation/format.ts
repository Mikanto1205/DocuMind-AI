import type { Comparison } from "@/features/quality/types";

/** Pourcentage français ; « — » quand la mesure n'existe pas (jamais 0 par défaut). */
export const pct = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : `${v.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} %`;

/** Écart signé en points : « +4,2 pts ». */
export const pts = (v: number | null | undefined) =>
  v === null || v === undefined
    ? null
    : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} pt${Math.abs(v) > 1 ? "s" : ""}`;

export const fmtDateTime = (iso: string | null | undefined) =>
  iso
    ? new Date(iso).toLocaleString("fr-FR", {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";

export const MODE_TONE: Record<string, string> = {
  heuristique: "bg-sky-50 text-sky-700",
  complet: "bg-violet-50 text-violet-700",
  apprentissage: "bg-emerald-50 text-emerald-700",
};

export const VERDICT_TONE: Record<string, string> = {
  reference: "bg-blue-50 text-blue-700",
  ok: "bg-emerald-50 text-emerald-700",
  regression: "bg-red-50 text-red-700",
  refusee: "bg-slate-100 text-slate-600",
};

export const COMPARISON: Record<
  Comparison["status"],
  { title: string; tone: string; icon: "up" | "flat" | "down" | "none" }
> = {
  amelioration: { title: "Amélioration détectée", tone: "border-emerald-200 bg-emerald-50/70", icon: "up" },
  stable: { title: "Aucune amélioration significative", tone: "border-slate-200 bg-slate-50", icon: "flat" },
  regression: { title: "Régression détectée", tone: "border-red-200 bg-red-50/70", icon: "down" },
  insuffisant: { title: "Résultats insuffisants pour décider", tone: "border-amber-200 bg-amber-50/70", icon: "none" },
};
