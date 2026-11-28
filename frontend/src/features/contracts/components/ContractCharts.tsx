import type { ReactNode } from "react";
import { PieChart as PieIcon, ShieldAlert, TrendingUp } from "lucide-react";
import {
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ContractOverview } from "@/features/contracts/types";
import { CATEGORY_COLORS, monthLabel, RISK } from "@/features/contracts/format";

function Donut({
  data,
  total,
  caption,
}: {
  data: { label: string; count: number; color: string }[];
  total: number;
  caption: string;
}) {
  const shown = data.filter((d) => d.count > 0);
  return (
    <div className="mt-2 flex flex-1 flex-wrap items-center justify-center gap-4">
      <div className="relative h-40 w-40 shrink-0 fit:h-32 fit:w-32">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={shown}
              dataKey="count"
              nameKey="label"
              innerRadius="62%"
              outerRadius="100%"
              paddingAngle={2}
              stroke="none"
              isAnimationActive={false}
            >
              {shown.map((d) => (
                <Cell key={d.label} fill={d.color} />
              ))}
            </Pie>
            <Tooltip formatter={(v, name) => [`${v} document(s)`, name]} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-2xl font-bold text-slate-900">{total}</span>
          <span className="text-xs text-slate-500">{caption}</span>
        </div>
      </div>
      <ul className="min-w-[9rem] flex-1 space-y-1.5 text-sm">
        {data.map((d) => (
          <li key={d.label} className="flex items-center justify-between gap-3">
            <span className="flex min-w-0 items-center gap-2 text-slate-700">
              <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: d.color }} aria-hidden />
              <span className="truncate">{d.label}</span>
            </span>
            <span className="whitespace-nowrap tabular-nums font-semibold text-slate-900">
              {total ? Math.round((100 * d.count) / total) : 0} %
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Section({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <section className="card flex min-w-0 flex-col p-4 fit:col-span-4 fit:min-h-0 card-scroll">
      <h3 className="flex items-center gap-2 font-semibold text-slate-900">
        {icon}
        {title}
      </h3>
      {children}
    </section>
  );
}

/** Répartition par catégorie, par niveau de risque, et évolution (contrats analysés, à risque, échéances). */
export function ContractCharts({ data }: { data: ContractOverview }) {
  const total = data.by_category.reduce((n, c) => n + c.count, 0);
  return (
    <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3 fit:contents">
      <Section
        icon={<PieIcon size={18} className="text-blue-600" aria-hidden />}
        title="Répartition par type de contrat"
      >
        <Donut
          caption="Total"
          total={total}
          data={data.by_category.map((c, i) => ({ ...c, color: CATEGORY_COLORS[i % CATEGORY_COLORS.length] }))}
        />
      </Section>
      <Section icon={<ShieldAlert size={18} className="text-blue-600" aria-hidden />} title="Niveau de risque">
        <Donut
          caption="Contrats"
          total={total}
          data={data.by_risk.map((r) => ({ label: r.label, count: r.count, color: RISK[r.level].color }))}
        />
      </Section>
      <Section icon={<TrendingUp size={18} className="text-blue-600" aria-hidden />} title="Évolution des contrats">
        <p className="text-xs text-slate-500">
          Par mois : contrats analysés et à risque (date de signature), échéances
        </p>
        {data.evolution.length === 0 ? (
          <p className="mt-6 text-sm text-slate-500">Pas encore de données datées.</p>
        ) : (
          <div className="mt-2 h-52 fit:h-36">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.evolution} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" />
                <XAxis
                  dataKey="month"
                  tickFormatter={monthLabel}
                  tick={{ fontSize: 11, fill: "#64748b" }}
                  minTickGap={12}
                />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
                <Tooltip labelFormatter={(v) => monthLabel(String(v))} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line
                  dataKey="analysed"
                  name="Analysés"
                  stroke="#2563eb"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                  isAnimationActive={false}
                />
                <Line
                  dataKey="at_risk"
                  name="À risque"
                  stroke="#dc2626"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                  isAnimationActive={false}
                />
                <Line
                  dataKey="deadlines"
                  name="Échéances"
                  stroke="#f59e0b"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </Section>
    </div>
  );
}
