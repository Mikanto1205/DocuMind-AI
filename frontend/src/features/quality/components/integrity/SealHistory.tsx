import { useState } from "react";
import { Eye, Layers } from "lucide-react";
import { Dialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import type { Paged, SealDetail, SealRow } from "@/features/quality/types";
import { fmtTs } from "@/features/quality/components/integrity/format";
import { Hash, InfoTip, Pager, StatusPill } from "@/features/quality/components/integrity/ui";

const SIZE = 4; // 4 lots par page, les suivants avec la pagination

function SealDetailDialog({ id, onClose }: { id: number; onClose: () => void }) {
  const { data: d, error } = useFetch<SealDetail>(`/integrity/seals/${id}`);
  return (
    <Dialog title={`Lot de scellement n°${id}`} onClose={onClose} width="max-w-2xl">
      {error && <p className="text-sm text-red-600">{error}</p>}
      {!d && !error && <div className="shimmer h-48 rounded-xl" />}
      {d && (
        <div className="space-y-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            {d.status === "valide" ? (
              <StatusPill tone="ok">Lot intègre</StatusPill>
            ) : (
              <StatusPill tone="error">Lot invalide</StatusPill>
            )}
            <span className="text-slate-600">Créé le {fmtTs(d.created_at)}</span>
          </div>
          <ul className="space-y-1.5" aria-label="Contrôles du lot">
            {d.checks.map((c) => (
              <li key={c.label} className="flex items-center justify-between gap-3 rounded-lg bg-slate-50 px-3 py-2">
                <span className="text-slate-700">{c.label}</span>
                {c.ok ? <StatusPill tone="ok">Conforme</StatusPill> : <StatusPill tone="error">Échec</StatusPill>}
              </li>
            ))}
          </ul>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2">
            <dt className="text-slate-500">Entrées couvertes (tout le journal)</dt>
            <dd>
              jusqu'à la n°{d.last_entry_id} · {d.entry_count.toLocaleString("fr-FR")} entrées
            </dd>
            <dt className="text-slate-500">Entrées de votre organisation</dt>
            <dd>
              {d.tenant_entries_covered.toLocaleString("fr-FR")} couvertes, dont {d.tenant_new_entries} ajoutée(s) par
              ce lot
              {d.tenant_range && ` (n°${d.tenant_range[0]} à ${d.tenant_range[1]})`}
            </dd>
            <dt className="text-slate-500">Racine de Merkle</dt>
            <dd className="min-w-0">
              <Hash value={d.merkle_root} short={24} label="la racine de Merkle" />
            </dd>
            <dt className="text-slate-500">Empreinte du lot</dt>
            <dd className="min-w-0">
              <Hash value={d.seal_hash} short={24} label="l'empreinte du lot" />
            </dd>
            <dt className="text-slate-500">Lot précédent</dt>
            <dd className="min-w-0">
              {d.previous_seal_id ? (
                <>
                  n°{d.previous_seal_id} · <Hash value={d.prev_seal_hash} label="l'empreinte du lot précédent" />
                </>
              ) : (
                "Aucun (premier lot)"
              )}
            </dd>
            <dt className="text-slate-500">Signature</dt>
            <dd className="min-w-0">
              <Hash value={d.signature} short={24} label="la signature" />
            </dd>
            <dt className="text-slate-500">Clé publique</dt>
            <dd className="min-w-0">
              <Hash value={d.public_key} short={24} label="la clé publique" />
            </dd>
          </dl>
        </div>
      )}
    </Dialog>
  );
}

/** Historique des lots de scellement : statut vérifié (signature, racine) et détail des contrôles. */
export function SealHistory({ version }: { version: number }) {
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<number | null>(null);
  const { data, loading, error } = useFetch<Paged<SealRow>>("/integrity/seals", { page, size: SIZE, v: version });

  return (
    <section className="card overflow-hidden" aria-labelledby="seals-title">
      <div className="flex items-center gap-2 px-5 pt-5">
        <Layers size={18} className="text-blue-600" aria-hidden />
        <h3 id="seals-title" className="font-semibold text-slate-900">
          Historique des scellements
        </h3>
        <InfoTip label="Lot de scellement">
          Un lot fige l'état du journal à un instant : la racine de Merkle de toutes les entrées est signée (Ed25519) et
          chaînée au lot précédent. Toute modification ultérieure d'une entrée scellée est détectée.
        </InfoTip>
      </div>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[640px] text-sm">
          <caption className="sr-only">Lots de scellement, du plus récent au plus ancien</caption>
          <thead className="bg-slate-50 text-left text-slate-600">
            <tr>
              <th scope="col" className="px-4 py-2.5 font-semibold">
                Date et heure
              </th>
              <th scope="col" className="px-3 py-2.5 font-semibold">
                Lot
              </th>
              <th scope="col" className="px-3 py-2.5 font-semibold">
                Racine de Merkle
              </th>
              <th scope="col" className="px-3 py-2.5 font-semibold">
                Statut
              </th>
              <th scope="col" className="px-3 py-2.5 font-semibold">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {error && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-red-600">
                  {error}
                </td>
              </tr>
            )}
            {loading && !data && (
              <tr>
                <td colSpan={5} className="p-4">
                  <div className="shimmer h-20 rounded-lg" />
                </td>
              </tr>
            )}
            {data?.items.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                  Aucun lot de scellement pour l'instant.
                </td>
              </tr>
            )}
            {data?.items.map((s) => (
              <tr key={s.id} className="hover:bg-blue-50/30">
                <td className="whitespace-nowrap px-4 py-2.5">{fmtTs(s.created_at)}</td>
                <td className="px-3 py-2.5">
                  n°{s.id}
                  <span className="block text-xs text-slate-500">+{s.new_entries} entrée(s) de votre organisation</span>
                </td>
                <td className="max-w-[16rem] px-3 py-2.5">
                  <Hash value={s.merkle_root} label="la racine de Merkle" />
                </td>
                <td className="px-3 py-2.5">
                  {s.status === "valide" ? (
                    <StatusPill tone="ok">Valide</StatusPill>
                  ) : (
                    <StatusPill tone="error">{s.reason ?? "Invalide"}</StatusPill>
                  )}
                </td>
                <td className="px-3 py-2.5 text-right">
                  <button type="button" className="btn-secondary !px-2.5 !py-1 text-xs" onClick={() => setOpen(s.id)}>
                    <Eye size={13} aria-hidden />
                    Détails<span className="sr-only"> du lot n°{s.id}</span>
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data && <Pager page={page} total={data.total} size={SIZE} onPage={setPage} label="lots de scellement" />}
      {open !== null && <SealDetailDialog id={open} onClose={() => setOpen(null)} />}
    </section>
  );
}
