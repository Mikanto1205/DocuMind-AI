import {
  Banknote,
  File,
  FileSignature,
  FileText,
  Receipt,
  ShoppingCart,
  Truck,
  UserRound,
  type LucideIcon,
} from "lucide-react";
import type { FieldStatus, Granularity } from "@/features/insights/types";

/** Pourcentage lisible : « 94,2 % », ou « — » quand la mesure n'existe pas. */
export const pct = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : `${v.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} %`;

/** Écart en points signé : « +4,2 pts », « −2 pts », « 0 pt ». */
export const pts = (v: number) => {
  const abs = Math.abs(v).toLocaleString("fr-FR", { maximumFractionDigits: 1 });
  if (v === 0) return "0 pt";
  return `${v > 0 ? "+" : "−"}${abs} ${Math.abs(v) <= 1 ? "pt" : "pts"}`;
};

const DAY = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short" });
const MONTH = new Intl.DateTimeFormat("fr-FR", { month: "short", year: "numeric" });

/** Libellé d'une période de la courbe d'évolution, selon le pas choisi par le serveur. */
export function bucketLabel(iso: string, granularity: Granularity) {
  const d = new Date(`${iso}T00:00:00`);
  if (granularity === "jour") return DAY.format(d);
  if (granularity === "semaine") return `Sem. du ${DAY.format(d)}`;
  return MONTH.format(d);
}

export const GRANULARITY_LABEL: Record<Granularity, string> = {
  jour: "par jour",
  semaine: "par semaine",
  mois: "par mois",
};

export const STATUS: Record<FieldStatus, { label: string; tone: string; rank: number; help: string }> = {
  critique: {
    label: "Critique",
    tone: "bg-red-50 text-red-700 ring-red-200",
    rank: 0,
    help: "Précision inférieure à 80 % : qualité insuffisante",
  },
  surveiller: {
    label: "À surveiller",
    tone: "bg-amber-50 text-amber-700 ring-amber-200",
    rank: 1,
    help: "Précision inférieure à 95 %, ou en recul d'au moins 1 point",
  },
  amelioration: {
    label: "En amélioration",
    tone: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    rank: 2,
    help: "Précision en progression d'au moins 1 point sur la période précédente",
  },
  stable: {
    label: "Stable",
    tone: "bg-slate-100 text-slate-600 ring-slate-200",
    rank: 3,
    help: "Précision d'au moins 95 % et sans variation notable",
  },
};

const TYPE_ICONS: Record<string, [LucideIcon, string]> = {
  facture: [FileText, "bg-blue-50 text-blue-600"],
  bon_commande: [ShoppingCart, "bg-violet-50 text-violet-600"],
  bon_livraison: [Truck, "bg-orange-50 text-orange-600"],
  contrat: [FileSignature, "bg-amber-50 text-amber-600"],
  cv: [UserRound, "bg-sky-50 text-sky-600"],
  releve_bancaire: [Banknote, "bg-emerald-50 text-emerald-600"],
  recu: [Receipt, "bg-teal-50 text-teal-600"],
};

export const typeIcon = (docType: string): [LucideIcon, string] =>
  TYPE_ICONS[docType] ?? [File, "bg-slate-100 text-slate-600"];

/** Couleur d'une barre de précision : vert ≥ 95, bleu ≥ 85, orange ≥ 70, rouge en dessous. */
export const precisionTone = (v: number | null) =>
  v === null
    ? "bg-slate-300"
    : v >= 95
      ? "bg-emerald-500"
      : v >= 85
        ? "bg-blue-500"
        : v >= 70
          ? "bg-amber-500"
          : "bg-red-500";
