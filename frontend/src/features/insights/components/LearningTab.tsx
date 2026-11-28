import { useEffect, useState } from "react";
import { CalendarDays, ChevronLeft, ChevronRight, GraduationCap, Layers } from "lucide-react";

import { useFetch } from "@/shared/hooks/useFetch";
import { humanize, typeLabel } from "@/shared/utils";

import { AcquiredKnowledge } from "@/features/insights/components/AcquiredKnowledge";
import { Alerts } from "@/features/insights/components/Alerts";
import { SuggestedRules } from "@/features/insights/components/SuggestedRules";
import { LearningStats } from "@/features/insights/components/LearningStats";
import { LoopCard } from "@/features/insights/components/LoopCard";
import { RecentImprovements } from "@/features/insights/components/RecentImprovements";

import type { Learning, LearningKpis } from "@/features/insights/types";

type Period = 7 | 30 | 60 | "custom";

/** Lignes par page dans « Champs les plus corrigés » */
const FIELDS_PER_PAGE = 5;

const PERIODS: { value: Period; label: string }[] = [
  { value: 7, label: "7j" },
  { value: 30, label: "30j" },
  { value: 60, label: "60j" },
];

function formatDate(date: Date): string {
  return date.toISOString().slice(0, 10);
}

function getDateDaysAgo(days: number): string {
  const date = new Date();
  date.setDate(date.getDate() - days);
  return formatDate(date);
}

