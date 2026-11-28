import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ExternalLink, Info } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { useToast } from "@/shared/components/toast/useToast";
import { Dialog } from "@/shared/components/Dialog";
import type { AnomalyStatus, Level, PurchaseAnomaly } from "@/features/purchases/types";
import { day, LEVEL, STATUS } from "@/features/purchases/format";

export function LevelBadge({ level }: { level: Level }) {
  return (
    <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${LEVEL[level].tone}`}>
      {LEVEL[level].label}
    </span>
  );
}

export function StatusBadge({ status }: { status: AnomalyStatus }) {
  return (
    <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${STATUS[status].tone}`}>
      {STATUS[status].label}
    </span>
  );
}

export function Box({
  icon,
  title,
  action,
  children,
  className = "",
  scroll = false,
}: {
  icon?: ReactNode;
  title: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  /** Sur grand écran (variante fit), le titre reste visible et le contenu défile dans la carte. */
  scroll?: boolean;
}) {
  return (
    <section className={`card flex min-w-0 flex-col p-4 ${scroll ? "fit:min-h-0 fit:p-3.5" : ""} ${className}`}>
      <div className="flex shrink-0 items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-semibold text-slate-900">
          {icon}
          {title}
        </h3>
        {action}
      </div>
      {scroll ? (
        <div className="fit-fill card-scroll flex flex-col fit:-mr-2 fit:pr-2" tabIndex={0} aria-label={title}>
          {children}
        </div>
      ) : (
        children
      )}
    </section>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <p className="mt-3 flex items-start gap-2 rounded-lg bg-slate-50 p-3 text-sm text-slate-500">
      <Info size={16} className="mt-0.5 shrink-0" aria-hidden />
      <span>{children}</span>
    </p>
  );
}

export function Loading() {
  return <div className="shimmer h-40 rounded-xl" aria-busy="true" />;
}

/** Détail d'une anomalie : origine, valeurs comparées, documents, recommandation et changement de statut. */
export function AnomalyDialog({
  anomaly,
  canWrite,
  onClose,
  onChanged,
}: {
  anomaly: PurchaseAnomaly;
  canWrite: boolean;
  onClose: () => void;
  onChanged: () => void;
}) {
  const [status, setStatus] = useState<AnomalyStatus>(anomaly.status);
  const [note, setNote] = useState(anomaly.status_note ?? "");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const save = async () => {
    setBusy(true);
    setMsg("");
    try {
      await api.post("/purchases/anomalies/status", { key: anomaly.key, status, note: note.trim() || null });
      setMsg("");
      toast.success("Statut de l'anomalie enregistré.", { event: "modification" });
      onChanged();
    } catch (e) {
      setMsg(errMsg(e));
      toast.error("Impossible d'enregistrer les modifications.", { detail: errMsg(e) });
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog title={anomaly.title} onClose={onClose}>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <LevelBadge level={anomaly.level} />
        <StatusBadge status={anomaly.status} />
        <span className="text-slate-500">
          {anomaly.type_label} · détectée le {day(anomaly.detected_at)}
        </span>
      </div>
      <p className="mt-3 text-sm text-slate-700">{anomaly.description}</p>
      {anomaly.values.length > 0 && (
        <dl className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-3">
          {anomaly.values.map((v) => (
            <div key={v.label} className="rounded-lg bg-slate-50 px-3 py-2">
              <dt className="text-xs text-slate-500">{v.label}</dt>
              <dd className="font-semibold text-slate-900">{v.value}</dd>
            </div>
          ))}
          {anomaly.gap && (
            <div className="rounded-lg bg-red-50 px-3 py-2">
              <dt className="text-xs text-red-700">Écart constaté</dt>
              <dd className="font-semibold text-red-800">{anomaly.gap}</dd>
            </div>
          )}
        </dl>
      )}
      <p className="mt-3 text-sm text-blue-800">Que faire : {anomaly.recommendation}</p>
      <p className="mt-3 text-xs font-semibold uppercase text-slate-500">Documents concernés</p>
      <ul className="mt-1 space-y-1 text-sm">
        {anomaly.documents.map((d) => (
          <li key={d.id}>
            <Link to={`/documents/${d.id}`} className="inline-flex items-center gap-1 text-blue-700 hover:underline">
              <ExternalLink size={13} aria-hidden />
              {d.kind} — {d.filename}
            </Link>
          </li>
        ))}
      </ul>
      {canWrite ? (
        <div className="mt-4 space-y-2 border-t border-slate-100 pt-3">
          <label className="block text-sm font-medium text-slate-700">
            Statut de traitement
            <select className="input mt-1" value={status} onChange={(e) => setStatus(e.target.value as AnomalyStatus)}>
              {(Object.keys(STATUS) as AnomalyStatus[]).map((s) => (
                <option key={s} value={s}>
                  {STATUS[s].label}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Commentaire {status === "ignoree" && <span className="text-red-600">(justification obligatoire)</span>}
            <textarea
              className="input mt-1"
              rows={2}
              maxLength={500}
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </label>
          {msg && (
            <p className="text-sm text-slate-700" role="status">
              {msg}
            </p>
          )}
          <div className="flex justify-end">
            <button
              type="button"
              className="btn-primary"
              disabled={busy || (status === "ignoree" && !note.trim())}
              onClick={save}
            >
              Enregistrer
            </button>
          </div>
        </div>
      ) : (
        anomaly.status_note && <p className="mt-3 text-sm text-slate-600">Commentaire : {anomaly.status_note}</p>
      )}
    </Dialog>
  );
}
