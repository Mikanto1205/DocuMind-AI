import { useState } from "react";
import { ChevronLeft, ChevronRight, Download, Eye, FileSignature, Filter, ShieldCheck } from "lucide-react";
import { useFetch } from "@/shared/hooks/useFetch";
import { api, downloadBlob, errMsg } from "@/shared/api/client";
import type { AuditPage } from "@/features/settings/types";
import type { IntegrityReport } from "@/features/quality/types";
import { exactDate, roleLabel } from "@/features/settings/components/auditFormat";
import { ResultBadge } from "@/features/settings/components/ResultBadge";
import { AuditEventDialog } from "@/features/settings/components/AuditEventDialog";

interface Check {
  valid: boolean;
  count: number;
  broken_at: number | null;
  reason?: string | null;
  seals: IntegrityReport;
}

interface Filters {
  category: string;
  period: string; // "" (toute la période), nombre de jours, ou "plage"
  dateFrom: string;
  dateTo: string;
}

const PAGE_SIZE = 4;
const PERIODS = [
  ["", "Toute la période"],
  ["1", "Dernières 24 heures"],
  ["7", "7 derniers jours"],
  ["30", "30 derniers jours"],
  ["90", "3 derniers mois"],
  ["365", "12 derniers mois"],
  ["plage", "Plage de dates…"],
] as const;
const EMPTY: Filters = { category: "", period: "", dateFrom: "", dateTo: "" };
/** Numéros de page compacts : 1 … 4 5 6 … 20 */
function pageNumbers(current: number, count: number): (number | "…")[] {
  const pages = new Set([1, count, current - 1, current, current + 1].filter((p) => p >= 1 && p <= count));
  const sorted = [...pages].sort((a, b) => a - b);
  const out: (number | "…")[] = [];
  sorted.forEach((p, i) => {
    if (i && p - sorted[i - 1] > 1) out.push("…");
    out.push(p);
  });
  return out;
}

function params(f: Filters) {
  return {
    category: f.category || undefined,
    days: f.period && f.period !== "plage" ? Number(f.period) : undefined,
    date_from: f.period === "plage" && f.dateFrom ? f.dateFrom : undefined,
    date_to: f.period === "plage" && f.dateTo ? f.dateTo : undefined,
  };
}

