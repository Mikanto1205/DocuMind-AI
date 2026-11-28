import type { ReactNode } from "react";
import { AlertTriangle, CalendarClock, CheckCircle2, FileText } from "lucide-react";
import type { ContractOverview } from "@/features/contracts/types";

function Card({
  icon,
  tone,
  value,
  label,
  foot,
}: {
  icon: ReactNode;
  tone: string;
  value: number;
  label: string;
  foot: string;
}) {
  return (
    <div className="card flex min-w-0 items-start gap-3 p-4 fit:p-3">
      <span className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${tone}`}>{icon}</span>
      <div className="min-w-0">
        <p className="text-2xl font-bold tabular-nums text-slate-900">{value}</p>
        <p className="text-sm text-slate-500">{label}</p>
        <p className="mt-1 text-xs text-slate-500">{foot}</p>
      </div>
    </div>
  );
}

/** Quatre indicateurs calculés sur les analyses enregistrées (doublons et avenants rattachés non recomptés). */
export function ContractKpis({
  data,
  loading,
  alertDays,
}: {
  data: ContractOverview | null;
  loading: boolean;
  alertDays: number;
}) {
  if (loading)
    return (
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-busy="true">
        {Array.from({ length: 4 }, (_, i) => (
          <div key={i} className="shimmer h-24 rounded-xl" />
        ))}
      </div>
    );
  if (!data) return null;
  const k = data.kpis;
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <Card
        icon={<FileText size={22} />}
        tone="bg-blue-50 text-blue-600"
        value={k.total}
        label="Contrats analysés"
        foot={`${k.to_review} analyse(s) à vérifier par un humain`}
      />
      <Card
        icon={<AlertTriangle size={22} />}
        tone="bg-red-50 text-red-600"
        value={k.at_risk}
        label="Contrats à risque"
        foot={`dont ${k.high} à risque élevé`}
      />
      <Card
        icon={<CalendarClock size={22} />}
        tone="bg-amber-50 text-amber-600"
        value={k.deadlines}
        label="Échéances proches"
        foot={`dans les ${alertDays} prochains jours`}
      />
      <Card
        icon={<CheckCircle2 size={22} />}
        tone="bg-emerald-50 text-emerald-600"
        value={k.clear}
        label="Sans alerte majeure"
        foot="ni risque élevé, ni échéance proche"
      />
    </div>
  );
}
