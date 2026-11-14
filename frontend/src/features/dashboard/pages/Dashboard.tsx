import { useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileCheck2,
  Gauge,
  Hourglass,
  ShieldAlert,
  Timer,
  TrendingUp,
} from "lucide-react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import StatCard from "@/shared/components/StatCard";
import { useAuth } from "@/features/auth/useAuth";
import { useFetch } from "@/shared/hooks/useFetch";
import { PeriodPicker } from "@/features/dashboard/components/PeriodPicker";
import type { Cashflow, Savings, Stats } from "@/features/dashboard/types";
import { fmtNum, typeLabel } from "@/shared/utils";

const COLORS = [
  "#2563eb",
  "#7c3aed",
  "#10b981",
  "#f59e0b",
  "#94a3b8",
  "#ef4444",
  "#14b8a6",
  "#8b5cf6",
  "#f43f5e",
  "#06b6d4",
];
const WRITERS = ["operateur", "superviseur", "admin"];
const SUPERVISION = ["admin", "superviseur", "auditeur"];

export default function Dashboard() {
  const [days, setDays] = useState(30);
  const { user } = useAuth();
  const canSeeExceptions = !!user && WRITERS.includes(user.role);
  const canSeeCash = !!user && SUPERVISION.includes(user.role);

  const { data: s, loading, error } = useFetch<Stats>("/dashboard/stats", { days });
  const exc = useFetch<{ total: number }>(canSeeExceptions ? "/exceptions/summary" : null);
  const sv = useFetch<Savings>("/savings", { days });
  const cash = useFetch<Cashflow>(canSeeCash ? "/alerts/cashflow" : null);

  if (loading && !s) return <p className="text-slate-500">Chargement…</p>;
  if (error || !s) return <p className="text-red-600">{error ?? "Erreur de chargement"}</p>;

  const pie = s.by_type.map((t) => ({ name: typeLabel(t.type), value: t.count }));
  const pieTotal = pie.reduce((sum, p) => sum + p.value, 0);
  const alerts = cash.data?.alerts ?? [];
  const severe = alerts.some((a) => a.severity === "haute");

  return (
    <div className="space-y-6">
      <div className="page-hero flex flex-wrap items-end justify-between gap-3">
        <div className="relative z-10">
          <h1 className="text-2xl font-bold">Tableau de bord</h1>
          <p className="mt-1 text-sm text-blue-100">Aperçu global de votre activité documentaire</p>
        </div>
        <PeriodPicker days={days} onChange={setDays} />
      </div>

      {alerts.length > 0 && (
        <div
          className={`animate-fade rounded-xl border px-4 py-3 text-sm ${
            severe ? "border-red-200 bg-red-50 text-red-800" : "border-amber-200 bg-amber-50 text-amber-800"
          }`}
        >
          <p className="mb-1 flex items-center gap-2 font-semibold">
            <TrendingUp size={16} /> Alerte de trésorerie
          </p>
          {alerts.map((a) => (
            <p key={a.message}>• {a.message}</p>
          ))}
          {cash.data && (
            <p className="mt-1 text-xs opacity-80">
              À venir sur {cash.data.horizon_days} jours : {fmtNum(cash.data.upcoming_total)} · rythme habituel :{" "}
              {fmtNum(cash.data.baseline)}. Les factures validées sont supposées payées à l'échéance.
            </p>
          )}
        </div>
      )}

      <div className="stagger grid auto-rows-fr gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Link to="/documents" className="card-hover block">
          <StatCard
            icon={FileCheck2}
            label="Documents traités"
            value={String(s.processed)}
            hint={`${s.total} importés · ${s.validated} validés`}
          />
        </Link>
        <StatCard
          icon={Gauge}
          tone="bg-sky-50 text-sky-600"
          label="Taux d'automatisation"
          value={s.automation_rate !== null ? `${s.automation_rate}%` : "—"}
          hint="Documents validés sans aucune correction"
        />
        <StatCard
          icon={CheckCircle2}
          tone="bg-emerald-50 text-emerald-600"
          label="Taux de précision"
          value={s.precision !== null ? `${s.precision}%` : "—"}
          hint="Calculé sur les documents validés"
        />
        <StatCard
          icon={Clock}
          tone="bg-amber-50 text-amber-600"
          label="Temps moyen de traitement"
          value={s.avg_seconds !== null ? `${s.avg_seconds} s` : "—"}
          hint="OCR + IA, hors validation"
        />
        <StatCard
          icon={Timer}
          tone="bg-teal-50 text-teal-600"
          label="Temps économisé (estimation)"
          value={sv.data ? `${sv.data.saved_hours} h` : "—"}
          hint={
            sv.data
              ? `${sv.data.documents} documents · ${sv.data.saved_percent ?? 0}% du temps de saisie manuelle`
              : "Calcul en cours"
          }
        />
        <Link to="/validation" className="card-hover block">
          <StatCard
            icon={Hourglass}
            tone="bg-violet-50 text-violet-600"
            label="En attente de validation"
            value={String(s.pending)}
            hint={`${s.open_anomalies} anomalie(s) ouverte(s)`}
          />
        </Link>
        {canSeeExceptions && (
          <Link to="/exceptions" className="card-hover block" aria-label="Voir les exceptions en attente">
            <StatCard
              icon={ShieldAlert}
              tone="bg-red-50 text-red-600"
              label="Exceptions en attente"
              value={exc.data ? String(exc.data.total) : "—"}
              hint="Cliquer pour les traiter"
            />
          </Link>
        )}
      </div>

      {/* --- GRAPHIQUE D'ÉVOLUTION --- */}
      <div className="card p-6 flex flex-col">
        <h3 className="mb-6 font-semibold text-slate-900">
          Évolution du traitement{" "}
          <span className="text-sm font-normal text-slate-500">
            ({days} dernier{days > 1 ? "s" : ""} jour{days > 1 ? "s" : ""})
          </span>
        </h3>

        <div className="w-full h-[400px]">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={s.timeline} margin={{ top: 20, right: 20, left: 0, bottom: 0 }}>
              {/* Grille discrète et espacée */}
              <CartesianGrid strokeDasharray="4 4" stroke="#e2e8f0" vertical={true} />

              <XAxis
                dataKey="date"
                tickFormatter={(d: string) => {
                  const date = new Date(d);
                  const day = date.getDate();
                  const month = date.toLocaleString("fr-FR", { month: "short" });
                  return `${day} ${month}`;
                }}
                fontSize={11}
                tick={{ fill: "#64748b" }}
                tickMargin={12}
                /* LA CLÉ EST ICI : on force l'affichage d'une date tous les 3 jours */
                interval={2}
                axisLine={{ stroke: "#cbd5e1", strokeWidth: 1 }}
                tickLine={false}
              />

              <YAxis
                domain={[0, "auto"]}
                fontSize={11}
                width={35}
                tick={{ fill: "#64748b" }}
                axisLine={{ stroke: "#cbd5e1", strokeWidth: 1 }}
                tickLine={false}
                tickCount={5}
              />

              <Tooltip
                formatter={(value: number, name: string) => [`${value} documents`, name]}
                labelFormatter={(label: string) => {
                  const date = new Date(label);
                  return `Date : ${date.toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" })}`;
                }}
                contentStyle={{ borderRadius: "6px", border: "1px solid #e2e8f0" }}
              />

              <Area
                type="monotone"
                dataKey="traites"
                name="Traités"
                stroke="#2563eb"
                strokeWidth={2}
                fill="#bfdbfe"
                fillOpacity={0.3}
                dot={false}
                activeDot={{ r: 5 }}
              />

              <Area
                type="monotone"
                dataKey="en_attente"
                name="En attente"
                stroke="#f59e0b"
                strokeWidth={2}
                fill="#fde68a"
                fillOpacity={0.3}
                dot={false}
                activeDot={{ r: 5 }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* --- DÉTAIL PAR TYPE (avec barres de progression) --- */}
      <div className="card p-5">
        <div className="flex items-center justify-between mb-6">
          <h3 className="font-semibold text-slate-900">Détail des documents par type</h3>
          <p className="text-sm text-slate-500">
            Total : <span className="font-bold text-slate-900">{pieTotal}</span> documents
          </p>
        </div>

        <div className="grid gap-x-8 gap-y-5 sm:grid-cols-2 lg:grid-cols-3">
          {pie.map((p, i) => {
            const percent = Math.round((100 * p.value) / pieTotal);
            return (
              <div key={p.name} className="group">
                <div className="flex items-center justify-between mb-1.5">
                  <div className="flex items-center gap-2">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ background: COLORS[i % COLORS.length] }} />
                    <span className="font-medium text-slate-700 text-sm truncate">{p.name}</span>
                  </div>
                  <div className="flex items-center gap-3 text-sm shrink-0">
                    <span className="text-slate-500">
                      {p.value} doc{p.value > 1 ? "s" : ""}
                    </span>
                    <span className="font-bold text-slate-900 w-8 text-right">{percent}%</span>
                  </div>
                </div>

                <div className="w-full h-1.5 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-500 ease-out"
                    style={{
                      width: `${percent}%`,
                      backgroundColor: COLORS[i % COLORS.length],
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {s.open_anomalies > 0 && (
        <div className="flex items-center gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          <AlertTriangle size={18} /> {s.open_anomalies} anomalie(s) à traiter — voir la page « Anomalies ».
        </div>
      )}
    </div>
  );
}
