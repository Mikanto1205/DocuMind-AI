import { ArrowDownRight, ArrowUpRight, CheckCircle2, Database, Settings2, Target, type LucideIcon } from "lucide-react";
import type { KpiCard, LearningKpis } from "@/features/insights/types";

interface CardSpec {
  key: "corrections" | "exemples" | "regles" | "precision";
  label: string;
  icon: LucideIcon;
  color: string;
  tone: string;
  format: (v: number) => string;
  unit: "%" | "pt";
  detail: (k: LearningKpis) => string;
}

const CARDS: CardSpec[] = [
  {
    key: "corrections",
    label: "Corrections enregistrées",
    icon: CheckCircle2,
    color: "#2563eb",
    tone: "bg-blue-50 text-blue-600",
    format: String,
    unit: "%",
    detail: (k) => `${k.corrections.periode ?? 0} sur la période`,
  },
  {
    key: "exemples",
    label: "Exemples de référence",
    icon: Database,
    color: "#10b981",
    tone: "bg-emerald-50 text-emerald-600",
    format: String,
    unit: "%",
    detail: (k) => `dont ${k.exemples.integres} utilisés par l'IA`,
  },
  {
    key: "regles",
    label: "Règles actives",
    icon: Settings2,
    color: "#7c3aed",
    tone: "bg-violet-50 text-violet-600",
    format: String,
    unit: "%",
    detail: (k) => `${k.regles.periode ?? 0} créée(s) sur la période`,
  },
  {
    key: "precision",
    label: "Précision des extractions",
    icon: Target,
    color: "#f59e0b",
    tone: "bg-amber-50 text-amber-600",
    format: (v) => `${v.toLocaleString("fr-FR")} %`,
    unit: "pt",
    detail: () => "champs validés sans correction",
  },
];

function Variation({ card, unit, days }: { card: KpiCard; unit: "%" | "pt"; days: number }) {
  if (card.variation === null) {
    return (
      <span
        className="text-xs text-slate-400"
        title={`Aucune donnée sur les ${days} jours précédents : évolution non calculable`}
      >
        Évolution non calculable
      </span>
    );
  }
  const up = card.variation >= 0;
  const Icon = up ? ArrowUpRight : ArrowDownRight;
  const sign = up ? "+" : "";
  return (
    <span
      className={`inline-flex items-center gap-0.5 text-xs font-semibold ${up ? "text-emerald-600" : "text-red-600"}`}
      title={`Par rapport aux ${days} jours précédents`}
    >
      <Icon size={14} />
      {sign}
      {card.variation.toLocaleString("fr-FR")} {unit === "pt" ? "pt" : "%"}
    </span>
  );
}

/** Quatre indicateurs réels : valeur, évolution vs période précédente. */
export function LearningStats({ kpis }: { kpis: LearningKpis }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4 mb-6">
      {CARDS.map((c) => {
        const card = kpis[c.key];
        const Icon = c.icon;
        return (
          <div
            key={c.key}
            className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 flex justify-between items-start"
          >
            {/* Contenu de gauche */}
            <div className="min-w-0 flex-1 pr-3">
              <p className="text-sm font-medium text-slate-500">{c.label}</p>
              <p className="mt-2 text-3xl font-bold tabular-nums text-slate-900">
                {card.valeur === null ? "—" : c.format(card.valeur)}
              </p>

              <div className="mt-1 flex flex-col gap-1 items-start">
                <Variation card={card} unit={c.unit} days={kpis.periode_jours} />
                <p className="truncate text-[11px] text-slate-400">{c.detail(kpis)}</p>
              </div>
            </div>

            {/* Icône de droite */}
            <div className={`shrink-0 rounded-lg p-2.5 ${c.tone}`}>
              <Icon size={24} />
            </div>
          </div>
        );
      })}
    </div>
  );
}
