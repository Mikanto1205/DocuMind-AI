import { useState } from "react";
import { FileSignature, Info, RefreshCw } from "lucide-react";
import { NotesHint } from "@/shared/components/NotesHint";
import { useAuth } from "@/features/auth/useAuth";
import { useFetch } from "@/shared/hooks/useFetch";
import type { PeriodKey } from "@/features/finance/types";
import type { ContractOverview } from "@/features/contracts/types";
import { ContractKpis } from "@/features/contracts/components/ContractKpis";
import { ContractCharts } from "@/features/contracts/components/ContractCharts";
import { FeatureBlocks, type PanelTab } from "@/features/contracts/components/FeatureBlocks";
import { ContractTable } from "@/features/contracts/components/ContractTable";
import { ContractPanel } from "@/features/contracts/components/ContractPanel";
import { AnalyzeExisting } from "@/features/contracts/components/AnalyzeExisting";

const PERIODS: [PeriodKey, string][] = [
  ["7", "7 jours"],
  ["30", "30 jours"],
  ["90", "90 jours"],
  ["365", "12 mois"],
  ["all", "Tout"],
  ["custom", "Personnalisée"],
];

const DISCLAIMER =
  "Une analyse automatique est une aide à la décision : elle ne remplace pas une vérification juridique et ne " +
  "déclare jamais un contrat valide ou invalide. Les contrats sont analysés localement ; ils ne sont pas envoyés au " +
  "fournisseur d'IA externe, sauf autorisation explicite d'un administrateur.";

/** Analyse des contrats : vue d'ensemble, cinq fonctionnalités, liste des contrats et fiche détaillée. */
export default function ContractAnalysis() {
  const { user } = useAuth();
  const canWrite = user?.role === "admin" || user?.role === "superviseur";
  const [period, setPeriod] = useState<PeriodKey>("all");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [tab, setTab] = useState<PanelTab>("synthese");
  const customReady = period === "custom" && !!from && !!to && from <= to;
  const params = {
    period: period === "custom" && !customReady ? "all" : period,
    date_from: customReady ? from : undefined,
    date_to: customReady ? to : undefined,
  };
  const { data, loading, error, reload } = useFetch<ContractOverview>("/contracts/overview", params);
  const rows = data?.rows ?? [];
  const current = rows.some((r) => r.id === selected) ? selected : null;

  const openTab = (t: PanelTab) => {
    setTab(t);
    if (!current && rows.length) setSelected(rows[0].id);
    // La fiche apparaît au rendu suivant : on la fait défiler à l'écran une fois affichée
    setTimeout(
      () => document.getElementById("contract-panel")?.scrollIntoView({ behavior: "smooth", block: "start" }),
      80,
    );
  };

  return (
    <div className="w-full min-w-0 space-y-4 fit:flex fit:h-full fit:flex-col fit:space-y-3">
      {/* En-tête du pilier (page centrale « Analyses spécialisées ») */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-slate-900">
            <FileSignature size={22} className="text-blue-600" aria-hidden />
            Analyse des contrats
          </h2>
          <p className="mt-0.5 text-sm text-slate-500">
            Comprenez vos engagements, détectez les risques et suivez vos échéances.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canWrite && <AnalyzeExisting onDone={reload} />}
          <button type="button" className="btn-secondary !py-2 text-sm" onClick={() => reload()}>
            <RefreshCw size={16} className={loading ? "animate-spin" : ""} aria-hidden />
            Actualiser
          </button>
        </div>
      </div>

      <div className="card flex flex-wrap items-center gap-2 p-3 fit:py-2" role="group" aria-label="Période">
        <span className="text-sm font-medium text-slate-700">Période</span>
        {PERIODS.map(([k, label]) => (
          <button
            key={k}
            type="button"
            className={`chip !py-1 text-xs ${period === k ? "chip-on" : ""}`}
            aria-pressed={period === k}
            onClick={() => setPeriod(k)}
          >
            {label}
          </button>
        ))}
        {period === "custom" && (
          <>
            <input
              type="date"
              className="input !w-auto !py-1 text-sm"
              value={from}
              onChange={(e) => setFrom(e.target.value)}
              aria-label="Du"
            />
            <input
              type="date"
              className="input !w-auto !py-1 text-sm"
              value={to}
              onChange={(e) => setTo(e.target.value)}
              aria-label="Au"
            />
            {from && to && from > to && (
              <span role="alert" className="text-sm text-red-600">
                La date de début doit précéder la date de fin.
              </span>
            )}
          </>
        )}
        <span className="ml-auto text-xs text-slate-500">Date de signature (à défaut, date d'import)</span>
        <div className="hidden fit:block">
          <NotesHint notes={[DISCLAIMER]} />
        </div>
      </div>

      {error && (
        <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          Analyse indisponible : {error}
        </p>
      )}
      <ContractKpis data={data} loading={loading && !data} alertDays={data?.alert_days ?? 60} />
      {data && <FeatureBlocks features={data.features} onOpen={openTab} disabled={!rows.length} />}
      {/* Grand écran : graphiques puis tableau, deux rangées à hauteur fixe avec défilement propre */}
      <div className="space-y-4 fit:grid fit:min-h-0 fit:flex-1 fit:grid-cols-12 fit:grid-rows-[minmax(0,4fr)_minmax(0,5fr)] fit:gap-3 fit:space-y-0">
        {data && data.kpis.total + rows.length > 0 && <ContractCharts data={data} />}

        {data && rows.length === 0 && (
          <div className="card p-8 text-center text-sm text-slate-500">
            Aucun contrat analysé sur cette période. Les contrats, avenants et annexes importés dans DocuMind sont
            analysés automatiquement ; un document déjà présent peut aussi être analysé avec « Analyser un document ».
          </div>
        )}
        {rows.length > 0 && (
          // Fiche affichée seulement à la demande ; côte à côte, elle prend la hauteur du tableau (pas d'espace blanc)
          <div className={`grid gap-4 fit:col-span-12 fit:min-h-0 fit:grid-rows-1 ${current ? "2xl:grid-cols-3" : ""}`}>
            <div
              className={`flex min-w-0 fit:min-h-0 ${current ? "2xl:col-span-2 2xl:min-h-[34rem] fit:2xl:min-h-0" : ""}`}
            >
              <ContractTable rows={rows} selected={current} onSelect={setSelected} params={params} />
            </div>
            {current && (
              <div id="contract-panel" className="min-w-0 2xl:relative">
                <div className="flex 2xl:absolute 2xl:inset-0">
                  <ContractPanel
                    onClose={() => setSelected(null)}
                    id={current}
                    tab={tab}
                    onTab={setTab}
                    canWrite={canWrite}
                    onChanged={reload}
                    principals={rows
                      .filter((r) => r.kind === "principal" && !r.duplicate)
                      .map((r) => ({ id: r.id, label: `${r.reference ?? r.filename} · ${r.parties.join(" ↔ ")}` }))}
                  />
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      <p className="flex gap-2 rounded-xl border border-blue-100 bg-blue-50/60 px-4 py-3 text-sm text-slate-700 fit:hidden">
        <Info size={17} className="mt-0.5 shrink-0 text-blue-600" aria-hidden />
        {DISCLAIMER}
      </p>
    </div>
  );
}
