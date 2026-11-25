import { useState } from "react";
import { CheckCircle2, Star, XCircle } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import { humanize, typeLabel } from "@/shared/utils";
import type { EvalRun, EvalRunDetail } from "@/features/quality/types";
import { ComparisonDetail } from "@/features/quality/components/evaluation/ComparisonDetail";
import { fmtDateTime, pct } from "@/features/quality/components/evaluation/format";

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-200 p-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-1 text-lg font-bold tabular-nums text-slate-900">{value}</p>
    </div>
  );
}

const describe = (r: EvalRun) => `${r.mode_label}${r.model ? ` · ${r.model}` : ""} · ${fmtDateTime(r.started_at)}`;

/** Résultats complets d'une évaluation : métriques, documents traités, champs justes et faux, erreurs,
 * régressions par rapport à son évaluation de référence. */
export function RunDetailDialog({ runId, onClose }: { runId: string; onClose: () => void }) {
  const { data: d, error } = useFetch<EvalRunDetail>(`/quality/runs/${runId}`);
  return (
    <Dialog title={d ? `Évaluation · ${describe(d)}` : "Évaluation"} onClose={onClose} width="max-w-4xl">
      {error && <p className="text-sm text-red-600">{error}</p>}
      {!d && !error && <div className="shimmer h-64 rounded-xl" />}
      {d && (
        <div className="max-h-[70vh] space-y-4 overflow-y-auto pr-1">
          <div className="grid gap-3 sm:grid-cols-4">
            <Metric label="Documents traités" value={`${d.done} / ${d.total}`} />
            <Metric label="Précision des champs" value={pct(d.precision)} />
            <Metric label="Classification" value={pct(d.classification_accuracy)} />
            <Metric label="Champs justes" value={`${d.fields_ok} / ${d.fields_total}`} />
          </div>
          {d.error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">Erreur : {d.error}</p>}
          {d.decision && (
            <p
              className={`rounded-lg px-3 py-2 text-sm ${d.decision === "adoptee" ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-700"}`}
            >
              {d.decision === "adoptee" ? "Configuration adoptée" : "Configuration refusée"}
              {d.decided_by && ` par ${d.decided_by}`} le {fmtDateTime(d.decided_at)}
              {d.decision_note && ` — « ${d.decision_note} »`}
            </p>
          )}

          <section className="rounded-xl border border-slate-200 p-4">
            <h4 className="mb-2 text-sm font-semibold text-slate-800">Documents traités ({d.cases.length})</h4>
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-slate-500">
                <tr>
                  <th className="py-1">Document</th>
                  <th>Type attendu</th>
                  <th>Type détecté</th>
                  <th>Champs justes</th>
                  <th>Erreur</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {d.cases.map((c, i) => (
                  <tr key={i}>
                    <td className="py-1.5" dir="auto">
                      {c.name}
                    </td>
                    <td>{typeLabel(c.doc_type)}</td>
                    <td className={c.classification_ok ? "text-slate-700" : "text-red-600"}>
                      {c.predicted_type ? typeLabel(c.predicted_type) : "—"}
                    </td>
                    <td className="tabular-nums">
                      {c.fields_ok} / {c.fields_total}
                    </td>
                    <td className="text-xs text-red-600">{c.error ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="rounded-xl border border-slate-200 p-4">
            <h4 className="mb-2 text-sm font-semibold text-slate-800">Champs incorrects ({d.mismatches.length})</h4>
            {d.mismatches.length === 0 ? (
              <p className="text-sm text-emerald-700">Aucun écart avec le jeu de référence.</p>
            ) : (
              <ul className="max-h-56 space-y-1 overflow-y-auto text-xs">
                {d.mismatches.map((m, i) => (
                  <li key={i} className="rounded-md bg-slate-50 px-2 py-1.5" dir="auto">
                    <b>{m.case}</b> · {humanize(m.field)} : attendu « {m.expected} », obtenu « {m.got ?? "—"} »
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section>
            <h4 className="mb-2 text-sm font-semibold text-slate-800">
              Comparaison avec l'évaluation de référence
              {d.reference && <span className="font-normal text-slate-500"> · {describe(d.reference)}</span>}
            </h4>
            {d.comparison ? (
              <ComparisonDetail c={d.comparison} labels={["Référence", "Cette évaluation"]} />
            ) : (
              <p className="text-sm text-slate-500">
                Aucune évaluation de référence enregistrée pour cette évaluation (première évaluation, ou évaluation
                heuristique définie elle-même comme référence).
              </p>
            )}
          </section>
        </div>
      )}
    </Dialog>
  );
}

/** Évaluation de référence utilisée par le verdict d'une évaluation (≠ document du jeu de référence). */
export function ReferenceDialog({
  runId,
  manage,
  onChanged,
  onClose,
}: {
  runId: string;
  manage: boolean;
  onChanged: () => void;
  onClose: () => void;
}) {
  const { data: d, error } = useFetch<EvalRunDetail>(`/quality/runs/${runId}`);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const makeReference = async () => {
    setBusy(true);
    try {
      await api.post(`/quality/runs/${runId}/baseline`);
      setMsg("Cette évaluation est désormais l'évaluation de référence des prochains verdicts.");
      onChanged();
    } catch (e) {
      setMsg(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog title="Évaluation de référence" onClose={onClose} width="max-w-xl">
      {error && <p className="text-sm text-red-600">{error}</p>}
      {!d && !error && <div className="shimmer h-32 rounded-xl" />}
      {d && (
        <div className="space-y-4 text-sm">
          <p className="rounded-lg bg-blue-50 px-3 py-2 text-blue-900">
            Une <b>évaluation de référence</b> est une évaluation déjà terminée qui sert d'étalon : chaque nouvelle
            évaluation est comparée à elle, champ par champ, sur les mêmes documents. Ce n'est pas un document du jeu de
            référence (la vérité terrain).
          </p>
          {d.baseline ? (
            <p className="flex items-center gap-2 text-slate-700">
              <Star size={15} className="fill-amber-400 text-amber-500" />
              Cette évaluation est l'évaluation de référence actuelle.
            </p>
          ) : d.reference ? (
            <div className="rounded-xl border border-slate-200 p-3">
              <p className="text-xs text-slate-500">Comparée à</p>
              <p className="font-medium text-slate-900">{describe(d.reference)}</p>
              <p className="text-xs text-slate-500">
                Précision {pct(d.reference.precision)} · classification {pct(d.reference.classification_accuracy)}
                {d.reference.baseline ? " · référence actuelle" : " · référence au moment de l'évaluation"}
              </p>
              {d.comparison && <p className="mt-2 text-slate-700">{d.comparison.message}</p>}
            </div>
          ) : (
            <p className="text-slate-500">
              Aucune référence enregistrée pour cette évaluation : elle était la première, ou elle est devenue la
              référence elle-même.
            </p>
          )}
          {manage && d.status === "done" && !d.baseline && (
            <button type="button" className="btn-secondary" disabled={busy} onClick={makeReference}>
              <Star size={15} />
              Définir cette évaluation comme référence
            </button>
          )}
          {msg && (
            <p className="flex items-center gap-1.5 text-xs text-slate-600">
              {msg.startsWith("Cette") ? (
                <CheckCircle2 size={13} className="text-emerald-600" />
              ) : (
                <XCircle size={13} className="text-red-600" />
              )}
              {msg}
            </p>
          )}
        </div>
      )}
    </Dialog>
  );
}
