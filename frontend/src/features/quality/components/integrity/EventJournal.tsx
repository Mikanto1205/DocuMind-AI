import { useEffect, useState } from "react";
import { Download, Eye, Lock, Loader2, ScrollText, Search } from "lucide-react";
import { downloadBlob, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import type { AuditEvent, Paged } from "@/features/quality/types";
import { fmtTs } from "@/features/quality/components/integrity/format";
import { Hash, Pager, StatusPill } from "@/features/quality/components/integrity/ui";

const SIZE = 4; // 4 événements par page, les suivants avec la pagination
const PERIODS: [string, string][] = [
  ["", "Toutes les dates"],
  ["1", "Dernières 24 heures"],
  ["7", "7 derniers jours"],
  ["30", "30 derniers jours"],
  ["90", "90 derniers jours"],
];

type Journal = Paged<AuditEvent> & { families: { key: string; label: string }[] };

function useDebounced<T>(v: T, ms: number) {
  const [x, setX] = useState(v);
  useEffect(() => {
    const t = setTimeout(() => setX(v), ms);
    return () => clearTimeout(t);
  }, [v, ms]);
  return x;
}

const summary = (d: Record<string, unknown>) =>
  Object.entries(d)
    .slice(0, 3)
    .map(([k, v]) => `${k} : ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
    .join(" · ");

function EventDialog({ e, onClose }: { e: AuditEvent; onClose: () => void }) {
  return (
    <Dialog title={`Entrée d'audit n°${e.id}`} onClose={onClose} width="max-w-2xl">
      <div className="space-y-4 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          {e.sealed ? (
            <StatusPill tone="ok">Scellée</StatusPill>
          ) : (
            <StatusPill tone="warn">En attente de scellement</StatusPill>
          )}
          <span className="text-slate-600">{fmtTs(e.ts)}</span>
        </div>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2">
          <dt className="text-slate-500">Utilisateur</dt>
          <dd>{e.user}</dd>
          <dt className="text-slate-500">Action</dt>
          <dd>
            <code className="text-xs">{e.action}</code> · {e.family}
          </dd>
          <dt className="text-slate-500">Ressource</dt>
          <dd>
            {e.entity}
            {e.entity_id !== null && ` n°${e.entity_id}`}
          </dd>
          <dt className="text-slate-500">Empreinte</dt>
          <dd className="min-w-0">
            <Hash value={e.hash} short={24} />
          </dd>
          <dt className="text-slate-500">Empreinte précédente</dt>
          <dd className="min-w-0">
            <Hash value={e.prev_hash} short={24} label="l'empreinte précédente" />
          </dd>
        </dl>
        <div>
          <p className="mb-1 font-medium text-slate-700">Détails enregistrés</p>
          <pre className="max-h-64 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-emerald-300">
            {JSON.stringify(e.details, null, 2)}
          </pre>
        </div>
        <p className="text-xs text-slate-500">
          Le numéro d'entrée permet de générer sa preuve d'inclusion (carte « Preuve d'inclusion d'une entrée »).
        </p>
      </div>
    </Dialog>
  );
}

