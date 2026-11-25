import { useState } from "react";
import { AlertTriangle, Loader2, Send, Settings } from "lucide-react";
import { api, errDetail } from "@/shared/api/client";
import { fmtDate } from "@/shared/utils";
import type { Integration } from "@/features/integrations/types";

/** Résumé d'un système cible : état, modèle utilisé, envoi du document choisi. La configuration s'ouvre dans
 * une fenêtre dédiée (connexion, correspondances, test). */
export function IntegrationCard({
  integ,
  docId,
  canSend,
  canConfig,
  sendable,
  onConfigure,
  onChange,
}: {
  integ: Integration;
  docId: string | null;
  canSend: boolean;
  canConfig: boolean;
  sendable: boolean;
  onConfigure: (tab?: "connexion" | "mapping" | "test") => void;
  onChange: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string; details: string[] } | null>(null);

  const send = async () => {
    setBusy(true);
    try {
      const r = await api.post<{ erp_id?: number | string; warnings?: string[] }>(
        `/integrations/${integ.id}/send/${docId}`,
      );
      const id = r.data.erp_id ? ` (identifiant dans le système : ${r.data.erp_id})` : "";
      setMsg({ ok: true, text: `Document envoyé vers ${integ.name}${id}.`, details: r.data.warnings ?? [] });
    } catch (e) {
      const d = errDetail(e);
      setMsg({ ok: false, text: d.message, details: d.errors });
    } finally {
      setBusy(false);
    }
    onChange(); // un échec figure aussi dans l'historique des envois
  };

  const status = !integ.configured
    ? ["Non configurée", "bg-slate-100 text-slate-700"]
    : integ.enabled
      ? ["Active", "bg-emerald-100 text-emerald-800"]
      : ["Configurée, inactive", "bg-amber-100 text-amber-900"];

  return (
    <div className="rounded-xl border border-slate-200 p-3 transition hover:border-blue-200">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate font-medium text-slate-900">{integ.name}</p>
          <p className="text-xs text-slate-600">{integ.kind_label}</p>
        </div>
        <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${status[1]}`}>{status[0]}</span>
      </div>
      <p className="mt-2 text-xs text-slate-600">
        {integ.template ? (
          <>
            Modèle : <span className="font-medium text-slate-800">{integ.template.name}</span> · {integ.mapping_count}{" "}
            correspondance(s){integ.mapping_updated_at ? ` · modifié le ${fmtDate(integ.mapping_updated_at)}` : ""}
          </>
        ) : integ.mapping_count ? (
          `Correspondances propres (${integ.mapping_count}), sans modèle associé`
        ) : integ.erp === "generique" ? (
          "Aucun mapping : envoi au format standard DocuMind"
        ) : (
          "Aucun mapping : à configurer avant tout envoi"
        )}
      </p>
      {integ.outdated && (
        <p className="mt-1.5 flex items-start gap-1.5 rounded-lg bg-amber-50 px-2 py-1.5 text-xs text-amber-900">
          <AlertTriangle size={14} className="mt-px shrink-0" aria-hidden />
          Le modèle a été modifié depuis la dernière synchronisation.
          {canConfig && (
            <button
              type="button"
              className="ml-auto shrink-0 font-medium underline"
              onClick={() => onConfigure("mapping")}
            >
              Voir
            </button>
          )}
        </p>
      )}
      {integ.enabled && integ.auto_send && <p className="mt-1 text-xs text-slate-600">Envoi automatique activé</p>}
      <div className="mt-2 flex flex-wrap gap-2">
        {canSend && (
          <button
            className="btn-primary flex-1"
            disabled={busy || !sendable || !docId || !integ.enabled}
            onClick={send}
          >
            {busy ? <Loader2 size={16} className="animate-spin" aria-hidden /> : <Send size={16} aria-hidden />}
            Envoyer
          </button>
        )}
        {canConfig && (
          <button type="button" className="btn-secondary" onClick={() => onConfigure()}>
            <Settings size={15} aria-hidden />
            Configurer
          </button>
        )}
      </div>
      {msg && (
        <div
          role={msg.ok ? "status" : "alert"}
          className={`mt-2 rounded-lg px-2.5 py-1.5 text-xs ${msg.ok ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-800"}`}
        >
          <p>{msg.text}</p>
          {msg.details.length > 0 && (
            <ul className="mt-1 list-inside list-disc">
              {msg.details.map((d) => (
                <li key={d}>{d}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
