import { PieChart as PieIcon } from "lucide-react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import type { FinanceResults, Verdict } from "@/features/finance/types";
import { VERDICTS } from "@/features/finance/format";

/** Répartition des documents financiers : conformes, à vérifier, avec anomalies. */
export function DistributionChart({ kpis }: { kpis: FinanceResults["kpis"] }) {
  const counts: Record<Verdict, number> = {
    conforme: kpis.conformes,
    a_verifier: kpis.a_verifier,
    anomalie: kpis.anomalies,
  };
  const data = (Object.keys(counts) as Verdict[]).map((k) => ({ key: k, label: VERDICTS[k].label, n: counts[k] }));
  const total = kpis.analyzed;

  return (
    <section className="card flex min-w-0 flex-col p-4 fit:min-h-0 card-scroll">
      <h3 className="flex items-center gap-2 font-semibold text-slate-900">
        <PieIcon size={18} className="text-blue-600" aria-hidden />
        Répartition des documents financiers
      </h3>
      <div className="mt-3 flex flex-1 flex-wrap items-center justify-center gap-5">
        <div className="relative h-44 w-44 shrink-0 fit:h-36 fit:w-36">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={data.filter((d) => d.n > 0)}
                dataKey="n"
                nameKey="label"
                innerRadius="64%"
                outerRadius="100%"
                paddingAngle={2}
                stroke="none"
                isAnimationActive={false}
              >
                {data
                  .filter((d) => d.n > 0)
                  .map((d) => (
                    <Cell key={d.key} fill={VERDICTS[d.key].color} />
                  ))}
              </Pie>
              <Tooltip formatter={(v, name) => [`${v} document(s)`, name]} />
            </PieChart>
          </ResponsiveContainer>
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-3xl font-bold text-slate-900">{total}</span>
            <span className="text-xs text-slate-500">Total</span>
          </div>
        </div>
        <ul className="min-w-[10rem] space-y-2 text-sm">
          {data.map((d) => (
            <li key={d.key} className="flex items-center justify-between gap-4">
              <span className="flex items-center gap-2 text-slate-700">
                <span className="h-3 w-3 rounded-sm" style={{ background: VERDICTS[d.key].color }} aria-hidden />
                {d.label}
              </span>
              <span className="tabular-nums font-semibold text-slate-900">
                {total ? Math.round((100 * d.n) / total) : 0} %{" "}
                <span className="font-normal text-slate-500">({d.n})</span>
              </span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
