import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, CheckCircle2, Clock3, Download, Eye, FileText, Loader2, Search, Star } from "lucide-react";
import { downloadBlob, errMsg } from "@/shared/api/client";
import { useFetch } from "@/shared/hooks/useFetch";
import type { EvalRun, RunMode } from "@/features/quality/types";
import { fmtDateTime, MODE_TONE, pct, VERDICT_TONE } from "@/features/quality/components/evaluation/format";

const PERIODS: [string, string][] = [
  ["7", "7 derniers jours"],
  ["30", "30 derniers jours"],
  ["90", "90 derniers jours"],
  ["", "Toutes les dates"],
];

function useDebounced<T>(v: T, ms: number) {
  const [x, setX] = useState(v);
  useEffect(() => {
    const t = setTimeout(() => setX(v), ms);
    return () => clearTimeout(t);
  }, [v, ms]);
  return x;
}

/** Historique des évaluations : recherche, filtres mode et période, export CSV respectant les filtres. */
export function EvaluationHistory({
  version,
  onDetail,
  onReference,
}: {
  version: number;
  onDetail: (id: string) => void;
  onReference: (id: string) => void;
}) {
  const [search, setSearch] = useState("");
  const [mode, setMode] = useState<RunMode | "">("");
  const [days, setDays] = useState("");
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");
  const q = useDebounced(search, 300);
  const params: Record<string, string | number> = { v: version };
  if (q.trim()) params.search = q.trim();
  if (mode) params.mode = mode;
  if (days) params.days = Number(days);
  const runs = useFetch<EvalRun[]>("/quality/runs", params, (r) => r.some((x) => x.status === "running"));

  const exportCsv = async () => {
    setExporting(true);
    setError("");
    try {
      const { v: _v, ...filters } = params;
      void _v;
      await downloadBlob("/quality/runs/export", "evaluations.csv", filters);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setExporting(false);
    }
  };

  const SELECT =
    "rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 outline-none focus:border-blue-500";

  return (
    <section className="card p-5">
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <h3 className="mr-auto flex items-center gap-2 text-lg font-semibold text-slate-900">
          <Clock3 size={20} className="text-blue-600" />
          Historique des évaluations
        </h3>
        <label className="relative">
          <Search size={15} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Rechercher une évaluation…"
            aria-label="Rechercher une évaluation (date, modèle, verdict)"
            className="w-60 rounded-lg border border-slate-200 py-2 pl-8 pr-2 text-sm outline-none focus:border-blue-500"
          />
        </label>
        <select
          className={SELECT}
          value={mode}
          onChange={(e) => setMode(e.target.value as RunMode | "")}
          aria-label="Mode"
        >
          <option value="">Tous les modes</option>
          <option value="heuristique">Heuristique</option>
          <option value="complet">Complet</option>
          <option value="apprentissage">Apprentissage</option>
        </select>
        <select className={SELECT} value={days} onChange={(e) => setDays(e.target.value)} aria-label="Période">
          {PERIODS.map(([k, l]) => (
            <option key={k} value={k}>
              {l}
            </option>
          ))}
        </select>
        <button type="button" className="btn-secondary" onClick={exportCsv} disabled={exporting || !runs.data?.length}>
          {exporting ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}
          Exporter
        </button>
      </div>
      {error && <p className="mb-2 text-sm text-red-600">{error}</p>}

      <div className="overflow-x-auto rounded-xl border border-slate-200">
        <table className="w-full min-w-[980px] text-sm">
          <thead className="bg-slate-50 text-left text-slate-600">
            <tr>
              {["Date", "Mode", "Modèle", "Documents", "Précision champs", "Classification", "Verdict", "Actions"].map(
                (h) => (
                  <th key={h} className="px-3 py-2.5 font-semibold">
                    {h}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {runs.error && (
              <tr>
                <td colSpan={8} className="px-3 py-6 text-center text-red-600">
                  {runs.error}
                </td>
              </tr>
            )}
            {runs.loading && !runs.data && (
              <tr>
                <td colSpan={8} className="p-3">
                  <div className="shimmer h-20 rounded-lg" />
                </td>
              </tr>
            )}
            {runs.data?.length === 0 && (
              <tr>
                <td colSpan={8} className="px-3 py-8 text-center text-slate-500">
                  Aucune évaluation ne correspond aux filtres.
                </td>
              </tr>
            )}
            {runs.data?.map((r) => {
              const delta = r.summary?.delta;
              return (
                <tr key={r.id} className="hover:bg-blue-50/30">
                  <td className="whitespace-nowrap px-3 py-2.5">
                    {r.baseline && (
                      <Star
                        size={13}
                        className="mr-1 inline fill-amber-400 text-amber-500"
                        aria-label="Évaluation de référence"
                      />
                    )}
                    {fmtDateTime(r.started_at)}
                  </td>
                  <td className="px-3 py-2.5">
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${MODE_TONE[r.mode] ?? ""}`}>
                      {r.mode_label}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 text-slate-600">{r.model ?? "—"}</td>
                  <td className="px-3 py-2.5 tabular-nums">
                    {r.status === "running" ? (
                      <span className="flex items-center gap-1 text-blue-600">
                        <Loader2 size={13} className="animate-spin" />
                        {r.done} / {r.total}
                      </span>
                    ) : (
                      `${r.done} / ${r.total}`
                    )}
                  </td>
                  <td className="px-3 py-2.5 tabular-nums">
                    {pct(r.precision)}
                    {delta !== undefined && delta !== 0 && (
                      <span
                        className={`ml-1 inline-flex items-center text-xs ${delta > 0 ? "text-emerald-600" : "text-red-600"}`}
                        title="Écart avec l'évaluation de référence"
                      >
                        {delta > 0 ? <ArrowUp size={12} /> : <ArrowDown size={12} />}
                        {Math.abs(delta)}
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2.5 tabular-nums">{pct(r.classification_accuracy)}</td>
                  <td className="px-3 py-2.5">
                    {r.status === "error" ? (
                      <span
                        className="rounded-full bg-red-50 px-2.5 py-0.5 text-xs font-medium text-red-700"
                        title={r.error ?? ""}
                      >
                        Erreur
                      </span>
                    ) : r.verdict ? (
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${VERDICT_TONE[r.verdict] ?? "bg-slate-100"}`}
                      >
                        {r.verdict === "ok" && <CheckCircle2 size={12} />}
                        {r.verdict_label}
                      </span>
                    ) : (
                      <span className="text-xs text-slate-400">—</span>
                    )}
                    {r.decision && (
                      <span
                        className={`ml-1 text-xs ${r.decision === "adoptee" ? "text-emerald-700" : "text-slate-500"}`}
                      >
                        · {r.decision === "adoptee" ? "adoptée" : "refusée"}
                      </span>
                    )}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <button
                      type="button"
                      className="btn-secondary !px-2.5 !py-1 text-xs"
                      onClick={() => onDetail(r.id)}
                    >
                      <Eye size={13} />
                      Détails
                    </button>{" "}
                    <button
                      type="button"
                      className="btn-secondary !px-2.5 !py-1 text-xs"
                      onClick={() => onReference(r.id)}
                    >
                      <FileText size={13} />
                      Référence
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
