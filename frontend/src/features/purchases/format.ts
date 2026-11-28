import type { AnomalyStatus } from "@/features/purchases/types";

export { LEVEL, monthLabel, COLORS } from "@/features/hr/format";

/** Date du document ; « Non datée » quand aucune date n'a été lue. */
export const day = (s?: string | null) =>
  s ? new Date(`${s.slice(0, 10)}T00:00:00`).toLocaleDateString("fr-FR") : "Non datée";

/** Montant dans sa devise ; « Non lu » quand le montant n'a pas pu être lu sur le document. */
export const money = (n: number | null | undefined, cur?: string | null) =>
  n === null || n === undefined
    ? "Non lu"
    : `${n.toLocaleString("fr-FR", { maximumFractionDigits: 0 })} ${cur === "MGA" ? "Ar" : cur && cur !== "devise non précisée" ? cur : ""}`.trim();

export const compact = (n: number) => n.toLocaleString("fr-FR", { notation: "compact", maximumFractionDigits: 1 });

export const STATUS: Record<AnomalyStatus, { label: string; tone: string }> = {
  nouvelle: { label: "Nouvelle", tone: "bg-blue-50 text-blue-700" },
  a_examiner: { label: "À examiner", tone: "bg-amber-50 text-amber-700" },
  en_cours: { label: "En cours", tone: "bg-violet-50 text-violet-700" },
  resolue: { label: "Résolue", tone: "bg-emerald-50 text-emerald-700" },
  ignoree: { label: "Ignorée", tone: "bg-slate-100 text-slate-600" },
};

export const DOSSIER = {
  conforme: { label: "Rapproché sans écart", tone: "bg-emerald-50 text-emerald-700" },
  ecart: { label: "Écart détecté", tone: "bg-red-50 text-red-700" },
  incomplet: { label: "Incomplet", tone: "bg-amber-50 text-amber-700" },
} as const;
