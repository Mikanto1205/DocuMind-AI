import { useState } from "react";
import { BarChart3 } from "lucide-react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { FinanceResults } from "@/features/finance/types";
import { bucketLabel, money, SERIES } from "@/features/finance/format";

/** Évolution des montants (factures, paiements, dépenses, avoirs) : une devise à la fois, jamais additionnées. */
export function EvolutionChart({ evolution }: { evolution: FinanceResults["evolution"] }) {
  const [cur, setCur] = useState<string | null>(null);
  const series = evolution.series.find((s) => s.currency === cur) ?? evolution.series[0];
  const shown = series ? SERIES.filter((s) => series.points.some((p) => p[s.key] > 0) || s.key !== "avoir") : [];
  const unit = { day: "par jour", week: "par semaine", month: "par mois" }[evolution.unit];

  return (
    <section className="card flex min-w-0 flex-col p-4 fit:min-h-0 card-scroll">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-semibold text-slate-900">
          <BarChart3 size={18} className="text-blue-600" aria-hidden />
          Évolution des montants financiers
        </h3>
        {evolution.series.length > 1 && (
          <select
            className="input !w-auto !py-1 text-xs"
            value={series?.currency ?? ""}
            onChange={(e) => setCur(e.target.value)}
            aria-label="Devise du graphique"
          >
            {evolution.series.map((s) => (
              <option key={s.currency} value={s.currency}>
                {s.currency} ({s.documents} doc.)
              </option>
            ))}
          </select>
        )}
      </div>
      <p className="text-xs text-slate-500">
        Montants {unit}
        {series ? ` · ${series.currency}` : ""}
      </p>
      {!series ? (
        <p className="mt-6 text-sm text-slate-500">Aucun montant lisible sur la période.</p>
      ) : (
        <div className="mt-2 h-56 fit:h-40">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series.points} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" />
              <XAxis
                dataKey="period"
                tickFormatter={(v: string) => bucketLabel(v, evolution.unit)}
                tick={{ fontSize: 11, fill: "#64748b" }}
                minTickGap={16}
              />
              <YAxis
                tickFormatter={(v: number) => money(v, null, true)}
                tick={{ fontSize: 11, fill: "#64748b" }}
                width={52}
              />
              <Tooltip
                labelFormatter={(v) => bucketLabel(String(v), evolution.unit)}
                formatter={(v, name) => [money(Number(v), series.currency), name]}
              />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              {shown.map((s) => (
                <Line
                  key={s.key}
                  dataKey={s.key}
                  name={s.label}
                  stroke={s.color}
                  strokeWidth={2}
                  dot={series.points.length <= 31 ? { r: 3 } : false}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
