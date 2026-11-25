import { useState } from "react";
import { Link } from "react-router-dom";
import {
  CheckCircle2,
  Clock,
  FileCheck2,
  ShieldAlert,
  TrendingUp,
  Timer,
  XCircle,
  BarChart3,
  CalendarDays,
  ChevronDown,
  ChevronRight,
  ChevronLeft,
  PieChart as PieChartIcon,
  Zap,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import StatCard from "@/shared/components/StatCard";
import { useFetch } from "@/shared/hooks/useFetch";
import { api, errMsg } from "@/shared/api/client";
import type { Activity } from "@/features/insights/types";

const COLORS = ["#f59e0b", "#ef4444", "#8b5cf6", "#3b82f6", "#10b981"];

export function ActivityTab() {
  // États pour gérer la période
  const [period, setPeriod] = useState("30");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");

  // État pour la pagination des priorités
  const [priorityPage, setPriorityPage] = useState(1);

  // NOUVEAU : État pour gérer la validation en cours
  const [validating, setValidating] = useState<string | null>(null);

  // Construction de l'URL de l'API
  let apiUrl = `/insights/activity?days=${period}&page=${priorityPage}`;
  if (period === "custom" && customStart && customEnd) {
    apiUrl = `/insights/activity?start_date=${customStart}&end_date=${customEnd}&page=${priorityPage}`;
  }

  const { data, loading, error } = useFetch<Activity>(apiUrl);

  // Reset la page quand on change la période
  const handlePeriodChange = (newPeriod: string) => {
    setPeriod(newPeriod);
    setPriorityPage(1);
  };

  // NOUVEAU : Fonction de validation
  const handleValidate = async (e: React.MouseEvent, docId: string) => {
    e.preventDefault();
    e.stopPropagation();

    setValidating(docId);
    try {
      await api.post(`/documents/${docId}/validate`);
      window.location.reload(); // Recharge pour mettre à jour la liste
    } catch (err) {
      alert(errMsg(err));
      setValidating(null);
    }
  };

  if (loading && !data) return <div className="shimmer h-64 rounded-xl" />;
  if (error || !data) return <p className="text-red-600">{error}</p>;

  const { stats, evolution, anomalies_repartition, priorities, priorities_pagination } = data;

  return (
    <div className="space-y-5">
      {/* En-tête avec le sélecteur de période */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <h2 className="text-xl font-semibold text-slate-900">Activité documentaire</h2>

        <div className="flex items-center gap-2">
          <div className="relative flex items-center bg-white border border-slate-200 rounded-lg p-1">
            <CalendarDays size={16} className="text-slate-400 ml-2" />
            <select
              value={period}
              onChange={(e) => handlePeriodChange(e.target.value)}
              aria-label="Période"
              className="appearance-none bg-transparent text-slate-700 py-1.5 pl-2 pr-8 rounded-md text-sm font-medium focus:outline-none cursor-pointer relative z-10"
            >
              <option value="7">7 derniers jours</option>
              <option value="30">30 derniers jours</option>
              <option value="90">90 derniers jours</option>
              <option value="custom">Personnalisé...</option>
            </select>
            <ChevronDown size={14} className="absolute right-2 text-slate-400 pointer-events-none" />
          </div>

          {period === "custom" && (
            <div className="flex items-center gap-1 border border-slate-200 bg-white rounded-lg p-1 pl-2">
              <input
                type="date"
                value={customStart}
                onChange={(e) => setCustomStart(e.target.value)}
                className="text-xs text-slate-600 bg-transparent focus:outline-none"
              />
              <span className="text-slate-400 text-xs">au</span>
              <input
                type="date"
                value={customEnd}
                onChange={(e) => setCustomEnd(e.target.value)}
                className="text-xs text-slate-600 bg-transparent focus:outline-none"
              />
            </div>
          )}
        </div>
      </div>

      {/* 1. Statistiques opérationnelles (7 cartes) */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        <StatCard
          icon={FileCheck2}
          label="Documents reçus"
          value={String(stats.total_docs)}
          hint={stats.variation_docs + " vs période précédente"}
        />
        <StatCard
          icon={CheckCircle2}
          tone="bg-emerald-50 text-emerald-600"
          label="Documents validés"
          value={String(stats.total_valides)}
          hint={stats.variation_valides + " vs période précédente"}
        />
        <StatCard
          icon={Clock}
          tone="bg-amber-50 text-amber-600"
          label="En attente"
          value={String(stats.total_en_attente)}
          hint={stats.variation_attente + " vs période précédente"}
        />
        <StatCard
          icon={XCircle}
          tone="bg-slate-100 text-slate-600"
          label="Rejetés"
          value={String(stats.total_rejetes)}
          hint={stats.variation_rejetes + " vs période précédente"}
        />
        <StatCard
          icon={ShieldAlert}
          tone="bg-red-50 text-red-600"
          label="Anomalies"
          value={String(stats.total_en_erreur)}
          hint={stats.variation_erreur + " vs période précédente"}
        />
        <StatCard
          icon={TrendingUp}
          tone="bg-purple-50 text-purple-600"
          label="Taux de traitement"
          value={`${stats.taux_traitement} %`}
          hint={stats.variation_traitement + " vs période précédente"}
        />
        <StatCard
          icon={Timer}
          tone="bg-cyan-50 text-cyan-600"
          label="Temps moyen"
          value={`${stats.temps_moyen} s`}
          hint={stats.variation_temps + " vs période précédente"}
        />
      </div>

      {/* 2. Anomalies et Priorités */}
      <div className="grid gap-5 xl:grid-cols-2">
        {/* Bloc de gauche : Répartition des anomalies */}
        <div className="card p-4 sm:p-5">
          <div className="mb-4">
            <h3 className="flex items-center gap-2 font-semibold text-slate-900">
              <span className="bg-blue-100 text-blue-600 p-1.5 rounded-md">
                <PieChartIcon size={16} />
              </span>
              Répartition des anomalies
            </h3>
            <p className="text-xs text-slate-500 mt-1">Comprendre les problèmes détectés par le système.</p>
          </div>

          <div className="flex items-center gap-6 h-48">
            <div className="w-1/2 h-full relative">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={anomalies_repartition}
                    cx="50%"
                    cy="50%"
                    innerRadius={45}
                    outerRadius={70}
                    paddingAngle={2}
                    dataKey="value"
                    stroke="none"
                  >
                    {anomalies_repartition.map((_, index) => (
                      <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
              <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                <span className="text-xl font-bold text-slate-900">{stats.total_en_erreur}</span>
                <span className="text-[10px] text-slate-500 uppercase">anomalies</span>
              </div>
            </div>

            <div className="w-1/2 flex flex-col gap-3">
              {anomalies_repartition.map((item, idx) => (
                <div key={idx} className="flex items-center justify-between text-sm">
                  <div className="flex items-center gap-2">
                    <span
                      className="w-2.5 h-2.5 rounded-full"
                      style={{ backgroundColor: COLORS[idx % COLORS.length] }}
                    ></span>
                    <span className="text-slate-700">{item.name}</span>
                  </div>
                  <span className="font-semibold text-slate-900">{item.value}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Bloc de droite : Priorités de traitement avec Pagination et Validation */}
        <div className="card p-4 sm:p-5 flex flex-col justify-between">
          <div>
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h3 className="flex items-center gap-2 font-semibold text-slate-900">
                  <span className="bg-amber-100 text-amber-600 p-1.5 rounded-md">
                    <Zap size={16} />
                  </span>
                  Priorités de traitement
                </h3>
                <p className="text-xs text-slate-500 mt-1">Documents nécessitant une intervention.</p>
              </div>
              <Link to="/documents?status=a_valider" className="text-xs font-medium text-blue-600 hover:underline">
                Voir tout &rarr;
              </Link>
            </div>

            <div className="flex flex-col gap-3">
              {priorities.length === 0 ? (
                <p className="text-sm text-slate-500 text-center py-4">Aucune priorité pour le moment.</p>
              ) : (
                priorities.map((doc) => (
                  <Link to={`/documents/${doc.id}`} key={doc.id} className="block">
                    <div className="flex items-center justify-between p-3 rounded-lg border border-slate-100 hover:bg-slate-50 hover:border-slate-300 transition-all cursor-pointer">
                      <div className="flex items-center gap-3">
                        <div
                          className={`px-2 py-1 rounded text-[10px] font-bold uppercase tracking-wider
                          ${
                            doc.color === "red"
                              ? "bg-red-100 text-red-700"
                              : doc.color === "amber"
                                ? "bg-amber-100 text-amber-700"
                                : "bg-blue-100 text-blue-700"
                          }`}
                        >
                          {doc.level}
                        </div>
                        <div>
                          <p className="text-sm font-semibold text-slate-900 truncate max-w-[180px]">{doc.name}</p>
                          <p className="text-xs text-slate-500">{doc.details}</p>
                        </div>
                      </div>

                      {/* BOUTON VALIDER AJOUTÉ ICI */}
                      <div className="flex items-center gap-2">
                        <button
                          onClick={(e) => handleValidate(e, doc.id)}
                          disabled={validating === doc.id}
                          className="btn-primary !py-1 !px-2 !text-xs"
                          title="Valider ce document"
                        >
                          {validating === doc.id ? "..." : <CheckCircle2 size={14} />}
                        </button>
                        <ChevronRight size={16} className="text-slate-400" />
                      </div>
                    </div>
                  </Link>
                ))
              )}
            </div>
          </div>

          {/* Pagination en bas du bloc */}
          <div className="flex items-center justify-between mt-4 pt-3 border-t border-slate-100">
            <span className="text-xs text-slate-500">
              Page {priorities_pagination.page} sur {priorities_pagination.total_pages} ({priorities_pagination.total}{" "}
              au total)
            </span>
            <div className="flex gap-1">
              <button
                onClick={() => setPriorityPage((p) => Math.max(1, p - 1))}
                aria-label="Page précédente"
                disabled={priorityPage === 1}
                className="p-1.5 rounded-md border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
              >
                <ChevronLeft size={16} />
              </button>
              <button
                onClick={() => setPriorityPage((p) => Math.min(priorities_pagination.total_pages, p + 1))}
                aria-label="Page suivante"
                disabled={priorityPage >= priorities_pagination.total_pages}
                className="p-1.5 rounded-md border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
              >
                <ChevronRight size={16} />
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* 3. Le Graphique d'évolution */}
      <div className="card p-4 sm:p-5">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="flex items-center gap-2 font-semibold text-slate-900">
            <BarChart3 size={18} className="text-blue-600" />
            Évolution des documents
          </h3>
          <span className="text-xs font-medium text-slate-500 bg-slate-100 px-2 py-1 rounded">
            {period === "custom" ? "Période personnalisée" : `${period} derniers jours`}
          </span>
        </div>
        <div className="h-80">
          <ResponsiveContainer>
            <AreaChart data={evolution}>
              <defs>
                <linearGradient id="colorRecus" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="colorTraites" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#10b981" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
              <XAxis
                dataKey="date"
                tick={{ fontSize: 11, fill: "#64748b" }}
                tickLine={false}
                axisLine={false}
                minTickGap={40}
                dy={10}
              />
              <YAxis tick={{ fontSize: 11 }} tickLine={false} axisLine={false} width={40} />
              <Tooltip
                contentStyle={{ borderRadius: "8px", border: "none", boxShadow: "0 4px 6px -1px rgb(0 0 0 / 0.1)" }}
              />
              <Legend
                iconType="circle"
                wrapperStyle={{ fontSize: 12 }}
                formatter={(value) => <span style={{ color: "#334155" }}>{value}</span>}
              />
              <Area
                type="monotone"
                dataKey="recus"
                name="Reçus"
                stroke="#3b82f6"
                strokeWidth={2}
                fillOpacity={1}
                fill="url(#colorRecus)"
              />
              <Area
                type="monotone"
                dataKey="traites"
                name="Traités"
                stroke="#10b981"
                strokeWidth={2}
                fillOpacity={1}
                fill="url(#colorTraites)"
              />
              <Area
                type="monotone"
                dataKey="attente"
                name="En attente"
                stroke="#f59e0b"
                strokeWidth={2}
                fillOpacity={0}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
