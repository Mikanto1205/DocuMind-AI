import { useState } from "react";
import { ChevronDown, Lightbulb, Sparkles, Wand2 } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import type { Suggestion } from "@/features/insights/types";
import { humanize, typeLabel } from "@/shared/utils";

const OPERATORS: Record<string, string> = {
  required: "doit être renseigné",
  regex: "doit respecter le format",
  lte: "doit être inférieur ou égal à",
};

/** Règles proposées par le moteur d'apprentissage : accepter crée la règle, refuser la retire des suggestions. */
export function SuggestedRules({
  suggestions,
  canDecide,
  onDecided,
}: {
  suggestions: Suggestion[];
  canDecide: boolean;
  onDecided: (message: string) => void;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");

  const decide = async (s: Suggestion, accept: boolean) => {
    let reason: string | null = null;
    if (!accept) {
      reason = window.prompt(`Refuser « ${s.name} » ? Motif (facultatif) :`, "");
      if (reason === null) return;
    }
    setBusy(s.key);
    setError("");
    try {
      await api.post(`/insights/learning/suggestions/${accept ? "accept" : "refuse"}`, {
        key: s.key,
        reason: reason || null,
      });
      onDecided(accept ? `Règle « ${s.name} » activée` : `Suggestion « ${s.name} » refusée`);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5">
      {/* En-tête */}
      <h3 className="mb-4 flex items-center gap-2 font-semibold text-slate-900 text-lg">
        <Wand2 size={18} className="text-violet-600" />
        Règles suggérées
        {suggestions.length > 0 && <span className="text-sm font-normal text-slate-400">({suggestions.length})</span>}
      </h3>

      {/* Erreur */}
      {error && <p className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>}

      {/* Liste vide */}
      {suggestions.length === 0 ? (
        <div className="flex flex-col items-center py-8 text-center">
          <Sparkles size={22} className="mb-2 text-violet-400" />
          <p className="text-sm font-medium text-slate-700">Aucune règle à proposer pour l'instant</p>
          <p className="mt-1 max-w-xs text-xs text-slate-500">
            Une règle est proposée quand au moins 3 documents validés montrent la même correction ou le même format.
          </p>
        </div>
      ) : (
        <ul className="space-y-3">
          {suggestions.map((s) => (
            <li key={s.key} className="rounded-lg border border-slate-200 p-3">
              <div className="flex flex-wrap items-start gap-3">
                <span className="shrink-0 rounded-full bg-amber-50 p-2 text-amber-600">
                  <Lightbulb size={16} />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-slate-900">{s.name}</p>
                  <p className="text-xs text-slate-500">
                    {typeLabel(s.doc_type)} · {s.occurrences} document(s) concerné(s) · en attente de décision
                  </p>
                </div>
                {canDecide && (
                  <div className="flex shrink-0 gap-2">
                    <button
                      className="btn-primary !px-3 !py-1.5 text-xs"
                      disabled={busy === s.key}
                      onClick={() => decide(s, true)}
                    >
                      Accepter
                    </button>
                    <button
                      className="btn-secondary !px-3 !py-1.5 text-xs"
                      disabled={busy === s.key}
                      onClick={() => decide(s, false)}
                    >
                      Refuser
                    </button>
                  </div>
                )}
              </div>
              <button
                type="button"
                className="mt-2 inline-flex items-center gap-1 text-xs text-blue-600 hover:underline"
                aria-expanded={open === s.key}
                onClick={() => setOpen(open === s.key ? null : s.key)}
              >
                Détails
                <ChevronDown size={13} className={`transition-transform ${open === s.key ? "rotate-180" : ""}`} />
              </button>
              {open === s.key && (
                <dl className="mt-2 grid gap-x-3 gap-y-1 rounded-lg bg-slate-50 p-3 text-xs sm:grid-cols-[auto_1fr]">
                  <dt className="text-slate-500">Justification</dt>
                  <dd className="text-slate-800">{s.reason}</dd>
                  <dt className="text-slate-500">Règle</dt>
                  <dd className="break-words text-slate-800">
                    {humanize(s.field)} {OPERATORS[s.operator] ?? s.operator}
                    {s.value ? ` ${s.value}` : ""}
                  </dd>
                  <dt className="text-slate-500">Gravité si non respectée</dt>
                  <dd className="text-slate-800">{s.severity}</dd>
                </dl>
              )}
            </li>
          ))}
        </ul>
      )}

      {!canDecide && suggestions.length > 0 && (
        <p className="mt-3 text-xs text-slate-400">Seul un administrateur peut accepter ou refuser une règle.</p>
      )}
    </div>
  );
}
