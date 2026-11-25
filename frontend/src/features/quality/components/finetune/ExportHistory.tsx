import { useEffect, useState } from "react";
import { Download, Eye, History } from "lucide-react";
import { api, downloadBlob, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import { fmtSize, typeLabel } from "@/shared/utils";
import type { FtExport } from "@/features/quality/types";
import { Hash, Pager, StatusPill } from "@/features/quality/components/integrity/ui";
import { fmtTs } from "@/features/quality/components/integrity/format";

const SIZE = 5;
const yes = (b: boolean) => (b ? "oui" : "non");

/** Historique des exports : date, auteur, critères, format, résultat ; détail, provenance et téléchargement. */
export function ExportHistory({ refreshKey }: { refreshKey: number }) {
  const { data, error, reload } = useFetch<FtExport[]>("/quality/finetune/exports");
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<FtExport | null>(null);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    if (refreshKey) reload();
  }, [refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const download = async (e: FtExport) => {
    setMsg("");
    try {
      await downloadBlob(`/quality/finetune/exports/${e.id}/download`, e.filename ?? "export.jsonl");
      reload();
    } catch (x) {
      setMsg(errMsg(x));
    }
  };
  const open = async (e: FtExport) => {
    try {
      setDetail((await api.get<FtExport>(`/quality/finetune/exports/${e.id}`)).data);
    } catch (x) {
      setMsg(errMsg(x));
    }
  };
  const rows = data ?? [];
  const shown = rows.slice((page - 1) * SIZE, page * SIZE);

  return (
    <section className="card overflow-hidden" aria-labelledby="ft-history">
      <div className="p-5 pb-3">
        <h3 id="ft-history" className="flex items-center gap-2 font-semibold text-slate-900">
          <History size={18} className="text-blue-600" aria-hidden />
          Historique des exports
        </h3>
      </div>
      {error && (
        <p role="alert" className="mx-5 mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      {msg && (
        <p role="alert" className="mx-5 mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
          {msg}
        </p>
      )}
      {!data ? (
        <div className="shimmer mx-5 mb-5 h-24 rounded-xl" aria-label="Chargement" />
      ) : rows.length === 0 ? (
        <p className="mx-5 mb-5 rounded-xl bg-slate-50 px-4 py-5 text-center text-sm text-slate-600">
          Aucun export pour le moment.
        </p>
      ) : (
        <div className="overflow-x-auto px-5">
          <table className="w-full min-w-[720px] text-left text-sm">
            <caption className="sr-only">Exports de fine-tuning réalisés</caption>
            <thead className="bg-slate-50 text-xs text-slate-600">
              <tr>
                <th scope="col" className="rounded-l-lg px-3 py-2 font-semibold">
                  Date
                </th>
                <th scope="col" className="px-3 py-2 font-semibold">
                  Auteur
                </th>
                <th scope="col" className="px-3 py-2 font-semibold">
                  Format · plateforme
                </th>
                <th scope="col" className="px-3 py-2 text-right font-semibold">
                  Exemples
                </th>
                <th scope="col" className="px-3 py-2 font-semibold">
                  Résultat
                </th>
                <th scope="col" className="rounded-r-lg px-3 py-2 text-right font-semibold">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {shown.map((e) => (
                <tr key={e.id} className="border-b border-slate-100 align-top last:border-0">
                  <td className="whitespace-nowrap px-3 py-2.5 text-slate-700">{fmtTs(e.created_at)}</td>
                  <td className="px-3 py-2.5 text-slate-700">{e.created_by ?? "—"}</td>
                  <td className="px-3 py-2.5 text-slate-700">
                    {e.format_label}
                    <span className="block text-xs text-slate-600">{e.target_label}</span>
                  </td>
                  <td className="px-3 py-2.5 text-right tabular-nums text-slate-800">
                    {e.exported} / {e.selected}
                    {e.nonconforming_included > 0 && (
                      <span className="block text-xs text-amber-800">
                        dont {e.nonconforming_included} non conforme(s)
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2.5">
                    {e.status === "termine" ? (
                      <StatusPill tone="ok">Généré</StatusPill>
                    ) : (
                      <>
                        <StatusPill tone="error">Échec</StatusPill>
                        <span className="mt-1 block max-w-xs text-xs text-red-800">{e.error}</span>
                      </>
                    )}
                  </td>
                  <td className="px-3 py-2.5">
                    <div className="flex justify-end gap-1.5">
                      <button type="button" className="btn-secondary !px-2.5 !py-1" onClick={() => open(e)}>
                        <Eye size={14} aria-hidden />
                        Détails
                      </button>
                      {e.status === "termine" && (
                        <button
                          type="button"
                          className="btn-secondary !px-2.5 !py-1"
                          disabled={!e.available}
                          onClick={() => download(e)}
                          title={e.available ? undefined : "Fichier expiré et supprimé"}
                        >
                          <Download size={14} aria-hidden />
                          {e.available ? "Télécharger" : "Expiré"}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pager page={page} total={rows.length} size={SIZE} onPage={setPage} label="exports" />

      {detail && (
        <Dialog title="Détails de l'export" onClose={() => setDetail(null)} width="max-w-2xl">
          <div className="space-y-4 text-sm">
            <dl className="grid gap-x-6 gap-y-1 sm:grid-cols-2">
              {(
                [
                  ["Date", fmtTs(detail.created_at)],
                  ["Auteur", detail.created_by ?? "—"],
                  ["Format", detail.format_label],
                  ["Plateforme", detail.target_label],
                  ["Sélectionnés", detail.selected],
                  ["Conformes", detail.conforming],
                  ["Exportés", detail.exported],
                  ["Non conformes inclus", detail.nonconforming_included],
                  ["Fichier", detail.filename ? `${detail.filename} (${fmtSize(detail.file_size ?? 0)})` : "—"],
                  ["Disponible jusqu'au", detail.available ? fmtTs(detail.expires_at) : "expiré"],
                  ["Téléchargements", detail.downloads],
                ] as const
              ).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3 border-b border-slate-100 py-1">
                  <dt className="shrink-0 text-slate-600">{k}</dt>
                  <dd className="min-w-0 break-all text-right font-medium text-slate-900">{v}</dd>
                </div>
              ))}
            </dl>
            {detail.sha256 && (
              <p className="text-xs text-slate-600">
                Empreinte SHA-256 : <Hash value={detail.sha256} />
              </p>
            )}
            {detail.error && <p className="rounded-lg bg-red-50 px-3 py-2 text-red-800">{detail.error}</p>}
            <section>
              <h4 className="font-semibold text-slate-900">Critères</h4>
              <p className="mt-1 text-slate-700">
                Période : {detail.criteria.date_from ?? "début"} → {detail.criteria.date_to ?? "aujourd'hui"} · Types :{" "}
                {detail.criteria.doc_types.length
                  ? detail.criteria.doc_types.map((t) => typeLabel(t)).join(", ")
                  : "tous"}{" "}
                · Validés par un humain : {yes(detail.criteria.human_only)} · Corrigés seulement :{" "}
                {yes(detail.criteria.corrected_only)} · Exclusion des invalides : {yes(detail.criteria.exclude_invalid)}{" "}
                · Anonymisation : {yes(detail.criteria.anonymize)} · Bancaire exclu :{" "}
                {yes(detail.criteria.exclude_bank)}
              </p>
            </section>
            {Object.keys(detail.excluded).length > 0 && (
              <p className="text-slate-700">
                Écartés :{" "}
                {Object.entries(detail.excluded)
                  .map(([k, n]) => `${k} (${n})`)
                  .join(" · ")}
              </p>
            )}
            {!!detail.manifest?.length && (
              <section>
                <h4 className="font-semibold text-slate-900">Provenance des lignes</h4>
                <p className="text-xs text-slate-600">
                  Identifiants de documents et noms de champs uniquement : aucune valeur.
                </p>
                <ul className="mt-1 max-h-48 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200 text-xs">
                  {detail.manifest.map((m) => (
                    <li key={m.line} className="flex flex-wrap gap-x-3 px-2 py-1">
                      <span className="tabular-nums text-slate-500">#{m.line}</span>
                      <span>{typeLabel(m.doc_type)}</span>
                      <span className="text-slate-600">validé le {fmtTs(m.validated_at)}</span>
                      <span className="text-slate-600">corrigés : {m.corrected_fields.join(", ") || "aucun"}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        </Dialog>
      )}
    </section>
  );
}