/** Journal des événements du tenant : période, famille d'événements, recherche, export CSV filtré, détail. */
export function EventJournal({ canRead, version }: { canRead: boolean; version: number }) {
  const [page, setPage] = useState(1);
  const [days, setDays] = useState("");
  const [family, setFamily] = useState("");
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState<AuditEvent | null>(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");
  const q = useDebounced(search, 300);
  const filters: Record<string, string | number> = {};
  if (days) filters.days = Number(days);
  if (family) filters.family = family;
  if (q.trim()) filters.search = q.trim();
  const { data, loading, error } = useFetch<Journal>(canRead ? "/integrity/events" : null, {
    ...filters,
    page,
    size: SIZE,
    v: version,
  });
  const key = JSON.stringify(filters);
  useEffect(() => setPage(1), [key]);

  const exportCsv = async () => {
    setExporting(true);
    setExportError("");
    try {
      await downloadBlob("/audit/export", "journal_audit.csv", filters);
    } catch (x) {
      setExportError(errMsg(x));
    } finally {
      setExporting(false);
    }
  };
  const SELECT =
    "rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 outline-none focus:border-blue-500";

  return (
    <section className="card overflow-hidden" aria-labelledby="journal-title">
      <div className="flex flex-wrap items-center gap-2 px-5 pt-5">
        <ScrollText size={18} className="text-blue-600" aria-hidden />
        <h3 id="journal-title" className="mr-auto font-semibold text-slate-900">
          Journal des événements
        </h3>
        {canRead && (
          <>
            <label className="relative">
              <span className="sr-only">Rechercher dans le journal</span>
              <Search
                size={15}
                className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-500"
                aria-hidden
              />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Utilisateur, action, détail, n°…"
                className="w-60 rounded-lg border border-slate-200 py-2 pl-8 pr-2 text-sm outline-none focus:border-blue-500"
              />
            </label>
            <select className={SELECT} value={days} onChange={(e) => setDays(e.target.value)} aria-label="Période">
              {PERIODS.map(([k, l]) => (
                <option key={k} value={k}>
                  {l}
                </option>
              ))}
            </select>
            <select
              className={SELECT}
              value={family}
              onChange={(e) => setFamily(e.target.value)}
              aria-label="Type d'événement"
            >
              <option value="">Tous les types</option>
              {data?.families.map((f) => (
                <option key={f.key} value={f.key}>
                  {f.label}
                </option>
              ))}
            </select>
            <button type="button" className="btn-secondary" onClick={exportCsv} disabled={exporting || !data?.total}>
              {exporting ? (
                <Loader2 size={15} className="animate-spin" aria-hidden />
              ) : (
                <Download size={15} aria-hidden />
              )}
              Exporter
            </button>
          </>
        )}
      </div>
      {exportError && (
        <p className="px-5 pt-2 text-sm text-red-600" role="alert">
          {exportError}
        </p>
      )}

      {!canRead ? (
        <p className="m-5 flex items-center gap-2 rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-600">
          <Lock size={15} aria-hidden />
          Accès refusé : le contenu du journal est réservé aux administrateurs et aux auditeurs. Les contrôles
          d'intégrité ci-dessus restent consultables.
        </p>
      ) : (
        <>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[900px] text-sm">
              <caption className="sr-only">Événements du journal d'audit, du plus récent au plus ancien</caption>
              <thead className="bg-slate-50 text-left text-slate-600">
                <tr>
                  {["Date et heure", "Utilisateur", "Action", "Ressource", "Détails", "Statut"].map((h) => (
                    <th key={h} scope="col" className="px-3 py-2.5 font-semibold first:pl-5">
                      {h}
                    </th>
                  ))}
                  <th scope="col" className="px-3 py-2.5">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {error && (
                  <tr>
                    <td colSpan={7} className="px-5 py-6 text-center text-red-600">
                      {error}
                    </td>
                  </tr>
                )}
                {loading && !data && (
                  <tr>
                    <td colSpan={7} className="p-4">
                      <div className="shimmer h-24 rounded-lg" />
                    </td>
                  </tr>
                )}
                {data?.items.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-5 py-8 text-center text-slate-500">
                      Aucun événement ne correspond aux filtres.
                    </td>
                  </tr>
                )}
                {data?.items.map((e) => (
                  <tr key={e.id} className="hover:bg-blue-50/30">
                    <td className="whitespace-nowrap py-2.5 pl-5 pr-3">
                      {fmtTs(e.ts)}
                      <span className="block text-xs text-slate-500">n°{e.id}</span>
                    </td>
                    <td className="px-3 py-2.5">{e.user}</td>
                    <td className="px-3 py-2.5">
                      <code className="text-xs">{e.action}</code>
                      <span className="block text-xs text-slate-500">{e.family}</span>
                    </td>
                    <td className="px-3 py-2.5">
                      {e.entity}
                      {e.entity_id !== null && <span className="text-slate-500"> n°{e.entity_id}</span>}
                    </td>
                    <td className="max-w-[18rem] px-3 py-2.5 text-xs text-slate-600">
                      <span className="line-clamp-2">{summary(e.details) || "—"}</span>
                    </td>
                    <td className="px-3 py-2.5">
                      {e.sealed ? (
                        <StatusPill tone="ok">Scellée</StatusPill>
                      ) : (
                        <StatusPill tone="warn">En attente</StatusPill>
                      )}
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      <button type="button" className="btn-secondary !px-2.5 !py-1 text-xs" onClick={() => setOpen(e)}>
                        <Eye size={13} aria-hidden />
                        Voir détail<span className="sr-only"> de l'entrée n°{e.id}</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data && <Pager page={page} total={data.total} size={SIZE} onPage={setPage} label="événements" />}
        </>
      )}
      {open && <EventDialog e={open} onClose={() => setOpen(null)} />}
    </section>
  );
}
