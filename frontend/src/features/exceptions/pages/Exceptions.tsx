import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertOctagon, CheckCircle2, Clock, ShieldAlert, UserCheck, UserX } from "lucide-react";
import RiskBadge from "@/shared/components/RiskBadge";
import StatusBadge from "@/shared/components/StatusBadge";
import { NumberedPager } from "@/shared/components/NumberedPager";
import { useAuth } from "@/features/auth/useAuth";
import { useFetch } from "@/shared/hooks/useFetch";
import { api, errMsg } from "@/shared/api/client";
import type { ExceptionItem } from "@/features/exceptions/types";
import { fmtDate, REASON_LABELS, typeLabel } from "@/shared/utils";

const PAGE_SIZE = 4;
const TONE: Record<string, string> = {
  erreur: "bg-red-100 text-red-700",
  escalade: "bg-fuchsia-100 text-fuchsia-700",
  anomalie: "bg-orange-100 text-orange-700",
  fraude: "bg-red-100 text-red-700",
  confiance: "bg-amber-100 text-amber-700",
};

export default function Exceptions() {
  const { user } = useAuth();
  const isSup = user?.role === "superviseur" || user?.role === "admin";
  const { data, loading, error, reload } = useFetch<ExceptionItem[]>("/exceptions");
  const [reason, setReason] = useState("");
  const [mine, setMine] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    const t = setInterval(reload, 15000);
    return () => clearInterval(t);
  }, [reload]);

  const act = async (fn: () => Promise<unknown>) => {
    setErr("");
    try {
      await fn();
      await reload();
    } catch (e) {
      setErr(errMsg(e));
    }
  };
  const escalate = (id: string) => {
    const motif = window.prompt("Motif de l'escalade ?");
    if (motif !== null) act(() => api.post(`/documents/${id}/escalate`, { reason: motif, escalate: true }));
  };

  const list = (data ?? []).filter(
    (i) => (!reason || i.reasons.includes(reason)) && (!mine || i.assigned_to === user?.id),
  );
  const count = (r: string) => (data ?? []).filter((i) => i.reasons.includes(r)).length;

  // 4 cartes par page (2 colonnes × 2 lignes) ; les compteurs des filtres restent calculés sur toute la file
  const [page, setPage] = useState(1);
  const pages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
  const visible = list.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  useEffect(() => setPage(1), [reason, mine]); // nouvelle catégorie ou « Mes dossiers » : première page
  useEffect(() => {
    setPage((p) => Math.min(p, pages)); // file raccourcie (dossier traité, actualisation) : jamais de page vide
  }, [pages]);

  return (
    <div className="space-y-4">
      <div className="page-hero">
        <div className="relative z-10 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="flex items-center gap-2 text-2xl font-bold">
              <ShieldAlert size={26} />
              Gestion des exceptions
            </h1>
            <p className="mt-1 text-sm text-blue-100">
              Une seule file pour les erreurs, anomalies critiques, risques de fraude, escalades et confiance faible.
            </p>
          </div>
          <div className="rounded-xl bg-white/15 px-4 py-2 text-center backdrop-blur">
            <p className="text-3xl font-bold tabular-nums">{data?.length ?? "…"}</p>
            <p className="text-xs text-blue-100">à traiter</p>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filtres">
        <button className={`chip ${reason === "" ? "chip-on" : ""}`} onClick={() => setReason("")}>
          Toutes ({data?.length ?? 0})
        </button>
        {Object.entries(REASON_LABELS).map(([k, v]) => (
          <button
            key={k}
            className={`chip ${reason === k ? "chip-on" : ""}`}
            onClick={() => setReason(reason === k ? "" : k)}
          >
            {v} ({count(k)})
          </button>
        ))}
        <label className="ml-auto flex items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Mes dossiers
        </label>
      </div>

      {err && <p className="animate-fade rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{err}</p>}
      {error && <p className="text-red-600">{error}</p>}
      {loading && !data && <div className="shimmer h-28 rounded-xl" />}
      {data && list.length === 0 && (
        <div className="card flex flex-col items-center gap-2 p-10 text-center text-slate-500">
          <CheckCircle2 className="animate-pop text-emerald-500" size={40} />
          <p>Aucune exception à traiter dans cette vue.</p>
        </div>
      )}

      <div className="stagger grid gap-3 xl:grid-cols-2">
        {visible.map((i) => (
          <div key={i.id} className={`card flex flex-col gap-2 px-4 py-3 ${i.escalated ? "border-fuchsia-300" : ""}`}>
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <Link
                  to={`/documents/${i.id}`}
                  className="block truncate font-semibold text-slate-900 hover:text-blue-600"
                  dir="auto"
                >
                  {i.filename}
                </Link>
                {/* Type, date, catégorie et score de fraude sur une même ligne (carte compacte) */}
                <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="text-xs text-slate-500">
                    {typeLabel(i.doc_type)} · {fmtDate(i.created_at)}
                  </span>
                  {i.reasons.map((r) => (
                    <span key={r} className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${TONE[r]}`}>
                      {REASON_LABELS[r]}
                    </span>
                  ))}
                  {i.fraud_score > 0 && <RiskBadge score={i.fraud_score} compact />}
                </div>
              </div>
              <StatusBadge status={i.status} />
            </div>

            {/* Une ligne chacun : texte complet au survol (et dans le document) */}
            {i.error_message && (
              <p className="truncate rounded-md bg-red-50 px-2.5 py-1 text-xs text-red-700" title={i.error_message}>
                {i.error_message}
              </p>
            )}
            {i.last_comment && (
              <p
                className="truncate rounded-md bg-slate-50 px-2.5 py-1 text-xs text-slate-600"
                dir="auto"
                title={`${i.last_comment.user} : ${i.last_comment.text}`}
              >
                <span className="font-medium">{i.last_comment.user} :</span> {i.last_comment.text}
              </p>
            )}

            <div className="mt-auto flex flex-wrap items-center gap-2 border-t border-slate-100 pt-2">
              <span className="flex items-center gap-1 text-xs text-slate-500">
                <Clock size={12} />
                {i.assigned_to_name ?? "Non assigné"}
              </span>
              <div className="ml-auto flex flex-wrap gap-2">
                {i.assigned_to === user?.id ? (
                  <button
                    className="btn-secondary !px-3 !py-1.5 text-xs"
                    onClick={() => act(() => api.post(`/documents/${i.id}/assign`, { user_id: null }))}
                  >
                    <UserX size={14} />
                    Libérer
                  </button>
                ) : (
                  (!i.assigned_to || isSup) && (
                    <button
                      className="btn-secondary !px-3 !py-1.5 text-xs"
                      onClick={() => act(() => api.post(`/documents/${i.id}/assign`, { user_id: user?.id }))}
                    >
                      <UserCheck size={14} />
                      Prendre
                    </button>
                  )
                )}
                {i.escalated ? (
                  isSup && (
                    <button
                      className="btn-success !px-3 !py-1.5 text-xs"
                      onClick={() => act(() => api.post(`/documents/${i.id}/escalate`, { escalate: false }))}
                    >
                      Lever
                    </button>
                  )
                ) : (
                  <button className="btn-danger !px-3 !py-1.5 text-xs" onClick={() => escalate(i.id)}>
                    <AlertOctagon size={14} />
                    Escalader
                  </button>
                )}
                <Link to={`/documents/${i.id}`} className="btn-primary !px-3 !py-1.5 text-xs">
                  Ouvrir
                </Link>
              </div>
            </div>
          </div>
        ))}
      </div>

      {list.length > 0 && (
        <NumberedPager
          page={page}
          pageSize={PAGE_SIZE}
          total={list.length}
          onPage={setPage}
          noun={list.length > 1 ? "exceptions" : "exception"}
          label="Pagination des exceptions"
        />
      )}
    </div>
  );
}
