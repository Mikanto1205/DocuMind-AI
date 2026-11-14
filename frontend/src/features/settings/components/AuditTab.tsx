import { useState } from "react";
import { ChevronLeft, ChevronRight, Download, FileSignature, ShieldCheck } from "lucide-react";
import { TableLimits } from "@/shared/components/TableLimits";
import { useFetch } from "@/shared/hooks/useFetch";
import { api, downloadBlob, errMsg } from "@/shared/api/client";
import type { AuditEntry } from "@/features/settings/types";
import type { IntegrityReport } from "@/features/quality/types";
import { fmtDate } from "@/shared/utils";

interface Check {
  valid: boolean;
  count: number;
  broken_at: number | null;
  reason?: string | null;
  seals: IntegrityReport;
}

const API_MAX = 1000; // borne de l'API /audit, et taille d'une page avec « Toutes les lignes »

export default function AuditTab() {
  const [page, setPage] = useState(0);
  const [filter, setFilter] = useState("");
  const [applied, setApplied] = useState("");
  const [rows, setRows] = useState<number | null>(10);
  const [days, setDays] = useState<number | null>(null);
  const pageSize = rows ?? API_MAX;
  const { data, loading, error } = useFetch<AuditEntry[]>("/audit", {
    limit: pageSize,
    skip: page * pageSize,
    action: applied || undefined,
    days: days ?? undefined,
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
  const download = async (url: string, name: string) => {
    setMsg(null);
    try {
      await downloadBlob(url, name);
    } catch (e) {
      setMsg(errMsg(e));
    }
  };
  const applyFilter = () => {
    setPage(0);
    setApplied(filter.trim());
  };

  const problems = [
    ...(check && !check.valid && check.reason ? [`Entrée n°${check.broken_at} : ${check.reason}`] : []),
    ...(check?.seals.problems ?? []),
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <button className="btn-primary" disabled={busy} onClick={verify}>
          <ShieldCheck size={16} />
          Vérifier l'intégrité
        </button>
        <button className="btn-secondary" onClick={() => download("/audit/export", "audit_documind.csv")}>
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

      <div className="flex gap-2">
        <input
          className="input"
          placeholder="Filtrer par action (ex. document.validate)"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && applyFilter()}
        />
        <button className="btn-secondary shrink-0" onClick={applyFilter}>
          Filtrer
        </button>
      </div>

      <TableLimits
        rows={rows}
        onRows={(r) => {
          setPage(0);
          setRows(r);
        }}
        days={days}
        onDays={(d) => {
          setPage(0);
          setDays(d);
        }}
      />

      {error && <p className="text-sm text-red-600">{error}</p>}
      <div className="card overflow-x-auto">
        <table className="w-full">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <th className="th">#</th>
              <th className="th">Date</th>
              <th className="th">Action</th>
              <th className="th">Entité</th>
              <th className="th">Utilisateur</th>
              <th className="th">Détails</th>
              <th className="th">Empreinte</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!loading && data?.length === 0 && (
              <tr>
                <td className="td text-slate-500" colSpan={7}>
                  Aucune entrée.
                </td>
              </tr>
            )}
            {data?.map((e) => {
              const details = (e as AuditEntry & { details?: unknown }).details;
              const txt = details && Object.keys(details as object).length ? JSON.stringify(details) : "";
              return (
                <tr key={e.id}>
                  <td className="td text-slate-400">{e.id}</td>
                  <td className="td whitespace-nowrap">{fmtDate(e.ts)}</td>
                  <td className="td font-medium">{e.action}</td>
                  <td className="td">
                    {e.entity}
                    {e.entity_id ? ` #${e.entity_id}` : ""}
                  </td>
                  <td className="td">{e.user_id ?? "système"}</td>
                  <td className="td max-w-[16rem] truncate text-xs text-slate-500" title={txt} dir="auto">
                    {txt || "—"}
                  </td>
                  <td className="td font-mono text-xs text-slate-400">{e.hash.slice(0, 12)}…</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between text-sm text-slate-500">
        <button className="btn-secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>
          <ChevronLeft size={16} />
          Précédent
        </button>
        <span>Page {page + 1}</span>
        <button className="btn-secondary" disabled={!data || data.length < pageSize} onClick={() => setPage(page + 1)}>
          Suivant
          <ChevronRight size={16} />
        </button>
      </div>
    </div>
  );
}
