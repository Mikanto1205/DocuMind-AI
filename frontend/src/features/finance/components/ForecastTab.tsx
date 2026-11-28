import { useState } from "react";
import { Download, Info, Landmark, RefreshCw, ShieldCheck } from "lucide-react";
import { NotesHint } from "@/shared/components/NotesHint";
import { downloadBlob, errMsg } from "@/shared/api/client";
import { useFetch } from "@/shared/hooks/useFetch";
import type { Forecast } from "@/features/finance/types";
import { dateOnly, money, NO_CURRENCY } from "@/features/finance/format";
import { ForecastChart } from "@/features/finance/components/ForecastChart";
import { ForecastKpis } from "@/features/finance/components/ForecastKpis";
import { FlowTable } from "@/features/finance/components/FlowTable";

const HORIZONS = [1, 3, 6, 12] as const;
const RELIABILITY_TONE: Record<string, string> = {
  elevee: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  moyenne: "bg-blue-50 text-blue-700 ring-blue-200",
  faible: "bg-amber-50 text-amber-700 ring-amber-200",
  insuffisante: "bg-slate-100 text-slate-600 ring-slate-200",
};

/** Onglet 2 : prévisions de trésorerie, distinctes des résultats ; confirmé et estimé toujours séparés. */
export function ForecastTab() {
  const [months, setMonths] = useState<(typeof HORIZONS)[number]>(3);
  const [cur, setCur] = useState<string | null>(null);
  const [exportError, setExportError] = useState("");
  const [allNotes, setAllNotes] = useState(false);
  const { data, loading, error, reload } = useFetch<Forecast>("/finance/forecast", { months });

  if (error)
    return (
      <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
        Prévisions indisponibles : {error}{" "}
        <button type="button" className="font-medium underline" onClick={() => reload()}>
          Réessayer
        </button>
      </p>
    );
  if (!data) return <div className="shimmer h-72 rounded-xl" aria-busy="true" />;

  // Devise affichée : celle choisie, sinon la première qui a des flux (jamais d'addition entre devises)
  const withFlows = data.currencies.filter((c) => data.flows.some((f) => f.currency === c.currency));
  const current = data.currencies.find((c) => c.currency === cur) ?? withFlows[0] ?? data.currencies[0] ?? null;
  const flows = data.flows.filter((f) => f.currency === current?.currency);
  const undated = data.undated.filter((f) => f.currency === current?.currency);

  const exportCsv = async () => {
    setExportError("");
    try {
      await downloadBlob("/finance/forecast/export", `previsions_tresorerie_${months}_mois.csv`, { months });
    } catch (e) {
      setExportError(errMsg(e));
    }
  };

  return (
    <div className="space-y-4 fit:flex fit:h-full fit:flex-col fit:space-y-3">
      <div className="card flex flex-wrap items-center gap-2 p-3 fit:py-2">
        <span className="text-sm font-medium text-slate-700">Horizon</span>
        <div className="flex gap-1" role="group" aria-label="Horizon de prévision">
          {HORIZONS.map((m) => (
            <button
              key={m}
              type="button"
              className={`chip !py-1 text-xs ${months === m ? "chip-on" : ""}`}
              aria-pressed={months === m}
              onClick={() => setMonths(m)}
            >
              {m} mois
            </button>
          ))}
        </div>
        {data.currencies.length > 1 && (
          <select
            className="input !w-auto !py-1 text-sm"
            value={current?.currency ?? ""}
            onChange={(e) => setCur(e.target.value)}
            aria-label="Devise des prévisions"
          >
            {data.currencies.map((c) => (
              <option key={c.currency} value={c.currency}>
                {c.currency === NO_CURRENCY ? "Devise non précisée" : c.currency}
              </option>
            ))}
          </select>
        )}
        <span className="text-xs text-slate-500">Au {dateOnly(data.today)}</span>
        <div className="ml-auto flex items-center gap-2">
          <NotesHint notes={data.hypotheses} label="Méthode de calcul" />
          <button type="button" className="btn-secondary !py-1.5 text-sm" onClick={() => reload()}>
            <RefreshCw size={15} className={loading ? "animate-spin" : ""} aria-hidden />
            Actualiser
          </button>
          <button type="button" className="btn-secondary !py-1.5 text-sm" onClick={exportCsv}>
            <Download size={15} aria-hidden />
            Exporter les prévisions
          </button>
        </div>
        {exportError && <p className="w-full text-sm text-red-600">{exportError}</p>}
      </div>

      {data.insufficient || !current ? (
        <div className="card flex flex-col items-center gap-2 p-8 text-center text-sm text-slate-600">
          <Info size={28} className="text-slate-400" aria-hidden />
          <p className="font-semibold text-slate-800">Données insuffisantes pour une prévision</p>
          <p className="max-w-xl">
            Aucune facture non réglée avec échéance, aucun paiement programmé et pas assez d'historique de dépenses.
            DocuMind n'affiche pas de chiffres inventés : la prévision apparaîtra dès que ces données existeront.
          </p>
          <ul className="mt-2 max-w-xl space-y-1 text-left text-xs text-slate-500">
            {data.notes.map((n) => (
              <li key={n}>• {n}</li>
            ))}
          </ul>
        </div>
      ) : (
        <>
          <ForecastKpis c={current} treasury={data.treasury} months={months} />

          <div className="grid gap-4 xl:grid-cols-3 fit:min-h-0 fit:flex-[5_1_0%] fit:grid-rows-1 fit:gap-3">
            <ForecastChart c={current} unit={data.unit} />
            <section className="card space-y-3 p-4 fit:min-h-0 card-scroll">
              <h3 className="flex items-center gap-2 font-semibold text-slate-900">
                <ShieldCheck size={18} className="text-blue-600" aria-hidden />
                Fiabilité des prévisions
              </h3>
              <span
                className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ${RELIABILITY_TONE[current.reliability.level]}`}
              >
                {current.reliability.label}
              </span>
              <p className="text-sm text-slate-600">{current.reliability.explanation}</p>
              {data.treasury && (
                <p className="flex gap-2 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
                  <Landmark size={14} className="mt-0.5 shrink-0" aria-hidden />
                  <span>
                    Trésorerie connue : {money(data.treasury.amount, data.treasury.currency)} au{" "}
                    {dateOnly(data.treasury.date)} (relevé « {data.treasury.document.filename} »
                    {data.treasury.validated ? "" : ", non validé"}
                    {data.treasury.from_text ? ", solde lu dans le texte" : ""}).
                  </span>
                </p>
              )}
              {data.notes.length > 0 && (
                <div>
                  <ul id="prevision-remarques" className="space-y-1 text-xs text-slate-600">
                    {(allNotes ? data.notes : data.notes.slice(0, 2)).map((n) => (
                      <li key={n} className="flex gap-1.5">
                        <Info size={13} className="mt-0.5 shrink-0 text-blue-600" aria-hidden />
                        {n}
                      </li>
                    ))}
                  </ul>
                  {data.notes.length > 2 && (
                    <button
                      type="button"
                      className="mt-1.5 text-xs font-medium text-blue-700 hover:underline"
                      aria-expanded={allNotes}
                      aria-controls="prevision-remarques"
                      onClick={() => setAllNotes((v) => !v)}
                    >
                      {allNotes ? "Afficher moins" : `Afficher les ${data.notes.length - 2} autres remarques`}
                    </button>
                  )}
                </div>
              )}
            </section>
          </div>

          <div className="grid gap-4 xl:grid-cols-2 fit:min-h-0 fit:flex-[4_1_0%] fit:grid-rows-1 fit:gap-3">
            <FlowTable
              key={`in-${current.currency}-${months}`}
              title="Prévision des encaissements"
              kind="encaissement"
              flows={flows}
              undated={undated}
              empty="Aucun encaissement attendu : aucune facture client non réglée identifiée."
            />
            <FlowTable
              key={`out-${current.currency}-${months}`}
              title="Prévision des décaissements"
              kind="decaissement"
              flows={flows}
              undated={undated}
              empty="Aucun décaissement connu sur l'horizon choisi."
            />
          </div>
        </>
      )}
    </div>
  );
}
