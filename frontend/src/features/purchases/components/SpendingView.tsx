import { useState } from "react";
import { ArrowDownRight, ArrowUpRight, BarChart3, LineChart as LineIcon, Tag, Truck } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useFetch } from "@/shared/hooks/useFetch";
import type { Spending } from "@/features/purchases/types";
import { compact, day, money, monthLabel } from "@/features/purchases/format";
import { Box, Empty, Loading } from "@/features/purchases/components/shared";

function Bars({ data, cur }: { data: { label: string; amount: number }[]; cur: string | null }) {
  const max = Math.max(1, ...data.map((d) => d.amount));
  return (
    <ul className="mt-3 space-y-2.5">
      {data.map((d) => (
        <li key={d.label} title={money(d.amount, cur)}>
          <div className="flex justify-between gap-2 text-sm">
            <span className="min-w-0 truncate">{d.label}</span>
            <span className="shrink-0 font-semibold tabular-nums">{money(d.amount, cur)}</span>
          </div>
          <div className="mt-1 h-2 rounded-full bg-slate-100">
            <div className="h-2 rounded-full bg-blue-600" style={{ width: `${(100 * d.amount) / max}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

/** Analyse des dépenses : filtres, évolution mensuelle, catégories, fournisseurs, comparaison, prix d'un même article. */
export function SpendingView({ params }: { params: Record<string, unknown> }) {
  const [supplier, setSupplier] = useState("");
  const [category, setCategory] = useState("");
  const [kind, setKind] = useState("");
  const { data, loading, error } = useFetch<Spending>("/purchases/spending", {
    ...params,
    supplier: supplier || undefined,
    category: category || undefined,
    kind: kind || undefined,
  });
  if (error)
    return (
      <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
        {error}
      </p>
    );
  if (!data) return loading ? <Loading /> : null;
  const cur = data.currency;
  const c = data.comparison;

  return (
    <div className="space-y-4">
      <div className="card flex flex-wrap items-center gap-2 p-3">
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={supplier}
          onChange={(e) => setSupplier(e.target.value)}
          aria-label="Fournisseur"
        >
          <option value="">Tous les fournisseurs</option>
          {data.filters.suppliers.map(([k, n]) => (
            <option key={k} value={k}>
              {n}
            </option>
          ))}
        </select>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          aria-label="Catégorie"
        >
          <option value="">Toutes les catégories</option>
          {data.filters.categories.map((x) => (
            <option key={x} value={x}>
              {x}
            </option>
          ))}
        </select>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
          aria-label="Type de document"
        >
          <option value="">Factures fournisseurs</option>
          <option value="bon_commande">Bons de commande</option>
          <option value="devis">Devis</option>
          <option value="avoir">Avoirs</option>
        </select>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Box
          icon={<LineIcon size={18} className="text-blue-600" aria-hidden />}
          title="Dépenses par mois"
          className="xl:col-span-2"
        >
          {data.monthly.length >= 2 ? (
            <div className="mt-2 h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.monthly} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="month" tickFormatter={monthLabel} tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis tickFormatter={compact} tick={{ fontSize: 11, fill: "#64748b" }} width={52} />
                  <Tooltip
                    labelFormatter={(v) => monthLabel(String(v))}
                    formatter={(v) => [money(Number(v), cur), "Dépenses"]}
                  />
                  <Bar dataKey="amount" fill="#2563eb" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <Empty>
              {data.monthly.length === 1
                ? `Un seul mois de dépenses (${monthLabel(data.monthly[0].month)} : ${money(data.monthly[0].amount, cur)}).`
                : "Aucune dépense pour ces filtres."}
            </Empty>
          )}
        </Box>
        <Box
          icon={
            c && c.change !== null && c.change < 0 ? (
              <ArrowDownRight size={18} className="text-emerald-600" />
            ) : (
              <ArrowUpRight size={18} className="text-red-600" />
            )
          }
          title="Comparaison avec la période précédente"
        >
          {c ? (
            <dl className="mt-3 space-y-2 text-sm">
              <div className="flex justify-between">
                <dt className="text-slate-500">Période choisie</dt>
                <dd className="font-semibold">{money(c.current, cur)}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">
                  Du {day(c.previous_start)} au {day(c.previous_end)}
                </dt>
                <dd className="font-semibold">{money(c.previous, cur)}</dd>
              </div>
              <div className="flex justify-between border-t border-slate-100 pt-2">
                <dt className="text-slate-500">Évolution</dt>
                <dd
                  className={`font-bold ${c.change === null ? "text-slate-500" : c.change > 0 ? "text-red-700" : "text-emerald-700"}`}
                >
                  {c.change === null
                    ? "Pas de dépense avant"
                    : `${c.change > 0 ? "+" : ""}${c.change.toLocaleString("fr-FR")} %`}
                </dd>
              </div>
            </dl>
          ) : (
            <Empty>Choisissez une période (30 jours, 90 jours, 12 mois…) pour la comparer à la précédente.</Empty>
          )}
        </Box>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Box icon={<Tag size={18} className="text-blue-600" aria-hidden />} title="Catégories les plus coûteuses">
          {data.categories.length ? <Bars data={data.categories} cur={cur} /> : <Empty>Aucune dépense.</Empty>}
        </Box>
        <Box icon={<Truck size={18} className="text-blue-600" aria-hidden />} title="Dépenses par fournisseur">
          {data.suppliers.length ? <Bars data={data.suppliers} cur={cur} /> : <Empty>Aucune dépense.</Empty>}
        </Box>
        <Box icon={<BarChart3 size={18} className="text-blue-600" aria-hidden />} title="Prix d'un même article">
          {data.prices.length ? (
            <div className="mt-2 space-y-3">
              {data.prices.slice(0, 4).map((p) => (
                <div key={p.article}>
                  <p className="truncate text-sm font-medium" title={p.article}>
                    {p.article}
                  </p>
                  <div className="h-20">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={p.points} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                        <XAxis
                          dataKey="date"
                          tickFormatter={(v) => day(String(v))}
                          tick={{ fontSize: 10, fill: "#64748b" }}
                        />
                        <YAxis hide domain={["auto", "auto"]} />
                        <Tooltip
                          formatter={(v) => [money(Number(v), p.points[0].currency), "Prix unitaire"]}
                          labelFormatter={(v) => day(String(v))}
                        />
                        <Line
                          dataKey="price"
                          stroke="#7c3aed"
                          strokeWidth={2}
                          dot={{ r: 3 }}
                          isAnimationActive={false}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <Empty>Aucun article acheté plusieurs fois avec un prix unitaire lisible.</Empty>
          )}
        </Box>
      </div>
      {data.notes.length > 0 && <p className="text-xs text-slate-500">{data.notes.join(" ")}</p>}
    </div>
  );
}
