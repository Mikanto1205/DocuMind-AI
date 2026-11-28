import { useState } from "react";
import { Info } from "lucide-react";
import type { FinanceResults } from "@/features/finance/types";
import { EvolutionChart } from "@/features/finance/components/EvolutionChart";
import { DistributionChart } from "@/features/finance/components/DistributionChart";
import { AnomalyTypesChart } from "@/features/finance/components/AnomalyTypesChart";
import { FinanceTable } from "@/features/finance/components/FinanceTable";
import { DocumentPanel } from "@/features/finance/components/DocumentPanel";

interface Fetched {
  data: FinanceResults | null;
  loading: boolean;
  error: string | null;
}

/** Onglet 1 : graphiques, tableau des documents financiers et détail du document sélectionné. */
export function ResultsTab({ results, params }: { results: Fetched; params: Record<string, string | undefined> }) {
  const [selected, setSelected] = useState<string | null>(null);
  const data = results.data;
  if (!data) return results.loading ? <div className="shimmer h-72 rounded-xl" /> : null;
  const current = data.rows.some((r) => r.id === selected) ? selected : null;

  return (
    <div className="space-y-4 fit:grid fit:h-full fit:grid-rows-[minmax(0,5fr)_minmax(0,6fr)] fit:gap-3 fit:space-y-0">
      {data.kpis.analyzed === 0 ? (
        <div className="card p-8 text-center text-sm text-slate-500">
          Aucun document financier traité sur cette période. Les factures, reçus, avoirs, notes de frais, relevés
          bancaires et ordres de virement apparaissent ici une fois lus par DocuMind.
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3 fit:min-h-0 fit:grid-rows-1 fit:gap-3">
          <EvolutionChart evolution={data.evolution} />
          <DistributionChart kpis={data.kpis} />
          <AnomalyTypesChart items={data.anomaly_types} />
        </div>
      )}

      {data.notes.length > 0 && (
        <ul className="space-y-1 rounded-xl border border-blue-100 bg-blue-50/60 px-4 py-3 text-xs text-slate-700 fit:hidden">
          {data.notes.map((n) => (
            <li key={n} className="flex gap-2">
              <Info size={14} className="mt-0.5 shrink-0 text-blue-600" aria-hidden />
              {n}
            </li>
          ))}
        </ul>
      )}

      {data.kpis.analyzed > 0 && (
        <div className="grid gap-4 xl:grid-cols-3 fit:min-h-0 fit:grid-rows-1 fit:gap-3">
          <div className="flex min-w-0 xl:col-span-2 fit:min-h-0">
            <FinanceTable
              rows={data.rows}
              truncated={data.truncated}
              selected={current}
              onSelect={setSelected}
              params={params}
            />
          </div>
          <DocumentPanel id={current} />
        </div>
      )}
    </div>
  );
}