export default function AuditTab() {
  const [page, setPage] = useState(1);
  const [draft, setDraft] = useState<Filters>(EMPTY);
  const [applied, setApplied] = useState<Filters>(EMPTY);
  const [selected, setSelected] = useState<number | null>(null);
  const categories = useFetch<{ id: string; label: string; count: number }[]>("/audit/categories");
  const { data, loading, error } = useFetch<AuditPage>("/audit", {
    view: "tableau",
    limit: PAGE_SIZE,
    skip: (page - 1) * PAGE_SIZE,
    ...params(applied),
  });

  const [check, setCheck] = useState<Check | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const verify = async () => {
    setBusy(true);
    setMsg(null);
    try {
      setCheck((await api.get<Check>("/audit/verify")).data);
    } catch (e) {
      setMsg(errMsg(e));
    } finally {
      setBusy(false);
    }
  };

  const download = async (url: string, name: string, query?: Record<string, unknown>) => {
    setMsg(null);
    try {
      await downloadBlob(url, name, query);
    } catch (e) {
      setMsg(errMsg(e));
    }
  };

  const badRange = draft.period === "plage" && !!draft.dateFrom && !!draft.dateTo && draft.dateFrom > draft.dateTo;
  const applyFilters = () => {
    if (badRange) return;
    setPage(1); // nouveaux critères : retour à la première page
    setApplied(draft);
  };

  const problems = [
    ...(check && !check.valid && check.reason ? [`Entrée n°${check.broken_at} : ${check.reason}`] : []),
    ...(check?.seals.problems ?? []),
  ];
  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const first = total ? (page - 1) * PAGE_SIZE + 1 : 0;
  const last = Math.min(page * PAGE_SIZE, total);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <button className="btn-primary" disabled={busy} onClick={verify}>
          <ShieldCheck size={16} />
          Vérifier l'intégrité
        </button>
        <button
          className="btn-secondary"
          onClick={() => download("/audit/export", "audit_documind.csv", params(applied))}
        >
          <Download size={16} />
          Exporter (CSV)
        </button>
        <button className="btn-secondary" onClick={() => download("/integrity/export", "documind_audit_export.json")}>
          <FileSignature size={16} />
          Export signé
        </button>
      </div>

      {check && (
        <div
          className={`animate-fade rounded-xl border px-4 py-3 text-sm ${check.valid ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-red-300 bg-red-50 text-red-800"}`}
        >
          <p className="font-semibold">{check.valid ? "Journal d'audit intègre" : "Anomalie d'intégrité détectée"}</p>
          {problems.map((p) => (
            <p key={p}>• {p}</p>
          ))}
          <p className="mt-1 text-xs">
            {check.count} entrées vérifiées dans la chaîne · {check.seals.seals} scellé(s) signé(s) ·{" "}
            {check.seals.unsealed} entrée(s) pas encore scellée(s)
          </p>
          <p className="mt-2 text-xs">Clé publique de signature (à conserver par un autre canal) :</p>
          <p className="break-all font-mono text-xs">{check.seals.public_key}</p>
          <p className="mt-1 text-xs opacity-80">
            Vérification hors ligne de l'export signé :{" "}
            <code>python tools/verify_audit_export.py documind_audit_export.json</code>
          </p>
        </div>
      )}
      {msg && <p className="animate-fade rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{msg}</p>}

      {/* Filtres : action, période, bouton — une seule ligne (empilés sur petit écran) */}
      <form
        className="card flex flex-col gap-3 p-3 md:flex-row md:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          applyFilters();
        }}
      >
        <label className="block md:w-64">
          <span className="text-xs font-medium text-slate-700">Action</span>
          <select
            className="input mt-1"
            value={draft.category}
            onChange={(e) => setDraft({ ...draft, category: e.target.value })}
          >
            <option value="">Toutes les actions</option>
            {categories.data?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label} ({c.count})
              </option>
            ))}
          </select>
        </label>
        <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-end">
          <label className="block sm:w-56">
            <span className="text-xs font-medium text-slate-700">Période</span>
            <select
              className="input mt-1"
              value={draft.period}
              onChange={(e) => setDraft({ ...draft, period: e.target.value })}
            >
              {PERIODS.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </label>
          {draft.period === "plage" && (
            <div className="flex gap-2">
              <label className="block">
                <span className="text-xs font-medium text-slate-700">Du</span>
                <input
                  type="date"
                  className="input mt-1"
                  value={draft.dateFrom}
                  max={draft.dateTo || undefined}
                  aria-invalid={badRange}
                  onChange={(e) => setDraft({ ...draft, dateFrom: e.target.value })}
                />
              </label>
              <label className="block">
                <span className="text-xs font-medium text-slate-700">Au</span>
                <input
                  type="date"
                  className="input mt-1"
                  value={draft.dateTo}
                  min={draft.dateFrom || undefined}
                  aria-invalid={badRange}
                  onChange={(e) => setDraft({ ...draft, dateTo: e.target.value })}
                />
              </label>
            </div>
          )}
        </div>
        <button className="btn-primary shrink-0 md:self-end" disabled={badRange}>
          <Filter size={16} aria-hidden />
          Filtrer
        </button>
      </form>
      {badRange && (
        <p role="alert" className="text-sm text-red-700">
          La date de début doit précéder la date de fin.
        </p>
      )}

      {error && (
        <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}
      <div className="card overflow-x-auto">
        <table className="w-full min-w-[980px] table-fixed text-sm">
          <caption className="sr-only">
            Journal d'audit : date, utilisateur, rôle, action, description, résultat, adresse IP
          </caption>
          <colgroup>
            <col className="w-[10.5rem]" />
            <col className="w-[10rem]" />
            <col className="w-[9rem]" />
            <col className="w-[13rem]" />
            <col />
            <col className="w-[7rem]" />
            <col className="w-[9rem]" />
          </colgroup>
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <th scope="col" className="th">
                Date et heure
              </th>
              <th scope="col" className="th">
                Utilisateur
              </th>
              <th scope="col" className="th">
                Rôle
              </th>
              <th scope="col" className="th">
                Action
              </th>
              <th scope="col" className="th">
                Description
              </th>
              <th scope="col" className="th">
                Résultat
              </th>
              <th scope="col" className="th">
                Adresse IP
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading &&
              !data &&
              Array.from({ length: PAGE_SIZE }, (_, i) => (
                <tr key={i}>
                  <td className="td" colSpan={7}>
                    <div className="shimmer h-6 rounded" />
                  </td>
                </tr>
              ))}
            {!loading && data?.items.length === 0 && (
              <tr>
                <td className="td py-8 text-center text-slate-600" colSpan={7}>
                  Aucun événement ne correspond à ces critères.
                </td>
              </tr>
            )}
            {data?.items.map((e) => (
              <tr
                key={e.id}
                className="cursor-pointer align-top transition hover:bg-blue-50/40"
                onClick={() => setSelected(e.id)}
              >
                <td className="td whitespace-nowrap tabular-nums text-slate-700">
                  <time dateTime={e.ts}>{exactDate(e.ts)}</time>
                </td>
                <td className="td">
                  {e.user.kind === "compte_vise" && <span className="block text-xs text-slate-600">Compte visé</span>}
                  <span
                    className={`break-words ${e.user.kind === "systeme" ? "text-slate-600" : "font-medium text-slate-900"}`}
                  >
                    {e.user.name}
                  </span>
                </td>
                <td className="td text-slate-800">
                  {roleLabel(e.user)}
                  {e.user.role_source === "actuel_non_trace" && (
                    <span
                      className="block text-xs text-slate-600"
                      title="Le rôle détenu à cette date n'a pas été tracé"
                    >
                      rôle actuel
                    </span>
                  )}
                </td>
                <td className="td font-medium text-slate-900">{e.action_label}</td>
                <td className="td text-slate-700">
                  <span className="line-clamp-2 break-words" title={e.description}>
                    {e.description}
                  </span>
                </td>
                <td className="td">
                  <ResultBadge row={e} />
                </td>
                <td className="td">
                  <div className="flex items-center justify-between gap-1">
                    {e.ip ? (
                      <span
                        className="font-mono text-xs text-slate-700"
                        title="Pseudonyme de l'adresse IP (l'adresse réelle n'est pas conservée)"
                      >
                        {e.ip.slice(0, 8)}…
                      </span>
                    ) : (
                      <span className="text-xs text-slate-600">non enregistrée</span>
                    )}
                    <button
                      type="button"
                      className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 hover:text-blue-700"
                      aria-label={`Détails de l'événement du ${exactDate(e.ts)}`}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        setSelected(e.id);
                      }}
                    >
                      <Eye size={15} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <nav
        className="flex flex-col items-center justify-between gap-3 text-sm text-slate-600 sm:flex-row"
        aria-label="Pagination du journal d'audit"
      >
        <span aria-live="polite">
          {total ? (
            <>
              Événements <b className="tabular-nums text-slate-800">{first}</b> à{" "}
              <b className="tabular-nums text-slate-800">{last}</b> sur{" "}
              <b className="tabular-nums text-slate-800">{total.toLocaleString("fr-FR")}</b>
            </>
          ) : (
            "0 événement"
          )}
        </span>
        <div className="flex items-center gap-1">
          <button className="btn-secondary !px-2.5 !py-1.5" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            <ChevronLeft size={16} aria-hidden />
            Précédent
          </button>
          {pageNumbers(page, pages).map((p, i) =>
            p === "…" ? (
              <span key={`e${i}`} className="px-1.5 text-slate-500" aria-hidden>
                …
              </span>
            ) : (
              <button
                key={p}
                type="button"
                onClick={() => setPage(p)}
                aria-current={p === page ? "page" : undefined}
                aria-label={`Page ${p}`}
                className={`min-w-9 rounded-lg px-2 py-1.5 text-sm tabular-nums ${p === page ? "bg-blue-600 font-semibold text-white" : "text-slate-700 hover:bg-slate-100"}`}
              >
                {p}
              </button>
            ),
          )}
          <button className="btn-secondary !px-2.5 !py-1.5" disabled={page >= pages} onClick={() => setPage(page + 1)}>
            Suivant
            <ChevronRight size={16} aria-hidden />
          </button>
        </div>
      </nav>

      {selected !== null && <AuditEventDialog id={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}
