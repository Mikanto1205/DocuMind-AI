import type { ReactNode } from "react";
import { AlertTriangle, CalendarClock, FileWarning, FileText, Users, Wallet } from "lucide-react";
import type { HrOverview } from "@/features/hr/types";
import { amount } from "@/features/hr/format";

function Kpi({
  icon,
  tone,
  value,
  label,
  help,
  trend,
}: {
  icon: ReactNode;
  tone: string;
  value: ReactNode;
  label: string;
  help: string;
  trend?: ReactNode;
}) {
  return (
    <div className="card flex min-w-0 flex-col gap-1 p-4 fit:p-3" title={help}>
      <div className="flex items-start gap-3">
        <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${tone}`}>{icon}</span>
        <div className="min-w-0">
          <p className="truncate text-xl font-bold tabular-nums text-slate-900">{value}</p>
          <p className="text-sm font-medium text-slate-700">{label}</p>
        </div>
      </div>
      <p className="text-xs text-slate-500 fit:line-clamp-2">{help}</p>
      {trend && <p className="text-xs">{trend}</p>}
    </div>
  );
}

const NONE = (
  <span className="text-slate-400" title="Données insuffisantes">
    --
  </span>
);

/** Six indicateurs RH ; « -- » quand les documents ne permettent pas de les calculer. */
export function HrKpis({ data, loading }: { data: HrOverview | null; loading: boolean }) {
  if (loading)
    return (
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6" aria-busy="true">
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="shimmer h-28 rounded-xl" />
        ))}
      </div>
    );
  if (!data) return null;
  const k = data.kpis;
  const trend = k.headcount_trend;
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
      <Kpi
        icon={<Users size={20} />}
        tone="bg-blue-50 text-blue-600"
        value={k.headcount ?? NONE}
        label="Effectif identifié"
        help="Personnes nommées dans les documents du personnel (contrat, bulletin, attestation…)."
        trend={
          trend !== null ? (
            <span className={trend >= 0 ? "text-emerald-700" : "text-red-700"}>
              {trend > 0 ? "+" : ""}
              {trend} % sur un mois
            </span>
          ) : (
            <span className="text-slate-400">Évolution : historique insuffisant</span>
          )
        }
      />
      <Kpi
        icon={<FileText size={20} />}
        tone="bg-emerald-50 text-emerald-600"
        value={k.active_contracts ?? NONE}
        label="Contrats actifs"
        help="Contrats de travail en cours à ce jour (d'après leurs dates)."
      />
      <Kpi
        icon={<CalendarClock size={20} />}
        tone="bg-amber-50 text-amber-600"
        value={k.expiring ?? NONE}
        label="Contrats à échéance"
        help={`Fin de contrat ou de période d'essai dans les ${data.alert_days} prochains jours.`}
      />
      <Kpi
        icon={<AlertTriangle size={20} />}
        tone="bg-red-50 text-red-600"
        value={k.anomalies}
        label="Anomalies RH"
        help={`${k.anomalies_detail.controles} relevée(s) par les contrôles, ${k.anomalies_detail.ecarts} écart(s) entre documents.`}
      />
      <Kpi
        icon={<Wallet size={20} />}
        tone="bg-violet-50 text-violet-600"
        value={k.payroll ? (k.payroll.amount !== null ? amount(k.payroll.amount, k.payroll.currency) : "Masqué") : NONE}
        label="Masse salariale (brut)"
        help={
          k.payroll
            ? k.payroll.masked
              ? `Total masqué : ${k.payroll.slips} bulletin(s) seulement, il révélerait un salaire individuel.`
              : `Somme des salaires bruts de ${k.payroll.slips} bulletin(s) de la période.`
            : "Aucun bulletin de paie avec un salaire brut lisible."
        }
      />
      <Kpi
        icon={<FileWarning size={20} />}
        tone="bg-orange-50 text-orange-600"
        value={k.incomplete}
        label="Documents incomplets"
        help="Documents RH avec une information obligatoire manquante ou un formulaire non rempli."
      />
    </div>
  );
}
