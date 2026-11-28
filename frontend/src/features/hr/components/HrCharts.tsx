import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { BarChart3, CalendarDays, Info, PieChart as PieIcon, TrendingUp } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { HrOverview } from "@/features/hr/types";
import { amount, COLORS, day, daysLabel, monthLabel } from "@/features/hr/format";

function Box({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <section className="card flex min-w-0 flex-col p-4">
      <h3 className="flex items-center gap-2 font-semibold text-slate-900">
        {icon}
        {title}
      </h3>
      {children}
    </section>
  );
}

function Insufficient({ children }: { children: ReactNode }) {
  return (
    <p className="mt-4 flex flex-1 items-start gap-2 rounded-lg bg-slate-50 p-3 text-sm text-slate-500">
      <Info size={16} className="mt-0.5 shrink-0" aria-hidden />
      <span>{children}</span>
    </p>
  );
}

function Donut({ data, caption }: { data: { label: string; count: number }[]; caption: string }) {
  const total = data.reduce((n, d) => n + d.count, 0);
  return (
    <div className="mt-2 flex flex-1 flex-wrap items-center justify-center gap-4">
      <div className="relative h-36 w-36 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="count"
              nameKey="label"
              innerRadius="62%"
              outerRadius="100%"
              paddingAngle={2}
              stroke="none"
              isAnimationActive={false}
            >
              {data.map((d, i) => (
                <Cell key={d.label} fill={COLORS[i % COLORS.length]} />
              ))}
            </Pie>
            <Tooltip formatter={(v, n) => [`${v}`, n]} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-2xl font-bold text-slate-900">{total}</span>
          <span className="text-xs text-slate-500">{caption}</span>
        </div>
      </div>
      <ul className="min-w-[8rem] flex-1 space-y-1.5 text-sm">
        {data.map((d, i) => (
          <li key={d.label} className="flex items-center justify-between gap-3">
            <span className="flex min-w-0 items-center gap-2 text-slate-700">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ background: COLORS[i % COLORS.length] }}
                aria-hidden
              />
              <span className="truncate">{d.label}</span>
            </span>
            <span className="whitespace-nowrap font-semibold tabular-nums text-slate-900">
              {Math.round((100 * d.count) / total)} %
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Trend({
  data,
  dataKey,
  color,
  format,
}: {
  data: object[];
  dataKey: string;
  color: string;
  format: (v: number) => string;
}) {
  return (
    <div className="mt-2 h-44">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" />
          <XAxis dataKey="month" tickFormatter={monthLabel} tick={{ fontSize: 11, fill: "#64748b" }} />
          <YAxis
            tickFormatter={(v: number) => format(v)}
            tick={{ fontSize: 11, fill: "#64748b" }}
            width={56}
            allowDecimals={false}
          />
          <Tooltip labelFormatter={(v) => monthLabel(String(v))} formatter={(v) => [format(Number(v)), ""]} />
          <Line dataKey={dataKey} stroke={color} strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Six visualisations ; chacune explique pourquoi elle n'est pas affichée quand les données manquent. */
export function HrCharts({ data }: { data: HrOverview }) {
  const c = data.charts;
  const compact = (v: number) => v.toLocaleString("fr-FR", { notation: "compact", maximumFractionDigits: 1 });
  return (
    <div
      className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3 fit:col-span-7 fit:min-h-0 fit:grid-cols-2 fit:content-start fit:gap-3 card-scroll fit:-mr-1 fit:pr-1"
      tabIndex={0}
      aria-label="Graphiques RH"
    >
      <Box icon={<PieIcon size={18} className="text-blue-600" aria-hidden />} title="Employés par département">
        {!c.departments.length ? (
          <Insufficient>Aucun employé identifié.</Insufficient>
        ) : !c.departments_known ? (
          <Insufficient>
            Données insuffisantes : aucun service ni département n'est indiqué sur les documents (
            {c.departments.reduce((n, d) => n + d.count, 0)} employé(s) identifié(s)).
          </Insufficient>
        ) : (
          <Donut data={c.departments} caption="Employés" />
        )}
      </Box>
      <Box icon={<PieIcon size={18} className="text-blue-600" aria-hidden />} title="Types de contrats">
        {c.contract_types.length ? (
          <Donut data={c.contract_types} caption="Employés" />
        ) : (
          <Insufficient>Aucun contrat de travail identifié.</Insufficient>
        )}
      </Box>
      <Box icon={<TrendingUp size={18} className="text-blue-600" aria-hidden />} title="Évolution de l'effectif">
        {c.headcount.length >= 2 ? (
          <Trend data={c.headcount} dataKey="count" color="#2563eb" format={(v) => `${v}`} />
        ) : (
          <Insufficient>
            {c.headcount.length === 1
              ? `${c.headcount[0].count} employé(s) en ${monthLabel(c.headcount[0].month)} : un seul mois de données, pas encore d'évolution à montrer.`
              : "Aucune date d'entrée connue : l'évolution de l'effectif n'est pas calculable."}
          </Insufficient>
        )}
      </Box>
      <Box
        icon={<TrendingUp size={18} className="text-emerald-600" aria-hidden />}
        title="Évolution de la masse salariale"
      >
        {c.payroll.length >= 2 ? (
          <Trend data={c.payroll} dataKey="amount" color="#16a34a" format={compact} />
        ) : (
          <Insufficient>
            {data.kpis.payroll?.masked
              ? "Montants réservés à l'administration et à la supervision (trop peu de bulletins pour un total anonyme)."
              : !c.payroll.length
                ? "Aucun bulletin de paie avec un salaire brut lisible."
                : `Un seul mois de paie (${monthLabel(c.payroll[0].month)} : ${amount(c.payroll[0].amount, c.payroll_currency)} brut) : pas encore d'évolution.`}
          </Insufficient>
        )}
      </Box>
      <Box icon={<BarChart3 size={18} className="text-red-600" aria-hidden />} title="Anomalies par catégorie">
        {c.anomalies.length ? (
          <div className="mt-2 h-44">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={c.anomalies} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 10, fill: "#64748b" }} interval={0} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
                <Tooltip formatter={(v) => [`${v} anomalie(s)`, ""]} />
                <Bar dataKey="count" radius={[4, 4, 0, 0]} isAnimationActive={false}>
                  {c.anomalies.map((a, i) => (
                    <Cell key={a.label} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <Insufficient>Aucune anomalie sur les documents RH de la période.</Insufficient>
        )}
      </Box>
      <Box icon={<CalendarDays size={18} className="text-amber-600" aria-hidden />} title="Calendrier des échéances">
        {c.calendar.length ? (
          <ul className="mt-2 space-y-2">
            {c.calendar.map((e) => (
              <li key={`${e.id}-${e.label}`} className="flex items-start justify-between gap-2 text-sm">
                <div className="min-w-0">
                  <p className="font-medium text-slate-800">
                    {e.label}
                    {e.employee ? ` — ${e.employee}` : ""}
                  </p>
                  <p className="text-xs text-slate-500">
                    <Link to={`/documents/${e.id}`} className="hover:text-blue-700 hover:underline">
                      {e.contract}
                    </Link>{" "}
                    · {day(e.date)}
                    {e.computed && " (date calculée)"}
                  </p>
                </div>
                <span
                  className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${e.days_left <= 30 ? "bg-red-50 text-red-700" : e.days_left <= data.alert_days ? "bg-amber-50 text-amber-700" : "bg-blue-50 text-blue-700"}`}
                >
                  {daysLabel(e.days_left)}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <Insufficient>Aucune échéance à venir identifiée dans les contrats de travail.</Insufficient>
        )}
      </Box>
    </div>
  );
}
