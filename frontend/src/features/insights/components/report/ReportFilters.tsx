import { CalendarDays, FileStack, Printer, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import type { EvaluationReport } from "@/features/insights/types";
import { typeLabel } from "@/shared/utils";

export type Period = 7 | 30 | 90 | "custom";

export interface Filters {
  period: Period;
  start: string;
  end: string;
  docType: string;
}

const PERIODS: { value: Period; label: string }[] = [
  { value: 7, label: "7 derniers jours" },
  { value: 30, label: "30 derniers jours" },
  { value: 90, label: "90 derniers jours" },
  { value: "custom", label: "Période personnalisée" },
];

const today = () => new Date().toISOString().slice(0, 10);

function Filter({ icon: Icon, label, children }: { icon: LucideIcon; label: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-1 items-start gap-3 px-4 py-3">
      <Icon size={18} className="mt-0.5 shrink-0 text-slate-500" />
      <div className="min-w-0 flex-1">
        <p className="mb-1 text-xs font-medium text-slate-600">{label}</p>
        {children}
      </div>
    </div>
  );
}

const SELECT =
  "w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm text-slate-800 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-100";

/** Barre des filtres du rapport (période, type de document) : ils s'appliquent ensemble à toute la page.
 * Les résultats agrègent tous les moteurs d'extraction, qui ne sont jamais nommés ici. */
export function ReportFilters({
  value,
  onChange,
  options,
}: {
  value: Filters;
  onChange: (f: Filters) => void;
  options: EvaluationReport["filtres"] | null;
}) {
  const set = (patch: Partial<Filters>) => onChange({ ...value, ...patch });
  const types = options?.types ?? [];

  return (
    <section className="flex flex-col divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white shadow-sm lg:flex-row lg:items-stretch lg:divide-x lg:divide-y-0">
      <Filter icon={CalendarDays} label="Période">
        <select
          className={SELECT}
          value={String(value.period)}
          onChange={(e) => set({ period: e.target.value === "custom" ? "custom" : (Number(e.target.value) as Period) })}
        >
          {PERIODS.map((p) => (
            <option key={p.value} value={String(p.value)}>
              {p.label}
            </option>
          ))}
        </select>
        {value.period === "custom" && (
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <label className="flex items-center gap-1.5">
              Du
              <input
                type="date"
                className="rounded-md border border-slate-200 px-2 py-1 text-sm text-slate-800 outline-none focus:border-blue-500"
                value={value.start}
                max={value.end}
                onChange={(e) => e.target.value && set({ start: e.target.value })}
              />
            </label>
            <label className="flex items-center gap-1.5">
              au
              <input
                type="date"
                className="rounded-md border border-slate-200 px-2 py-1 text-sm text-slate-800 outline-none focus:border-blue-500"
                value={value.end}
                min={value.start}
                max={today()}
                onChange={(e) => e.target.value && set({ end: e.target.value })}
              />
            </label>
          </div>
        )}
      </Filter>

      <Filter icon={FileStack} label="Type de document">
        <select className={SELECT} value={value.docType} onChange={(e) => set({ docType: e.target.value })}>
          <option value="">Tous les types</option>
          {types.map((t) => (
            <option key={t.doc_type} value={t.doc_type}>
              {typeLabel(t.doc_type, t.label)} ({t.documents})
            </option>
          ))}
        </select>
      </Filter>

      <div className="no-print flex items-center justify-end px-4 py-3">
        <button type="button" className="btn-secondary whitespace-nowrap" onClick={() => window.print()}>
          <Printer size={16} />
          Imprimer / PDF
        </button>
      </div>
    </section>
  );
}