export function LearningTab() {
  const [period, setPeriod] = useState<Period>(30);
  const [startDate, setStartDate] = useState(() => getDateDaysAgo(30));
  const [endDate, setEndDate] = useState(() => formatDate(new Date()));

  const [fieldsPage, setFieldsPage] = useState(1);

  // SUPPRIMÉ : on n'a plus besoin de msg ni de journalKey si on n'utilise plus onDecided
  // const [msg, setMsg] = useState("");
  // const [journalKey, setJournalKey] = useState(0);

  const effectiveStartDate = period === "custom" ? startDate : getDateDaysAgo(period);
  const effectiveEndDate = period === "custom" ? endDate : formatDate(new Date());

  const kpis = useFetch<LearningKpis>(
    "/insights/learning/stats",
    period === "custom" ? { start_date: effectiveStartDate, end_date: effectiveEndDate } : { days: period },
  );

  const { data, loading, error } = useFetch<Learning>("/insights/learning");

  // Nouvelles données ou nouvelle période : retour à la première page des champs corrigés
  useEffect(() => {
    setFieldsPage(1);
  }, [data, period, startDate, endDate]);

  // SUPPRIMÉ : La fonction onDecided n'est plus utilisée car SuggestedRules a été retiré
  /*
  const onDecided = (message: string) => {
    setMsg(message);
    reload();
    kpis.reload();
    setJournalKey((key) => key + 1);
  };
  */

  if (loading && !data) return <div className="shimmer h-64 rounded-xl" />;
  if (error || !data) return <p className="text-red-600">{error ?? "Impossible de charger l'apprentissage"}</p>;

  const fieldsPages = Math.max(1, Math.ceil(data.stats.length / FIELDS_PER_PAGE));
  const currentFieldsPage = Math.min(fieldsPage, fieldsPages);
  const visibleStats = data.stats.slice((currentFieldsPage - 1) * FIELDS_PER_PAGE, currentFieldsPage * FIELDS_PER_PAGE);

  return (
    <div className="space-y-6 bg-slate-50/30 p-1">
      {/* 1. EN-TÊTE ET SÉLECTEUR DE DATE */}
      <section className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between mb-6">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-blue-600 p-3 text-white shadow-sm">
            <GraduationCap size={25} />
          </div>
          <div>
            <h2 className="text-xl font-bold text-slate-900">Apprentissage</h2>
            <p className="text-sm text-slate-500">Progression du modèle et connaissances acquises.</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center rounded-lg border border-slate-200 bg-white p-1 shadow-sm">
            {PERIODS.map((item) => (
              <button
                key={item.value}
                onClick={() => setPeriod(item.value)}
                className={`px-4 py-1.5 text-sm font-medium rounded-md transition ${
                  period === item.value ? "bg-blue-600 text-white" : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {item.label}
              </button>
            ))}
            <div className="h-6 w-px bg-slate-200 mx-1"></div>
            <button
              onClick={() => setPeriod("custom")}
              className={`flex items-center gap-2 px-3 py-1.5 text-sm font-medium rounded-md transition ${
                period === "custom" ? "bg-blue-600 text-white" : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              <CalendarDays size={16} /> Personnalisé
            </button>
          </div>

          {period === "custom" && (
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-blue-100 bg-blue-50/50 p-2 shadow-sm animate-fade">
              <label className="flex items-center gap-2">
                <span className="text-xs font-medium text-slate-500">Du</span>
                <input
                  type="date"
                  value={startDate}
                  max={endDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="rounded-md border border-slate-200 px-2 py-1 text-sm outline-none focus:border-blue-500"
                />
              </label>
              <label className="flex items-center gap-2">
                <span className="text-xs font-medium text-slate-500">Au</span>
                <input
                  type="date"
                  value={endDate}
                  min={startDate}
                  max={formatDate(new Date())}
                  onChange={(e) => setEndDate(e.target.value)}
                  className="rounded-md border border-slate-200 px-2 py-1 text-sm outline-none focus:border-blue-500"
                />
              </label>
            </div>
          )}
        </div>
      </section>

      {/* 2. CARTES KPI (Haut) */}
      {kpis.error && <p className="text-sm text-red-600">{kpis.error}</p>}
      {kpis.loading && !kpis.data && <div className="shimmer h-28 rounded-xl" />}
      {kpis.data && <LearningStats kpis={kpis.data} />}

      <Alerts items={data.drift.alerts} />

      <SuggestedRules pending={data.suggestions_pending ?? 0} />

      {/* SUPPRIMÉ : Le message de succès n'est plus géré ici */}
      {/* {msg && <p className="animate-fade rounded-lg bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{msg}</p>} */}

      {/* 3. Rangée 1 : Boucle (2/3) + Dernières améliorations (1/3). Le journal prend la hauteur de la Boucle
          et défile à l'intérieur. Rangée 2 : Champs les plus corrigés (2/3) + Connaissances acquises (1/3).
          Les deux cartes d'une rangée ont la même hauteur. */}
      <section className="grid grid-cols-1 gap-5 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <LoopCard loop={data.loop} />
        </div>
        <div className="min-w-0">
          <RecentImprovements />
        </div>

        {/* Champs les plus corrigés */}
        <div className="flex min-w-0 flex-col overflow-hidden bg-white rounded-xl border border-slate-200 shadow-sm xl:col-span-2">
          <div className="flex items-center justify-between gap-2 px-5 pt-4">
            <h3 className="font-semibold text-slate-900">Champs les plus corrigés</h3>
            {data.stats.length > 0 && <span className="text-xs text-slate-400">{data.stats.length} champ(s)</span>}
          </div>
          <div className="overflow-x-auto">
            <table className="mt-3 w-full">
              <thead className="border-b border-slate-200 bg-slate-50">
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 uppercase">Champ</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 uppercase">Corrigés</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-slate-500 uppercase">Taux d'erreur</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.stats.length === 0 ? (
                  <tr>
                    <td className="px-4 py-8 text-center text-slate-500" colSpan={3}>
                      <div className="flex flex-col items-center">
                        <Layers size={20} className="mb-1 text-slate-300" />
                        Aucune correction enregistrée.
                      </div>
                    </td>
                  </tr>
                ) : (
                  visibleStats.map((item) => (
                    <tr key={`${item.doc_type}-${item.field}`} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <span className="font-medium text-slate-800">{humanize(item.field)}</span>{" "}
                        <span className="text-xs text-slate-400">{typeLabel(item.doc_type)}</span>
                      </td>
                      <td className="px-4 py-3 tabular-nums text-slate-600">
                        {item.corrections}/{item.total}
                      </td>
                      <td className="px-4 py-3 tabular-nums">
                        <div className="flex items-center gap-2">
                          <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-100">
                            <div
                              className={`h-full rounded-full ${
                                item.error_rate > 30
                                  ? "bg-red-500"
                                  : item.error_rate > 10
                                    ? "bg-amber-500"
                                    : "bg-emerald-500"
                              }`}
                              style={{ width: `${Math.min(100, Math.max(0, item.error_rate))}%` }}
                            />
                          </div>
                          <span className="w-10 text-right text-xs font-medium text-slate-600">{item.error_rate}%</span>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {/* Pagination : en bas de la carte, même si la dernière page est incomplète */}
          {data.stats.length > FIELDS_PER_PAGE && (
            <nav
              className="mt-auto flex items-center justify-between gap-3 border-t border-slate-100 px-5 py-3"
              aria-label="Pagination des champs corrigés"
            >
              <button
                type="button"
                className="btn-secondary !px-3 !py-1.5 text-xs"
                disabled={currentFieldsPage <= 1}
                onClick={() => setFieldsPage(currentFieldsPage - 1)}
              >
                <ChevronLeft size={14} />
                Précédent
              </button>
              <span className="text-xs text-slate-500" aria-live="polite">
                Page {currentFieldsPage} sur {fieldsPages}
              </span>
              <button
                type="button"
                className="btn-secondary !px-3 !py-1.5 text-xs"
                disabled={currentFieldsPage >= fieldsPages}
                onClick={() => setFieldsPage(currentFieldsPage + 1)}
              >
                Suivant
                <ChevronRight size={14} />
              </button>
            </nav>
          )}
        </div>

        <div className="min-w-0">
          <AcquiredKnowledge />
        </div>
      </section>
    </div>
  );
}
