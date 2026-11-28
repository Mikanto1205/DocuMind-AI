import { TrendingUp } from "lucide-react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ForecastCurrency } from "@/features/finance/types";
import { bucketLabel, money } from "@/features/finance/format";

/** Encaissements (au-dessus de zéro) et décaissements (en dessous), confirmés en plein, estimés en clair ;
 * courbe du solde prévisionnel si le solde de départ est connu dans cette devise, sinon de la variation cumulée. */
export function ForecastChart({ c, unit }: { c: ForecastCurrency; unit: "week" | "month" }) {
  const data = c.timeline.map((t) => ({
    label: unit === "week" ? `Sem. ${bucketLabel(t.start, "day")}` : bucketLabel(t.start, "month"),
    inC: t.inflow_confirmed,
    inE: t.inflow_estimated,
    outC: -t.outflow_confirmed,
    outE: -t.outflow_estimated,
    line: c.balance_known ? t.balance : t.cumulative,
  }));
  const lineName = c.balance_known ? "Solde prévisionnel" : "Variation cumulée (solde de départ inconnu)";

  return (
    <section className="card min-w-0 p-4 xl:col-span-2 fit:min-h-0 card-scroll">
      <h3 className="flex items-center gap-2 font-semibold text-slate-900">
        <TrendingUp size={18} className="text-blue-600" aria-hidden />
        Prévision de trésorerie
      </h3>
      <p className="text-xs text-slate-500">
        {c.currency} · par {unit === "week" ? "semaine" : "mois"} · plein = confirmé, clair = estimé
      </p>
      <div className="mt-2 h-64 fit:h-40">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} stackOffset="sign" margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" />
            <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748b" }} />
            <YAxis
              tickFormatter={(v: number) => money(v, null, true)}
              tick={{ fontSize: 11, fill: "#64748b" }}
              width={56}
            />
            <Tooltip formatter={(v, name) => [money(Math.abs(Number(v)), c.currency), name]} />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <ReferenceLine y={0} stroke="#94a3b8" />
            <Bar dataKey="inC" name="Encaissements confirmés" stackId="flux" fill="#16a34a" isAnimationActive={false} />
            <Bar dataKey="inE" name="Encaissements estimés" stackId="flux" fill="#86efac" isAnimationActive={false} />
            <Bar
              dataKey="outC"
              name="Décaissements confirmés"
              stackId="flux"
              fill="#dc2626"
              isAnimationActive={false}
            />
            <Bar dataKey="outE" name="Décaissements estimés" stackId="flux" fill="#fca5a5" isAnimationActive={false} />
            <Line
              dataKey="line"
              name={lineName}
              stroke="#2563eb"
              strokeWidth={2}
              dot={{ r: 3 }}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
