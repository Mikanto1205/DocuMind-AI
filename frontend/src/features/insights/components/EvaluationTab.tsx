import { useCallback, useMemo, useState } from "react";
import { BarChart3, Loader2 } from "lucide-react";
import type { EvaluationReport, ReportParams } from "@/features/insights/types";
import { useFetch } from "@/shared/hooks/useFetch";
import { FieldDetailView, TypeDetail } from "@/features/insights/components/report/DetailViews";
import { ProblemFields } from "@/features/insights/components/report/ProblemFields";
import { GlobalImprovement } from "@/features/insights/components/report/GlobalImprovement";
import { QualityTrend } from "@/features/insights/components/report/QualityTrend";
import { ReportFilters, type Filters } from "@/features/insights/components/report/ReportFilters";
import { ReportKpis } from "@/features/insights/components/report/ReportKpis";
import { TypeQuality } from "@/features/insights/components/report/TypeQuality";

const isoDay = (d: Date) => d.toISOString().slice(0, 10);
const daysAgo = (n: number) => isoDay(new Date(Date.now() - n * 86_400_000));

/** Rapport d'évaluation : consultation de la qualité des extractions (vérité terrain = valeurs validées). */
export function EvaluationTab() {
  const [filters, setFilters] = useState<Filters>(() => ({
    period: 30,
    start: daysAgo(30),
    end: isoDay(new Date()),
    docType: "",
  }));
  const [typeOpen, setTypeOpen] = useState<string | null>(null);
  const [fieldOpen, setFieldOpen] = useState<string | null>(null);

  // Paramètres communs à la page et aux vues détaillées
  const params = useMemo<ReportParams>(() => {
    const p: ReportParams =
      filters.period === "custom" ? { start_date: filters.start, end_date: filters.end } : { days: filters.period };
    if (filters.docType) p.doc_type = filters.docType;
    return p;
  }, [filters]);

  const { data, loading, error } = useFetch<EvaluationReport>("/insights/evaluation/report", params);
  const closeType = useCallback(() => setTypeOpen(null), []);
  const closeField = useCallback(() => setFieldOpen(null), []);

  return (
    <div className="space-y-5">
      {/* 1. En-tête */}
      <header className="flex items-center gap-3">
        <span className="rounded-xl bg-blue-600 p-3 text-white shadow-sm">
          <BarChart3 size={26} />
        </span>
        <div>
          <h2 className="flex items-center gap-2 text-2xl font-bold text-slate-900">
            Rapport d'évaluation
            {loading && data && <Loader2 size={18} className="animate-spin text-blue-500" aria-label="Actualisation" />}
          </h2>
          <p className="text-sm text-slate-500">Analyse de la qualité documentaire de DocuMind AI</p>
        </div>
      </header>

      {/* 2. Filtres */}
      <ReportFilters value={filters} onChange={setFilters} options={data?.filtres ?? null} />

      {error && <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
      {loading && !data && !error && (
        <div className="space-y-5">
          <div className="shimmer h-36 rounded-xl" />
          <div className="shimmer h-80 rounded-xl" />
        </div>
      )}

      {data && (
        <div className={`space-y-5 transition-opacity ${loading ? "opacity-60" : ""}`}>
          {/* 3. Indicateurs */}
          <ReportKpis data={data.indicateurs} />

          {/* 4. Évolution de la qualité et amélioration globale (calculée sur la même courbe) */}
          <section className="grid gap-5 xl:grid-cols-3">
            <div className="xl:col-span-2">
              <QualityTrend points={data.evolution.points} granularity={data.evolution.granularite} />
            </div>
            <GlobalImprovement trend={data.evolution} />
          </section>

          {/* 5. Champs problématiques et qualité par type */}
          <section className="grid gap-5 xl:grid-cols-3">
            <div className="min-w-0 xl:col-span-2">
              <ProblemFields rows={data.champs} onOpen={setFieldOpen} />
            </div>
            <TypeQuality rows={data.par_type} onOpen={setTypeOpen} />
          </section>

          <p className="text-xs text-slate-400">
            Vérité terrain : valeur validée par un opérateur. Un champ est juste s'il a été validé sans correction ; un
            document est correct s'il a été validé sans aucune correction. Les évolutions des indicateurs et des champs
            comparent la période choisie à la période précédente de même durée.
          </p>
        </div>
      )}

      {typeOpen && data && (
        <TypeDetail
          docType={typeOpen}
          types={data.par_type}
          params={params}
          onType={setTypeOpen}
          onField={(f) => {
            setTypeOpen(null);
            setFieldOpen(f);
          }}
          onClose={closeType}
        />
      )}
      {fieldOpen && <FieldDetailView field={fieldOpen} params={params} onClose={closeField} />}
    </div>
  );
}
