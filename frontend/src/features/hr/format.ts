import { humanize } from "@/shared/utils";
import type { Level } from "@/features/hr/types";

export const LEVEL: Record<Level, { label: string; tone: string; color: string }> = {
  faible: { label: "Faible", tone: "bg-emerald-50 text-emerald-700 ring-emerald-200", color: "#16a34a" },
  modere: { label: "Modéré", tone: "bg-amber-50 text-amber-700 ring-amber-200", color: "#f59e0b" },
  eleve: { label: "Élevé", tone: "bg-red-50 text-red-700 ring-red-200", color: "#dc2626" },
};

export const VERDICT = {
  conforme: { label: "Conforme", tone: "bg-emerald-50 text-emerald-700" },
  a_verifier: { label: "À vérifier", tone: "bg-amber-50 text-amber-700" },
  anomalie: { label: "Anomalie", tone: "bg-red-50 text-red-700" },
} as const;

export const COLORS = ["#2563eb", "#16a34a", "#f59e0b", "#7c3aed", "#0891b2", "#db2777", "#64748b"];

export const day = (s?: string | null) =>
  s ? new Date(`${s.slice(0, 10)}T00:00:00`).toLocaleDateString("fr-FR") : "—";

export const monthLabel = (m: string) =>
  new Date(`${m}-01T00:00:00`).toLocaleDateString("fr-FR", { month: "short", year: "2-digit" });

export const amount = (n: number | null | undefined, cur?: string | null) =>
  n === null || n === undefined
    ? "—"
    : `${n.toLocaleString("fr-FR", { maximumFractionDigits: 0 })} ${cur === "MGA" ? "Ar" : (cur ?? "")}`.trim();

/** Messages des contrôles en français courant : noms de champs techniques remplacés par leur libellé. */
export function humanMessage(msg: string): string {
  return msg
    .replace(
      /^Champ obligatoire manquant\s*:\s*([a-z_]+)/i,
      (_, f: string) => `Information obligatoire manquante : ${humanize(f).toLowerCase()}`,
    )
    .replace(/« ([a-z][a-z_]+) »/g, (_, f: string) => `« ${humanize(f).toLowerCase()} »`)
    .replace(/La date « date » est dans le futur/i, "La date du document est dans le futur");
}

export const daysLabel = (n: number) => (n === 0 ? "aujourd'hui" : n === 1 ? "demain" : `dans ${n} jours`);
