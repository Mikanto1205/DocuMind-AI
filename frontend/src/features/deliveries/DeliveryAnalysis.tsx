import { useState } from "react";
import { RefreshCw, Truck } from "lucide-react";
import { NotesHint } from "@/shared/components/NotesHint";
import { useFetch } from "@/shared/hooks/useFetch";
import { Loading } from "@/features/purchases/components/shared";
import type { DeliveryOverview, DeliveryPeriod, Flow } from "@/features/deliveries/types";
import {
  AnomaliesBlock,
  OverviewBlock,
  PartnersBlock,
  PerformanceBlock,
  QualityBlock,
} from "@/features/deliveries/components/Blocks";
import { DeliveryTable } from "@/features/deliveries/components/DeliveryTable";

const PERIODS: [DeliveryPeriod, string][] = [
  ["1", "Aujourd'hui"],
  ["7", "7 jours"],
  ["30", "30 jours"],
  ["90", "90 jours"],
  ["all", "Tout"],
  ["custom", "Personnalisée"],
];
const FLOWS: [Flow, string][] = [
  ["toutes", "Toutes"],
  ["entrantes", "Entrantes"],
  ["sortantes", "Sortantes"],
];

/** Pilier « Analyse des livraisons » : tableau de bord en six blocs, sans navigation secondaire.
 * Toutes les valeurs viennent de /deliveries/overview (calculs déterministes sur les documents importés). */
export default function DeliveryAnalysis() {
  const [period, setPeriod] = useState<DeliveryPeriod>("all");
  const [flow, setFlow] = useState<Flow>("toutes");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [refresh, setRefresh] = useState(0);
  const ready = period === "custom" && !!from && !!to && from <= to;
  const { data, loading, error } = useFetch<DeliveryOverview>("/deliveries/overview", {
    period: period === "custom" && !ready ? "all" : period,
    date_from: ready ? from : undefined,
    date_to: ready ? to : undefined,
    flow,
    r: refresh || undefined, // change à chaque « Actualiser » : nouvelle lecture des données
  });

  return (
    <div className="w-full min-w-0 space-y-4 fit:flex fit:h-full fit:flex-col fit:space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-slate-900">
            <Truck size={22} className="text-blue-600" aria-hidden />
            Analyse des livraisons
          </h2>
          <p className="mt-0.5 max-w-3xl text-sm text-slate-500">
            Suivez vos livraisons entrantes et sortantes, contrôlez les délais et détectez les anomalies.
          </p>
        </div>
        <button
          type="button"
          className="btn-secondary !py-2 text-sm"
          onClick={() => setRefresh((n) => n + 1)}
          disabled={loading}
        >
          <RefreshCw size={16} className={loading ? "animate-spin" : ""} aria-hidden />
          Actualiser
        </button>
      </div>

      <div className="card flex flex-wrap items-center gap-x-4 gap-y-2 p-3 fit:py-2">
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Période">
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
        </div>
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Flux">
          <span className="text-sm font-medium text-slate-700">Flux</span>
          {FLOWS.map(([k, label]) => (
            <button
              key={k}
              type="button"
              aria-pressed={flow === k}
              onClick={() => setFlow(k)}
              className={`chip !py-1 text-xs ${flow === k ? "chip-on" : ""}`}
            >
              {label}
            </button>
          ))}
        </div>
        {data && (
          <div className="ml-auto">
            <NotesHint notes={data.notes} />
          </div>
        )}
      </div>

      {error && (
        <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          Analyse des livraisons indisponible : {error}
        </p>
      )}
      {!data ? (
        !error && loading && <Loading />
      ) : (
        <div className="space-y-4 fit:flex fit:min-h-0 fit:flex-1 fit:flex-col fit:space-y-3" aria-busy={loading}>
          <OverviewBlock data={data} />
          {/* Grand écran : deux rangées de cartes à hauteur fixe, chacune avec son propre défilement */}
          <div className="grid gap-4 xl:grid-cols-2 fit:min-h-0 fit:flex-1 fit:grid-cols-12 fit:grid-rows-2 fit:gap-3">
            <PerformanceBlock data={data} className="xl:col-span-2 fit:col-span-5" />
            <QualityBlock data={data} className="fit:col-span-3" />
            <PartnersBlock data={data} className="fit:col-span-4" />
            <AnomaliesBlock data={data} className="xl:col-span-2 fit:col-span-5" />
            <DeliveryTable
              rows={data.rows}
              inUse={new Set(data.reconciliation.types.filter((t) => t.in_use).map((t) => t.key))}
              className="xl:col-span-2 fit:col-span-7"
            />
          </div>
        </div>
      )}
    </div>
  );
}
