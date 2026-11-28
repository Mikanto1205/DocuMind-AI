import { useState } from "react";
import { FileText, RefreshCw, ShoppingCart } from "lucide-react";
import { useAuth } from "@/features/auth/useAuth";
import type { PeriodKey } from "@/features/finance/types";
import { Dashboard } from "@/features/purchases/components/Overview";

const PERIODS: [PeriodKey, string][] = [
  ["30", "30 jours"],
  ["90", "90 jours"],
  ["365", "12 mois"],
  ["all", "Tout"],
  ["custom", "Personnalisée"],
];

/** Pilier « Analyse des achats » : une seule page de six blocs, sans navigation secondaire ; les détails
 * (fournisseur, anomalie, dossier de rapprochement, document, analyse détaillée) s'ouvrent en fenêtre. */
export default function PurchaseAnalysis() {
  const { user } = useAuth();
  const canWrite = user?.role === "admin" || user?.role === "superviseur";
  const [period, setPeriod] = useState<PeriodKey>("all");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [documents, setDocuments] = useState(false);
  const ready = period === "custom" && !!from && !!to && from <= to;
  const params = {
    period: period === "custom" && !ready ? "all" : period,
    date_from: ready ? from : undefined,
    date_to: ready ? to : undefined,
    r: refresh || undefined, // change à chaque « Actualiser » : nouvelle lecture des données
  };

  return (
    <div className="w-full min-w-0 space-y-4 fit:flex fit:h-full fit:flex-col fit:space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-slate-900">
            <ShoppingCart size={22} className="text-blue-600" aria-hidden />
            Analyse des achats
          </h2>
          <p className="mt-0.5 max-w-3xl text-sm text-slate-500">
            Suivez, contrôlez et analysez vos achats afin d'améliorer la gestion des dépenses et la maîtrise des
            fournisseurs.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-secondary !py-2 text-sm" onClick={() => setDocuments(true)}>
            <FileText size={16} aria-hidden />
            Documents analysés
          </button>
          <button type="button" className="btn-secondary !py-2 text-sm" onClick={() => setRefresh((n) => n + 1)}>
            <RefreshCw size={16} aria-hidden />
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
        <span className="ml-auto text-xs text-slate-500">Date du document (émission, livraison…)</span>
      </div>

      <Dashboard
        params={params}
        refresh={refresh}
        canWrite={canWrite}
        documents={documents}
        onDocuments={setDocuments}
      />
    </div>
  );
}
