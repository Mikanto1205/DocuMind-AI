import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ExternalLink, Info, Loader2, Search, ThumbsDown, ThumbsUp, Minus } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { STATUS_LABELS, typeLabel } from "@/shared/utils";
import type { VectorHit } from "@/features/quality/types";
import { InfoTip } from "@/features/quality/components/integrity/ui";

const EXAMPLES = [
  "Quelles sont les factures impayées ?",
  "Quels contrats arrivent prochainement à expiration ?",
  "Quels bons de livraison concernent cette commande ?",
  "Quelles informations figurent dans les CV traités ?",
  "Quels documents mentionnent une échéance de paiement ?",
];
const RATINGS = [
  ["pertinent", "Pertinent", ThumbsUp],
  ["partiel", "Partiellement", Minus],
  ["non", "Non pertinent", ThumbsDown],
] as const;

/** Test de pertinence : interroge le vrai moteur vectoriel et permet d'évaluer chaque passage retrouvé. */
export function SearchTester({ enabled, disabledReason }: { enabled: boolean; disabledReason: string }) {
  const [query, setQuery] = useState("");
  const [asked, setAsked] = useState("");
  const [hits, setHits] = useState<VectorHit[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [rated, setRated] = useState<Record<string, string>>({});

  const run = async (e?: FormEvent, q = query) => {
    e?.preventDefault();
    if (q.trim().length < 3) return;
    setBusy(true);
    setError("");
    setRated({});
    try {
      setHits((await api.post<VectorHit[]>("/quality/vector/search", { query: q.trim(), k: 8 })).data);
      setAsked(q.trim());
    } catch (x) {
      setError(errMsg(x));
      setHits(null);
    } finally {
      setBusy(false);
    }
  };
  const rate = async (h: VectorHit, rating: string) => {
    const key = `${h.document.id}-${h.chunk_index}`;
    try {
      await api.post("/quality/vector/feedback", {
        query: asked,
        document_id: h.document.id,
        chunk_index: h.chunk_index,
        rating,
      });
      setRated((r) => ({ ...r, [key]: rating }));
    } catch (x) {
      setError(errMsg(x));
    }
  };

  return (
    <section className="card p-5" aria-labelledby="test-title">
      <h3 id="test-title" className="flex items-center gap-2 font-semibold text-slate-900">
        <Search size={18} className="text-blue-600" aria-hidden />
        Tester la recherche
        <InfoTip label="Test de recherche">
          La question est transformée en vecteur, puis comparée aux fragments indexés : les passages les plus proches
          par le sens remontent, avec leur score de similarité (de 0 à 1).
        </InfoTip>
      </h3>
      <p className="text-sm text-slate-600">Posez une question pour vérifier la pertinence des passages retrouvés.</p>
      {!enabled ? (
        <p className="mt-3 flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
          <Info size={16} className="mt-0.5 shrink-0" aria-hidden />
          {disabledReason}
        </p>
      ) : (
        <>
          <form onSubmit={run} className="mt-3 flex flex-col gap-2 sm:flex-row">
            <label className="flex-1">
              <span className="sr-only">Question de test</span>
              <input
                className="input"
                value={query}
                maxLength={300}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Exemple : Quelles sont mes factures impayées ?"
              />
            </label>
            <button className="btn-primary shrink-0" disabled={busy || query.trim().length < 3}>
              {busy ? <Loader2 size={16} className="animate-spin" aria-hidden /> : <Search size={16} aria-hidden />}
              Lancer la recherche
            </button>
          </form>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {EXAMPLES.map((x) => (
              <button
                key={x}
                type="button"
                className="chip"
                onClick={() => {
                  setQuery(x);
                  run(undefined, x);
                }}
                disabled={busy}
              >
                {x}
              </button>
            ))}
          </div>
        </>
      )}
      {error && (
        <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      {hits && (
        <div className="mt-4" aria-live="polite">
          {hits.length === 0 ? (
            <p className="rounded-lg bg-slate-50 px-3 py-4 text-center text-sm text-slate-600">
              Aucun fragment indexé : lancez d'abord une indexation.
            </p>
          ) : (
            <ol className="space-y-2">
              {hits.map((h, i) => {
                const key = `${h.document.id}-${h.chunk_index}`;
                return (
                  <li
                    key={key}
                    className={`rounded-xl border p-3 ${h.above_threshold ? "border-slate-200" : "border-dashed border-slate-300 bg-slate-50/60"}`}
                  >
                    <div className="flex items-start gap-3 text-sm">
                      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2 gap-y-1">
                        <span className="font-semibold text-slate-500">#{i + 1}</span>
                        <Link
                          to={`/documents/${h.document.id}`}
                          className="inline-flex items-center gap-1 font-medium text-blue-700 hover:underline"
                        >
                          {h.document.filename}
                          <ExternalLink size={12} aria-hidden />
                        </Link>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
                          {typeLabel(h.document.doc_type, h.document.doc_type_label)}
                        </span>
                        <span className="text-xs text-slate-600">
                          {STATUS_LABELS[h.document.status] ?? h.document.status}
                        </span>
                        <span className="text-xs text-slate-600">
                          · {h.kind === "fiche" ? "fiche du document" : `passage ${h.chunk_index}`} · page non
                          disponible
                        </span>
                      </div>
                      <span
                        className="shrink-0 text-right tabular-nums text-sm font-semibold text-slate-800"
                        title="Similarité cosinus (0 à 1)"
                      >
                        {h.score.toLocaleString("fr-FR", { maximumFractionDigits: 3 })}
                        {!h.above_threshold && (
                          <span className="block text-xs font-normal text-slate-600">sous le seuil de l'assistant</span>
                        )}
                      </span>
                    </div>
                    <p className="mt-1.5 line-clamp-3 text-sm text-slate-700" dir="auto">
                      {h.excerpt}
                    </p>
                    <div
                      className="mt-2 flex flex-wrap items-center gap-1.5"
                      role="group"
                      aria-label={`Évaluer le résultat ${i + 1}`}
                    >
                      {RATINGS.map(([k, label, Icon]) => (
                        <button
                          key={k}
                          type="button"
                          onClick={() => rate(h, k)}
                          aria-pressed={rated[key] === k}
                          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs ring-1 transition ${rated[key] === k ? "bg-blue-600 text-white ring-blue-600" : "text-slate-700 ring-slate-200 hover:bg-slate-50"}`}
                        >
                          <Icon size={12} aria-hidden />
                          {label}
                        </button>
                      ))}
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      )}
    </section>
  );
}
