import { useState } from "react";
import { AlertTriangle, Loader2, Send, Settings } from "lucide-react";
import axios from "axios";
import { api, errDetail } from "@/shared/api/client";
import { ConfirmDialog } from "@/shared/components/Dialog";
import { useToast } from "@/shared/components/toast/useToast";
import { fmtDate, typeLabel } from "@/shared/utils";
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
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string; details: string[] } | null>(null);
  // Document déjà transmis à cette intégration : renvoi seulement après confirmation explicite
  const [already, setAlready] = useState<{ at: string | null; erpId: string | null } | null>(null);

  const send = async (force = false) => {
    setBusy(true);
    try {
      const r = await api.post<{ erp_id?: number | string; warnings?: string[] }>(
        `/integrations/${integ.id}/send/${docId}`,
        null,
        { params: force ? { force: true } : undefined },
      );
      const id = r.data.erp_id ? ` (identifiant dans le système : ${r.data.erp_id})` : "";
      toast.success(`Document envoyé vers ${integ.name}.`, { event: "import_export", detail: id.trim() || undefined });
      const warnings = r.data.warnings ?? [];
      setMsg(warnings.length ? { ok: true, text: "Envoyé, avec des points d'attention :", details: warnings } : null);
    } catch (e) {
      const detail = axios.isAxiosError(e) ? e.response?.data?.detail : null;
      if (axios.isAxiosError(e) && e.response?.status === 409 && detail?.code === "deja_transmis") {
        setAlready({ at: detail.derniere_transmission ?? null, erpId: detail.erp_id ?? null });
        setBusy(false);
        return; // rien n'a été envoyé : l'utilisateur décide
      }
      const d = errDetail(e);
      toast.error(`Échec de l'envoi vers ${integ.name}.`, { detail: d.message });
      setMsg(d.errors.length ? { ok: false, text: d.message, details: d.errors } : null);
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
          <p className={`text-xs ${integ.doc_types.length ? "text-slate-600" : "text-amber-800"}`}>
            {integ.doc_types.length
              ? `Documents acceptés : ${integ.doc_types.map((t) => typeLabel(t)).join(", ")}`
              : "Aucun type de document autorisé : à configurer"}
          </p>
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
            onClick={() => send()}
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
      {already && (
        <ConfirmDialog
          title="Document déjà transmis"
          message={
            <>
              <p>
                <b>Ce document a déjà été transmis à cette intégration</b>
                {already.at ? ` le ${fmtDate(already.at)}` : ""}
                {already.erpId ? ` (n° dans le système : ${already.erpId})` : ""}.
              </p>
              <p className="mt-2 text-slate-600">
                Un nouvel envoi peut créer un doublon dans {integ.name}. Renvoyez-le seulement si c'est voulu : le
                renvoi sera enregistré dans l'historique, à côté de la transmission précédente.
              </p>
            </>
          }
          confirmLabel="Renvoyer quand même"
          onConfirm={async () => {
            setAlready(null);
            await send(true);
          }}
          onClose={() => setAlready(null)}
        />
      )}
    </div>
  );
}
