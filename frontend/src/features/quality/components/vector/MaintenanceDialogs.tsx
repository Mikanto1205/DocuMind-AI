import { useEffect, useState, type ReactNode } from "react";
import { Loader2, Trash2 } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { ConfirmDialog, Dialog } from "@/shared/components/Dialog";
import { STATUS_LABELS, typeLabel } from "@/shared/utils";
import type { CleanPreview, SyncReport, VectorDoc, VectorStatus } from "@/features/quality/types";
import { StatusPill } from "@/features/quality/components/integrity/ui";
import { fmtTs } from "@/features/quality/components/integrity/format";
import { providerText } from "@/features/quality/components/vector/provider";

const n = (x: number) => x.toLocaleString("fr-FR");

function DocList({ title, docs, tone, empty }: { title: string; docs: VectorDoc[]; tone: string; empty: string }) {
  return (
    <details className="rounded-xl border border-slate-200" open={docs.length > 0 && docs.length <= 6}>
      <summary className="flex cursor-pointer items-center justify-between gap-2 px-3 py-2 text-sm font-medium text-slate-800">
        {title}
        <span className={`rounded-full px-2 py-0.5 text-xs ${tone}`}>{docs.length}</span>
      </summary>
      <ul className="max-h-48 divide-y divide-slate-100 overflow-y-auto border-t border-slate-100 text-sm">
        {docs.length === 0 && <li className="px-3 py-2 text-slate-600">{empty}</li>}
        {docs.map((d) => (
          <li key={d.id} className="flex flex-wrap items-center gap-x-3 px-3 py-1.5">
            <span className="min-w-0 flex-1 truncate text-slate-800" title={d.filename}>
              {d.filename}
            </span>
            <span className="text-xs text-slate-600">{d.reason ?? typeLabel(d.doc_type, d.doc_type_label)}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}

/** Résultat de « Synchroniser » : comparaison documents ↔ index, sans rien modifier. */
export function SyncDialog({
  report,
  onReindex,
  onClose,
}: {
  report: SyncReport;
  onReindex: () => void;
  onClose: () => void;
}) {
  const todo = report.missing.length + report.outdated.length;
  return (
    <Dialog title="Synchronisation de l'index" onClose={onClose} width="max-w-2xl">
      <p className="text-sm text-slate-600">
        Vérifié le {fmtTs(report.checked_at)} · modèle <span className="font-mono">{report.model ?? "—"}</span>. Cette
        vérification ne modifie ni l'index ni les documents.
      </p>
      <dl className="my-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {(
          [
            ["À jour", report.up_to_date],
            ["Manquants", report.missing.length],
            ["Périmés", report.outdated.length],
            ["Exclus", report.excluded.length],
          ] as const
        ).map(([k, v]) => (
          <div key={k} className="rounded-xl bg-slate-50 p-3">
            <dt className="text-xs text-slate-600">{k}</dt>
            <dd className="text-xl font-semibold tabular-nums text-slate-900">{n(v)}</dd>
          </div>
        ))}
      </dl>
      <div className="space-y-2">
        <DocList
          title="Documents manquants dans l'index"
          docs={report.missing}
          tone="bg-amber-50 text-amber-900"
          empty="Aucun."
        />
        <DocList
          title="Documents modifiés depuis leur indexation"
          docs={report.outdated}
          tone="bg-amber-50 text-amber-900"
          empty="Aucun."
        />
        <DocList
          title="Documents exclus (gardés en local)"
          docs={report.excluded}
          tone="bg-slate-100 text-slate-700"
          empty="Aucun."
        />
      </div>
      {(report.orphans.length > 0 || report.other_models.length > 0 || report.legacy > 0) && (
        <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Entrées obsolètes détectées : {report.orphans.length} document(s) retiré(s) encore indexé(s),{" "}
          {report.other_models.reduce((s, m) => s + m.chunks, 0)} fragment(s) d'un ancien modèle, {report.legacy}{" "}
          ancien(s) vecteur(s). Un administrateur peut les retirer avec « Nettoyer l'index ».
        </p>
      )}
      <div className="mt-4 flex justify-end gap-2 border-t border-slate-100 pt-4">
        <button type="button" className="btn-secondary" onClick={onClose}>
          Fermer
        </button>
        {todo > 0 && (
          <button type="button" className="btn-primary" onClick={onReindex}>
            {todo > 1 ? `Indexer les ${todo} documents à mettre à jour` : "Indexer le document à mettre à jour"}
          </button>
        )}
      </div>
    </Dialog>
  );
}

/** Nettoyage : aperçu de ce qui sera retiré, choix explicite, puis confirmation. Ne touche jamais aux documents. */
export function CleanDialog({ onDone, onClose }: { onDone: (message: string) => void; onClose: () => void }) {
  const [preview, setPreview] = useState<CleanPreview | null>(null);
  const [error, setError] = useState("");
  const [pick, setPick] = useState({ orphans: true, other_models: true, legacy: true });
  const [confirm, setConfirm] = useState(false);

  useEffect(() => {
    api
      .get<CleanPreview>("/quality/vector/clean")
      .then((r) => setPreview(r.data))
      .catch((x) => setError(errMsg(x)));
  }, []);

  const otherChunks = preview?.other_models.reduce((s, m) => s + m.chunks, 0) ?? 0;
  const orphanChunks = preview?.orphans.reduce((s, o) => s + o.chunks, 0) ?? 0;
  const items: [keyof typeof pick, string, number, ReactNode][] = preview
    ? [
        [
          "orphans",
          "Fragments de documents retirés",
          orphanChunks,
          preview.orphans.map((o) => `${o.filename} (${STATUS_LABELS[o.status] ?? o.status})`).join(", ") ||
            "Documents supprimés, rejetés ou désormais exclus.",
        ],
        [
          "other_models",
          "Fragments d'anciens modèles",
          otherChunks,
          preview.other_models
            .map((m) => `${m.model} : ${n(m.chunks)} fragments, ${m.documents} documents`)
            .join(" · ") || "Index construits avec un modèle qui n'est plus utilisé.",
        ],
        [
          "legacy",
          "Anciens vecteurs (avant la version actuelle)",
          preview.legacy,
          "Un vecteur par document, de l'ancien moteur.",
        ],
      ]
    : [];
  const total = items.reduce((s, [k, , c]) => s + (pick[k] ? c : 0), 0);

  const run = async () => {
    const r = await api.post<Record<string, number>>("/quality/vector/clean", pick);
    const removed = Object.values(r.data).reduce((s, v) => s + v, 0);
    onDone(`Nettoyage terminé : ${n(removed)} entrée(s) d'index retirée(s). Aucun document n'a été supprimé.`);
  };

  if (confirm) {
    return (
      <ConfirmDialog
        title="Confirmer le nettoyage"
        message={
          <>
            {n(total)} entrée(s) d'index seront définitivement retirées. Les documents originaux, leurs champs et leurs
            validations ne sont pas concernés.
          </>
        }
        confirmLabel="Nettoyer l'index"
        onConfirm={run}
        onClose={onClose}
      />
    );
  }
  return (
    <Dialog title="Nettoyer l'index" onClose={onClose} width="max-w-xl">
      {!preview && !error && <Loader2 className="mx-auto animate-spin text-slate-500" aria-label="Chargement" />}
      {error && (
        <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      {preview && (
        <>
          <p className="text-sm text-slate-600">
            Seules les entrées vectorielles obsolètes sont concernées. Les documents originaux ne sont jamais supprimés.
          </p>
          {preview.total_rows === 0 ? (
            <p className="mt-4 rounded-lg bg-emerald-50 px-3 py-3 text-sm text-emerald-800">
              Rien à nettoyer : l'index est propre.
            </p>
          ) : (
            <fieldset className="mt-3 space-y-2">
              <legend className="sr-only">Éléments à retirer</legend>
              {items.map(([k, label, count, detail]) => (
                <label
                  key={k}
                  className={`flex gap-3 rounded-xl border p-3 text-sm ${count ? "cursor-pointer border-slate-200" : "border-slate-100 opacity-60"}`}
                >
                  <input
                    type="checkbox"
                    className="mt-1"
                    disabled={!count}
                    checked={!!count && pick[k]}
                    onChange={(e) => setPick((p) => ({ ...p, [k]: e.target.checked }))}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="flex justify-between gap-2 font-medium text-slate-900">
                      {label}
                      <span className="tabular-nums">{n(count)}</span>
                    </span>
                    <span className="block break-words text-xs text-slate-600">{detail}</span>
                  </span>
                </label>
              ))}
            </fieldset>
          )}
        </>
      )}
      <div className="mt-4 flex justify-end gap-2 border-t border-slate-100 pt-4">
        <button type="button" className="btn-secondary" onClick={onClose}>
          Annuler
        </button>
        {preview && preview.total_rows > 0 && (
          <button type="button" className="btn-danger" disabled={total === 0} onClick={() => setConfirm(true)}>
            <Trash2 size={16} aria-hidden />
            Retirer {n(total)} entrée{total > 1 ? "s" : ""}
          </button>
        )}
      </div>
    </Dialog>
  );
}

const RUN_KIND: Record<string, string> = {
  indexation: "Indexation",
  synchronisation: "Synchronisation",
  nettoyage: "Nettoyage",
};

/** Détails techniques pour l'administration : configuration, couverture par type, historique, échecs. */
export function DetailsDialog({ data, onClose }: { data: VectorStatus; onClose: () => void }) {
  const c = data.config;
  return (
    <Dialog title="Détails de l'index vectoriel" onClose={onClose} width="max-w-3xl">
      <div className="space-y-5 text-sm">
        <section>
          <h4 className="mb-2 font-semibold text-slate-900">Configuration</h4>
          <dl className="grid grid-cols-1 gap-x-6 gap-y-1.5 sm:grid-cols-2">
            {(
              [
                ["Fournisseur", c ? providerText(c) : "—"],
                ["Modèle", c?.model ?? "—"],
                ["Dimension des vecteurs", c?.dimension ?? "non testée"],
                [
                  "Origine",
                  c ? (c.source === "organisation" ? "Paramètres de l'organisation" : "Configuration du serveur") : "—",
                ],
                ["Clé API", c?.has_api_key ? "enregistrée (chiffrée)" : "aucune"],
                [
                  "Dernier test",
                  c?.last_test_at ? `${fmtTs(c.last_test_at)} · ${c.last_test_ok ? "réussi" : "échec"}` : "—",
                ],
                ["Dernière indexation", fmtTs(data.last_indexed_at)],
                ["Dernière synchronisation", fmtTs(data.last_sync_at)],
              ] as const
            ).map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3 border-b border-slate-100 py-1">
                <dt className="text-slate-600">{k}</dt>
                <dd className="text-right font-medium text-slate-900">{v}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section>
          <h4 className="mb-2 font-semibold text-slate-900">Couverture par type de document</h4>
          {data.by_type.length === 0 ? (
            <p className="text-slate-600">Aucun document éligible.</p>
          ) : (
            <table className="w-full text-left">
              <thead className="text-xs text-slate-600">
                <tr>
                  <th className="py-1 font-medium">Type</th>
                  <th className="py-1 text-right font-medium">Indexés / éligibles</th>
                  <th className="w-1/3 py-1 font-medium">
                    <span className="sr-only">Couverture</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.by_type.map((t) => {
                  const pct = t.eligible ? Math.round((100 * t.indexed) / t.eligible) : 0;
                  return (
                    <tr key={t.doc_type} className="border-t border-slate-100">
                      <td className="py-1.5">{typeLabel(t.doc_type)}</td>
                      <td className="py-1.5 text-right tabular-nums">
                        {t.indexed} / {t.eligible}
                      </td>
                      <td className="py-1.5 pl-3">
                        <div className="h-2 rounded-full bg-slate-100" role="img" aria-label={`${pct} % indexés`}>
                          <div className="h-2 rounded-full bg-blue-600" style={{ width: `${pct}%` }} />
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </section>

        <section>
          <h4 className="mb-2 font-semibold text-slate-900">Historique des opérations</h4>
          {data.runs.length === 0 ? (
            <p className="text-slate-600">Aucune opération pour le moment.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[520px] text-left">
                <thead className="text-xs text-slate-600">
                  <tr>
                    <th className="py-1 font-medium">Opération</th>
                    <th className="py-1 font-medium">Début</th>
                    <th className="py-1 font-medium">Résultat</th>
                    <th className="py-1 font-medium">Statut</th>
                  </tr>
                </thead>
                <tbody>
                  {data.runs.map((r) => (
                    <tr key={r.id} className="border-t border-slate-100">
                      <td className="py-1.5">
                        {RUN_KIND[r.kind] ?? r.kind}
                        {r.model && <span className="block font-mono text-xs text-slate-600">{r.model}</span>}
                      </td>
                      <td className="py-1.5 text-slate-700">{fmtTs(r.started_at)}</td>
                      <td className="py-1.5 tabular-nums text-slate-700">
                        {r.kind === "indexation"
                          ? `${r.ok}/${r.total} documents · ${n(r.chunks)} fragments${r.failed ? ` · ${r.failed} échec(s)` : ""}`
                          : r.kind === "nettoyage"
                            ? `${n(r.total)} entrée(s) retirée(s)`
                            : `${r.ok}/${r.total} à jour`}
                      </td>
                      <td className="py-1.5">
                        {r.status === "running" ? (
                          <StatusPill tone="neutral">En cours</StatusPill>
                        ) : r.status === "error" || r.failed ? (
                          <StatusPill tone={r.status === "error" ? "error" : "warn"}>
                            {r.status === "error"
                              ? "Erreur"
                              : r.kind === "synchronisation"
                                ? "Écarts détectés"
                                : "Partiel"}
                          </StatusPill>
                        ) : (
                          <StatusPill tone="ok">Terminé</StatusPill>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {data.failed_documents.length > 0 && (
          <section>
            <h4 className="mb-2 font-semibold text-slate-900">Documents en échec (dernière indexation)</h4>
            <ul className="space-y-1">
              {data.failed_documents.map((f, i) => (
                <li key={i} className="rounded-lg bg-red-50 px-3 py-1.5 text-red-900">
                  <span className="font-medium">{f.filename ?? "Document"}</span> : {f.error}
                </li>
              ))}
            </ul>
          </section>
        )}

        <section>
          <h4 className="mb-2 font-semibold text-slate-900">Évaluations des résultats de recherche</h4>
          <p className="text-slate-700">
            {data.feedback.pertinent} pertinent(s) · {data.feedback.partiel} partiellement · {data.feedback.non} non
            pertinent(s)
          </p>
        </section>
      </div>
    </Dialog>
  );
}
