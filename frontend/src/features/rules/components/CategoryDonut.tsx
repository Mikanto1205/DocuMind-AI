import { PieChart as PieIcon } from "lucide-react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { CATEGORIES, categoryLabel } from "@/features/rules/labels";
import type { Category, Rule } from "@/features/rules/types";

/** Répartition des règles enregistrées par catégorie (pourcentages calculés sur les règles réelles). */
export function CategoryDonut({ rules }: { rules: Rule[] }) {
  const counts = new Map<Category | null, number>();
  rules.forEach((r) => counts.set(r.category, (counts.get(r.category) ?? 0) + 1));
  const data = [...counts.entries()]
    .map(([k, n]) => ({ key: k ?? "none", label: categoryLabel(k), n, color: k ? CATEGORIES[k].color : "#cbd5e1" }))
    .sort((a, b) => b.n - a.n);
  const total = rules.length;

  return (
    <section className="card flex h-full flex-col p-5">
      <h3 className="flex items-center gap-2 font-semibold text-slate-900">
        <span className="rounded-lg bg-violet-50 p-1.5 text-violet-600">
          <PieIcon size={16} />
        </span>
        Catégories de règles
      </h3>
      {total === 0 ? (
        <p className="mt-4 text-sm text-slate-500">Aucune règle enregistrée.</p>
      ) : (
        <div className="mt-3 flex flex-1 flex-wrap items-center gap-4">
          <div className="relative h-36 w-36 shrink-0">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data}
                  dataKey="n"
                  nameKey="label"
                  innerRadius="62%"
                  outerRadius="100%"
                  paddingAngle={2}
                  stroke="none"
                  isAnimationActive={false}
                >
                  {data.map((d) => (
                    <Cell key={d.key} fill={d.color} />
                  ))}
                </Pie>
                <Tooltip formatter={(v, name) => [`${v} règle(s)`, name]} />
              </PieChart>
            </ResponsiveContainer>
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
              <span className="text-2xl font-bold text-slate-900">{total}</span>
              <span className="text-xs text-slate-500">Règles</span>
            </div>
          </div>
          <ul className="min-w-[9rem] flex-1 space-y-1.5 text-sm">
            {data.map((d) => (
              <li key={d.key} className="flex items-center justify-between gap-3">
                <span className="flex items-center gap-2 text-slate-700">
                  <span className="h-2.5 w-2.5 rounded-full" style={{ background: d.color }} />
                  {d.label}
                </span>
                <span className="tabular-nums font-semibold text-slate-800">{Math.round((100 * d.n) / total)} %</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
