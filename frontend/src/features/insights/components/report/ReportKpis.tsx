import { AlertTriangle, ArrowDownRight, ArrowUpRight, CheckCircle2, FileCheck2, Minus, Target } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import type { EvaluationReport, ReportIndicator } from "@/features/insights/types";
import { pct, pts } from "@/features/insights/components/report/reportUtils";

/** Pastille d'évolution en points. `lowerIsBetter` : pour le taux d'erreur, une baisse est une amélioration. */
function Trend({ value, lowerIsBetter = false }: { value: number | null; lowerIsBetter?: boolean }) {
  if (value === null) {
    return (
      <span
        className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-500"
        title="Aucune mesure sur la période précédente de même durée"
      >
        Évolution n/d
      </span>
    );
  }
  const good = lowerIsBetter ? value < 0 : value > 0;
  const tone =
    value === 0
      ? "bg-slate-100 text-slate-600"
      : good
        ? "bg-emerald-50 text-emerald-700"
        : "bg-orange-50 text-orange-700";
  const Icon = value === 0 ? Minus : value > 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${tone}`}
      title="Écart avec la période précédente de même durée"
    >
      <Icon size={14} />
      {pts(value)}
    </span>
  );
}

function Kpi({
  icon: Icon,
  tone,
  value,
  label,
  hint,
  trend,
}: {
  icon: LucideIcon;
  tone: string;
  value: string;
  label: string;
  hint: string;
  trend?: ReactNode;
}) {
  return (
    <div className="flex h-full flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-3 flex items-start justify-between gap-2">
        <span className={`rounded-full p-2.5 ${tone}`}>
          <Icon size={22} />
        </span>
        {trend}
      </div>
      <p className="text-3xl font-bold tabular-nums text-slate-900">{value}</p>
      <p className="mt-1 font-medium text-slate-800">{label}</p>
      <p className="mt-0.5 text-sm text-slate-500">{hint}</p>
    </div>
  );
}

const value = (i: ReportIndicator) => pct(i.valeur);

/** Quatre indicateurs de la période, comparés à la période précédente de même durée. */
export function ReportKpis({ data }: { data: EvaluationReport["indicateurs"] }) {
  const d = data.documents;
  return (
    <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <Kpi
        icon={Target}
        tone="bg-blue-50 text-blue-600"
        value={value(data.precision)}
        label="Précision globale"
        hint="Exactitude des champs extraits"
        trend={<Trend value={data.precision.evolution} />}
      />
      <Kpi
        icon={CheckCircle2}
        tone="bg-emerald-50 text-emerald-600"
        value={value(data.taux_corrects)}
        label="Taux de documents corrects"
        hint="Validés sans aucune correction de champ"
        trend={<Trend value={data.taux_corrects.evolution} />}
      />
      <Kpi
        icon={AlertTriangle}
        tone="bg-orange-50 text-orange-500"
        value={value(data.taux_erreur)}
        label="Taux d'erreur"
        hint="Champs corrigés par un opérateur"
        trend={<Trend value={data.taux_erreur.evolution} lowerIsBetter />}
      />
      <Kpi
        icon={FileCheck2}
        tone="bg-violet-50 text-violet-600"
        value={d.valeur.toLocaleString("fr-FR")}
        label="Documents évalués"
        hint={`Échantillon analysé : ${d.valeurs.toLocaleString("fr-FR")} champs · ${d.traites.toLocaleString("fr-FR")} document(s) importé(s) sur la période`}
      />
    </section>
  );
}
