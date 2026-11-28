import { useState } from "react";
import { CalendarRange, Coins, LineChart, RefreshCw, BarChart3 } from "lucide-react";
import { NotesHint } from "@/shared/components/NotesHint";
import { useFetch } from "@/shared/hooks/useFetch";
import type { FinanceResults, PeriodKey } from "@/features/finance/types";
import { PERIODS } from "@/features/finance/format";
import { KpiCards } from "@/features/finance/components/KpiCards";
import { ResultsTab } from "@/features/finance/components/ResultsTab";
import { ForecastTab } from "@/features/finance/components/ForecastTab";

type Tab = "results" | "forecast";

/** Analyse financière : résultats du traitement des documents financiers et prévisions de trésorerie. */
export default function FinancialAnalysis() {
  const [tab, setTab] = useState<Tab>("results");
  const [period, setPeriod] = useState<PeriodKey>("all");
  const [basis, setBasis] = useState<"document" | "import">("document");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  // Période personnalisée : appliquée seulement quand les deux dates sont valides
  const custom = period === "custom";
  const customError = custom && from && to && from > to ? "La date de début doit précéder la date de fin." : "";
  const customReady = custom && !!from && !!to && !customError;
  const params = {
    period: custom && !customReady ? "all" : period,
    date_from: customReady ? from : undefined,
    date_to: customReady ? to : undefined,
    basis,
  };
  const results = useFetch<FinanceResults>("/finance/results", params);

  return (
    <div className="w-full min-w-0 space-y-4 fit:flex fit:h-full fit:flex-col fit:space-y-3">
      {/* En-tête du pilier (page centrale « Analyses spécialisées ») */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-slate-900">
            <Coins size={22} className="text-blue-600" aria-hidden />
            Analyse financière
          </h2>
          <p className="mt-0.5 text-sm text-slate-500">
            Résultats d'analyse et prévisions pour une meilleure gestion financière.
          </p>
        </div>
        <button type="button" className="btn-secondary !py-2 text-sm" onClick={() => results.reload()}>
          <RefreshCw size={16} className={results.loading ? "animate-spin" : ""} aria-hidden />
          Actualiser
        </button>
      </div>

      {/* Période (résultats et indicateurs) */}
      <div
        className={`card flex flex-wrap items-center gap-2 p-3 fit:py-2 ${tab === "forecast" ? "fit:hidden" : ""}`}
        role="group"
        aria-label="Période analysée"
      >
        <CalendarRange size={18} className="text-slate-500" aria-hidden />
        <select
          className="input !w-auto"
          value={period}
          onChange={(e) => setPeriod(e.target.value as PeriodKey)}
          aria-label="Période"
        >
          {PERIODS.map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </select>
        {custom && (
          <>
            <input
              type="date"
              className="input !w-auto"
              value={from}
              onChange={(e) => setFrom(e.target.value)}
              aria-label="Du"
            />
            <input
              type="date"
              className="input !w-auto"
              value={to}
              onChange={(e) => setTo(e.target.value)}
              aria-label="Au"
            />
          </>
        )}
        <select
          className="input !w-auto"
          value={basis}
          onChange={(e) => setBasis(e.target.value as "document" | "import")}
          aria-label="Date prise en compte"
          title="Date du document (émission, paiement…) ou date d'import dans DocuMind"
        >
          <option value="document">Date du document</option>
          <option value="import">Date d'import</option>
        </select>
        {customError && (
          <p role="alert" className="text-sm text-red-600">
            {customError}
          </p>
        )}
        {custom && !customReady && !customError && (
          <p className="text-sm text-slate-500">
            Choisissez les deux dates : toute la période est affichée en attendant.
          </p>
        )}
        {tab === "forecast" && (
          <p className="ml-auto text-xs text-slate-500">
            La période s'applique aux résultats ; les prévisions partent d'aujourd'hui.
          </p>
        )}
      </div>

      {results.error && (
        <p
          role="alert"
          className="flex flex-wrap items-center gap-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          Résultats indisponibles : {results.error}
          <button type="button" className="font-medium underline" onClick={() => results.reload()}>
            Réessayer
          </button>
        </p>
      )}
      {/* Indicateurs des résultats : masqués sur grand écran dans l'onglet Prévisions (qui a les siens) */}
      <div className={tab === "forecast" ? "fit:hidden" : ""}>
        <KpiCards data={results.data} loading={results.loading && !results.data} />
      </div>

      <div className="flex flex-wrap gap-1 border-b border-slate-200" role="tablist" aria-label="Analyse financière">
        {(
          [
            ["results", "Résultats de l'analyse financière", BarChart3],
            ["forecast", "Prévisions financières", LineChart],
          ] as const
        ).map(([k, label, Icon]) => (
          <button
            key={k}
            role="tab"
            id={`tab-${k}`}
            aria-selected={tab === k}
            aria-controls={`panel-${k}`}
            className={`-mb-px inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-semibold transition-colors ${
              tab === k ? "border-blue-600 text-blue-700" : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
            onClick={() => setTab(k)}
          >
            <Icon size={17} aria-hidden />
            {label}
          </button>
        ))}
        {tab === "results" && results.data && (
          <div className="ml-auto hidden self-center pb-1 fit:block">
            <NotesHint notes={results.data.notes} />
          </div>
        )}
      </div>

      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="fit-fill">
        {tab === "results" ? <ResultsTab results={results} params={params} /> : <ForecastTab />}
      </div>
    </div>
  );
}
