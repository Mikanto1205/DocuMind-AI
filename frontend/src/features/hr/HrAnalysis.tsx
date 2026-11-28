import { useState } from "react";
import { ChevronRight, Lock, RefreshCw, Search, Users } from "lucide-react";
import { useFetch } from "@/shared/hooks/useFetch";
import type { HrOverview, HrPeriod } from "@/features/hr/types";
import { HrKpis } from "@/features/hr/components/HrKpis";
import { HrCharts } from "@/features/hr/components/HrCharts";
import { HrPillars } from "@/features/hr/components/HrPillars";
import { HrAlerts } from "@/features/hr/components/HrAlerts";
import { HrDocuments } from "@/features/hr/components/HrDocuments";

const PERIODS: [HrPeriod, string][] = [
  ["7", "7 derniers jours"],
  ["30", "30 derniers jours"],
  ["60", "60 derniers jours"],
  ["all", "Toute la période"],
  ["custom", "Personnalisée"],
];

/** Pilier « Analyse RH » de la page Analyses spécialisées : indicateurs, graphiques, six piliers RH, alertes,
 * analyse croisée et documents. Toutes les valeurs viennent des documents traités (aucun chiffre fictif). */
export default function HrAnalysis({ onBack }: { onBack: () => void }) {
  const [period, setPeriod] = useState<HrPeriod>("all");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [search, setSearch] = useState("");
  const ready = period === "custom" && !!from && !!to && from <= to;
  const { data, loading, error, reload } = useFetch<HrOverview>("/hr/overview", {
    period: period === "custom" && !ready ? "all" : period,
    date_from: ready ? from : undefined,
    date_to: ready ? to : undefined,
  });

  return (
    <div className="w-full min-w-0 space-y-4 fit:flex fit:h-full fit:flex-col fit:space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <nav aria-label="Fil d'Ariane" className="flex items-center gap-1 text-xs text-slate-500">
            <button type="button" className="hover:text-blue-700 hover:underline" onClick={onBack}>
              Analyses spécialisées
            </button>
            <ChevronRight size={12} aria-hidden />
            <span aria-current="page" className="font-medium text-slate-700">
              Analyse RH
            </span>
          </nav>
          <h2 className="mt-1 flex items-center gap-2 text-xl font-bold text-slate-900">
            <Users size={22} className="text-blue-600" aria-hidden />
            Analyse RH
          </h2>
          <p className="mt-0.5 text-sm text-slate-500">Analyse intelligente des ressources humaines.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="relative">
            <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              className="input !w-60 !py-2 !pl-9 text-sm"
              type="search"
              placeholder={
                data?.can_see_people === false ? "Rechercher un document…" : "Rechercher un document ou un employé…"
              }
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label="Rechercher un document ou un employé"
            />
          </label>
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
            aria-pressed={period === k}
            onClick={() => setPeriod(k)}
            className={`chip !py-1 text-xs ${period === k ? "chip-on" : ""}`}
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
        <span className="ml-auto text-xs text-slate-500">Date du document (paiement, signature…)</span>
      </div>

      {data && !data.can_see_people && (
        <p className="flex items-center gap-2 rounded-lg bg-slate-100 px-3 py-2 text-xs text-slate-600">
          <Lock size={14} aria-hidden />
          Votre rôle donne accès aux résultats agrégés : noms, matricules et montants individuels sont masqués.
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          Analyse RH indisponible : {error}
        </p>
      )}
      <HrKpis data={data} loading={loading && !data} />
      {data && data.kpis.documents === 0 && !data.pillars.staff.length ? (
        <div className="card p-8 text-center text-sm text-slate-500">
          Aucun document RH traité sur cette période. Contrats de travail, bulletins de paie, attestations, demandes de
          congé, CV… apparaissent ici dès qu'ils sont lus par DocuMind.
        </div>
      ) : (
        data && (
          // Grand écran : deux rangées à hauteur fixe ; chaque carte défile dans son propre cadre
          <div className="space-y-4 fit:grid fit:min-h-0 fit:flex-1 fit:grid-cols-12 fit:grid-rows-[minmax(0,5fr)_minmax(0,4fr)] fit:gap-3 fit:space-y-0">
            <HrCharts data={data} />
            <HrPillars data={data} search={search} />
            <HrAlerts alerts={data.alerts} comparisons={data.comparisons} search={search} />
            <HrDocuments data={data} search={search} />
          </div>
        )
      )}
    </div>
  );
}
