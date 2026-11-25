import { useMemo, useState } from "react";
import { Loader2, RefreshCw } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import { typeLabel } from "@/shared/utils";
import type { SyncReport, VectorDoc } from "@/features/quality/types";

type Scope = "a_faire" | "tout" | "selection";
type Row = VectorDoc & { etat: "à jour" | "manquant" | "périmé" };

/** Lancement d'une indexation : documents à faire, tout l'index, ou une sélection. L'index existant reste en place
 * pendant le traitement ; chaque document n'est remplacé qu'une fois ses nouveaux vecteurs obtenus. */
export function ReindexDialog({ onStarted, onClose }: { onStarted: (message: string) => void; onClose: () => void }) {
  const [scope, setScope] = useState<Scope>("a_faire");
  const [report, setReport] = useState<SyncReport | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const rows: Row[] = useMemo(
    () =>
      report
        ? [
            ...report.missing.map((d) => ({ ...d, etat: "manquant" as const })),
            ...report.outdated.map((d) => ({ ...d, etat: "périmé" as const })),
            ...report.current.map((d) => ({ ...d, etat: "à jour" as const })),
          ]
        : [],
    [report],
  );
  const shown = rows.filter((r) => r.filename.toLowerCase().includes(filter.trim().toLowerCase()));

  const pickSelection = async () => {
    setScope("selection");
    if (report) return;
    setBusy(true);
    try {
      setReport((await api.post<SyncReport>("/quality/vector/sync")).data);
    } catch (x) {
      setError(errMsg(x));
    } finally {
      setBusy(false);
    }
  };
  const toggle = (id: string) =>
    setSelected((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  const start = async () => {
    setBusy(true);
    setError("");
    try {
      const r = await api.post<{ total: number }>("/quality/vector/reindex", {
        scope,
        document_ids: scope === "selection" ? [...selected] : null,
      });
      onStarted(
        r.data.total === 0
          ? "Aucun document à indexer : l'index est déjà à jour."
          : `Indexation lancée pour ${r.data.total} document${r.data.total > 1 ? "s" : ""}.`,
      );
    } catch (x) {
      setError(errMsg(x));
    } finally {
      setBusy(false);
    }
  };

  const options: [Scope, string, string][] = [
    [
      "a_faire",
      "Documents nouveaux ou modifiés",
      "Recommandé : n'envoie au fournisseur que ce qui manque ou a changé.",
    ],
    ["tout", "Tous les documents", "Recalcule l'index entier (plus long, consomme davantage d'appels au fournisseur)."],
    ["selection", "Une sélection de documents", "Choisissez précisément les documents à réindexer."],
  ];

  return (
    <Dialog title="Réindexer les documents" onClose={onClose} width="max-w-xl">
      <fieldset className="space-y-2">
        <legend className="mb-1 text-sm font-medium text-slate-700">Portée de l'indexation</legend>
        {options.map(([id, label, help]) => (
          <label
            key={id}
            className={`flex cursor-pointer gap-3 rounded-xl border p-3 text-sm ${scope === id ? "border-blue-500 bg-blue-50/60" : "border-slate-200 hover:bg-slate-50"}`}
          >
            <input
              type="radio"
              name="scope"
              className="mt-1"
              checked={scope === id}
              onChange={() => (id === "selection" ? pickSelection() : setScope(id))}
            />
            <span>
              <span className="block font-medium text-slate-900">{label}</span>
              <span className="text-slate-600">{help}</span>
            </span>
          </label>
        ))}
      </fieldset>

      {scope === "selection" && report && (
        <div className="mt-3">
          <div className="flex items-center gap-2">
            <label className="flex-1">
              <span className="sr-only">Filtrer les documents</span>
              <input
                className="input"
                placeholder="Filtrer par nom…"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              />
            </label>
            <span className="text-sm text-slate-600" aria-live="polite">
              {selected.size} sélectionné{selected.size > 1 ? "s" : ""}
            </span>
          </div>
          <ul className="mt-2 max-h-64 divide-y divide-slate-100 overflow-y-auto rounded-xl border border-slate-200">
            {shown.length === 0 && <li className="p-3 text-sm text-slate-600">Aucun document indexable.</li>}
            {shown.map((d) => (
              <li key={d.id}>
                <label className="flex cursor-pointer items-center gap-3 px-3 py-2 text-sm hover:bg-slate-50">
                  <input type="checkbox" checked={selected.has(d.id)} onChange={() => toggle(d.id)} />
                  <span className="min-w-0 flex-1 truncate text-slate-800" title={d.filename}>
                    {d.filename}
                  </span>
                  <span className="hidden text-xs text-slate-600 sm:inline">
                    {typeLabel(d.doc_type, d.doc_type_label)}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-xs ${d.etat === "à jour" ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-900"}`}
                  >
                    {d.etat}
                  </span>
                </label>
              </li>
            ))}
          </ul>
          {report.excluded.length > 0 && (
            <p className="mt-2 text-xs text-slate-600">
              {report.excluded.length} document(s) exclu(s) ne sont pas proposés (gardés en local : non envoyés au
              fournisseur externe).
            </p>
          )}
        </div>
      )}

      <p className="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
        L'index actuel reste utilisable pendant le traitement : chaque document n'est remplacé qu'après réception de ses
        nouveaux vecteurs. Un document en échec conserve son ancien index.
      </p>
      {error && (
        <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      <div className="mt-4 flex justify-end gap-2 border-t border-slate-100 pt-4">
        <button type="button" className="btn-secondary" onClick={onClose}>
          Annuler
        </button>
        <button
          type="button"
          className="btn-primary"
          onClick={start}
          disabled={busy || (scope === "selection" && selected.size === 0)}
        >
          {busy ? <Loader2 size={16} className="animate-spin" aria-hidden /> : <RefreshCw size={16} aria-hidden />}
          Lancer l'indexation
        </button>
      </div>
    </Dialog>
  );
}
