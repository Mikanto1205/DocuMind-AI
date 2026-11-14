import { useState } from "react";
import { Play, Star, Trash2 } from "lucide-react";
import { TableLimits } from "@/shared/components/TableLimits";
import { useFetch } from "@/shared/hooks/useFetch";
import { api } from "@/shared/api/client";
import type { RefCandidate, RefCase, Run, RunDetail } from "@/features/quality/types";
import { fmtDate, limitRows, typeLabel } from "@/shared/utils";
import { Notice } from "@/features/quality/components/Notice";
import { useAct } from "@/features/quality/hooks/useAct";

const VERDICT: Record<string, [string, string]> = {
  reference: ["Référence", "bg-blue-100 text-blue-700"],
  ok: ["Adoptable", "bg-emerald-100 text-emerald-700"],
  regression: ["Régression : ne pas adopter", "bg-red-100 text-red-700"],
};

export function ReferenceTab({ manage }: { manage: boolean }) {
  const cases = useFetch<{ cases: RefCase[] }>("/quality/reference");
  const cands = useFetch<RefCandidate[]>(manage ? "/quality/reference/candidates" : null);
  const runs = useFetch<Run[]>("/quality/runs", undefined, (r) => r.some((x) => x.status === "running"));
  const [pick, setPick] = useState("");
  const [mode, setMode] = useState("heuristique");
  const [model, setModel] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [rows, setRows] = useState<number | null>(10);
  const visibleRuns = limitRows(runs.data ?? [], rows);
  const detail = useFetch<RunDetail>(open ? `/quality/runs/${open}` : null);
  const [msg, act] = useAct();
  const refresh = async () => {
    await cases.reload();
    if (manage) await cands.reload();
    await runs.reload();
  };

  return (
    <div className="space-y-5">
      <div className="card space-y-3 p-4">
        <h3 className="font-semibold text-slate-900">Jeu de référence ({cases.data?.cases.length ?? 0} documents)</h3>
        <p className="text-xs text-slate-500">
          Documents validés par un humain, gardés comme vérité terrain. Les supprimer du système (droit à l'oubli) les
          retire automatiquement du jeu.
        </p>
        {manage && (
          <div className="flex flex-col gap-2 sm:flex-row">
            <select
              className="input"
              value={pick}
              onChange={(e) => setPick(e.target.value)}
              aria-label="Document à ajouter"
            >
              <option value="">Choisir un document validé…</option>
              {cands.data?.map((c) => (
                <option key={c.id} value={c.id}>
                  {typeLabel(c.doc_type)} · {c.filename}
                </option>
              ))}
            </select>
            <button
              className="btn-primary shrink-0"
              disabled={!pick}
              onClick={() =>
                act(async () => {
                  await api.post("/quality/reference", { document_id: pick });
                  setPick("");
                  await refresh();
                }, "Ajouté au jeu de référence")
              }
            >
              Ajouter
            </button>
          </div>
        )}
        <ul className="divide-y divide-slate-100 text-sm">
          {cases.data?.cases.length === 0 && <li className="py-2 text-slate-500">Aucun cas pour l'instant.</li>}
          {cases.data?.cases.map((c) => (
            <li key={c.id} className="flex items-center justify-between gap-2 py-2">
              <span className="min-w-0 truncate">
                # {typeLabel(c.doc_type)} · {c.name} <span className="text-xs text-slate-400">({c.fields} champs)</span>
              </span>
              {manage && (
                <button
                  className="rounded p-1 hover:bg-slate-100"
                  aria-label="Retirer"
                  onClick={() =>
                    act(async () => {
                      await api.delete(`/quality/reference/${c.id}`);
                      await refresh();
                    }, "Cas retiré")
                  }
                >
                  <Trash2 size={15} />
                </button>
              )}
            </li>
          ))}
        </ul>
      </div>

      <div className="card space-y-3 p-4">
        <h3 className="font-semibold text-slate-900">Évaluations et validation avant adoption</h3>
        <p className="text-xs text-slate-500">
          Mode « heuristique » : instantané, expressions régulières seules. Mode « complet » : interroge Groq et
          consomme son quota. Pour tester un autre modèle, indiquez son nom : le verdict le compare à l'évaluation de
          référence. Mode « apprentissage » : Groq avec les exemples validés jusqu'à maintenant ; sans régression, ces
          exemples passent en production (lancé aussi automatiquement après les corrections).
        </p>
        {manage && (
          <div className="flex flex-col gap-2 sm:flex-row">
            <select className="input sm:!w-52" value={mode} onChange={(e) => setMode(e.target.value)} aria-label="Mode">
              <option value="heuristique">Heuristique (rapide)</option>
              <option value="complet">Complet (avec Groq)</option>
              <option value="apprentissage">Apprentissage (exemples)</option>
            </select>
            <input
              className="input"
              placeholder="Modèle Groq à tester (vide = modèle configuré)"
              value={model}
              disabled={mode !== "complet"}
              onChange={(e) => setModel(e.target.value)}
            />
            <button
              className="btn-primary shrink-0"
              onClick={() =>
                act(async () => {
                  await api.post("/quality/runs", { mode, model: model || null });
                  await runs.reload();
                }, "Évaluation lancée")
              }
            >
              <Play size={16} />
              Lancer
            </button>
          </div>
        )}
        <TableLimits rows={rows} onRows={setRows} shown={visibleRuns.length} total={runs.data?.length} />
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                {["Réf.", "Date d'évaluation", "Avancement", "Précision champs", "Classification", "Verdict", ""].map(
                  (h) => (
                    <th key={h} className="th">
                      {h}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {runs.data?.length === 0 && (
                <tr>
                  <td className="td text-slate-500" colSpan={7}>
                    Aucune évaluation.
                  </td>
                </tr>
              )}
              {visibleRuns.map((r) => {
                const v = r.verdict ? VERDICT[r.verdict] : null;
                return (
                  <tr key={r.id}>
                    <td className="td">
                      {r.baseline && <Star size={13} className="mr-1 inline text-amber-500" aria-label="Référence" />}
                      <span className="text-xs font-medium text-slate-600">
                        Évaluation {visibleRuns.findIndex((run) => run.id === r.id) + 1}
                      </span>
                    </td>
                    <td className="td">
                      <span className="text-sm text-slate-600">{fmtDate(r.started_at)}</span>
                    </td>
                    <td className="td tabular-nums">
                      {r.status === "running" ? (
                        `${r.done}/${r.total}…`
                      ) : r.status === "error" ? (
                        <span className="text-red-600" title={r.error ?? ""}>
                          Erreur
                        </span>
                      ) : (
                        `${r.done}/${r.total}`
                      )}
                    </td>
                    <td className="td tabular-nums">
                      {r.precision ?? "—"}%
                      {r.summary?.delta !== undefined && (
                        <span className={`ml-1 text-xs ${r.summary.delta >= 0 ? "text-emerald-600" : "text-red-600"}`}>
                          ({r.summary.delta >= 0 ? "+" : ""}
                          {r.summary.delta})
                        </span>
                      )}
                    </td>
                    <td className="td tabular-nums">{r.classification_accuracy ?? "—"}%</td>
                    <td className="td">
                      {v && <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${v[1]}`}>{v[0]}</span>}
                      {!!r.summary?.regressions && (
                        <span className="ml-1 text-xs text-red-600">{r.summary.regressions} champ(s) régressé(s)</span>
                      )}
                    </td>
                    <td className="td whitespace-nowrap">
                      <button
                        className="btn-secondary !px-2 !py-1 text-xs"
                        onClick={() => setOpen(open === r.id ? null : r.id)}
                      >
                        Détail
                      </button>{" "}
                      {manage && r.status === "done" && !r.baseline && (
                        <button
                          className="btn-secondary !px-2 !py-1 text-xs"
                          onClick={() =>
                            act(async () => {
                              await api.post(`/quality/runs/${r.id}/baseline`);
                              await runs.reload();
                            }, "Définie comme référence")
                          }
                        >
                          Référence
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {open && detail.data && (
          <div className="animate-fade rounded-lg bg-slate-50 p-3 text-xs">
            <p className="mb-2 font-medium text-slate-700">
              Détails de l'évaluation ({detail.data.mismatches.length} écart(s))
            </p>
            {detail.data.mismatches.length === 0 ? (
              <p className="text-emerald-700">Aucun écart.</p>
            ) : (
              <ul className="max-h-64 space-y-1 overflow-auto">
                {detail.data.mismatches.map((m, i) => (
                  <li key={i} dir="auto">
                    <b>{m.case}</b> · {m.field} : attendu « {m.expected} », obtenu « {m.got ?? "—"} »
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        <Notice msg={msg} />
      </div>
    </div>
  );
}
