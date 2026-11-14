import { useState } from "react";
import { ChevronDown, Send, Settings } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import type { Integration } from "@/features/integrations/types";
import { MappingEditor } from "@/features/integrations/components/MappingEditor";

export function IntegrationCard({
  integ,
  docId,
  canSend,
  canConfig,
  sendable,
  onChange,
}: {
  integ: Integration;
  docId: string | null;
  canSend: boolean;
  canConfig: boolean;
  sendable: boolean;
  onChange: () => void;
}) {
  const [url, setUrl] = useState(integ.url ?? "");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [configOpen, setConfigOpen] = useState(false);

  const patch = async (body: object, ok: string) => {
    try {
      await api.patch(`/integrations/${integ.id}`, body);
      onChange();
      setMsg({ ok: true, text: ok });
    } catch (e) {
      setMsg({ ok: false, text: errMsg(e) });
    }
  };

  const send = async () => {
    try {
      await api.post(`/integrations/${integ.id}/send/${docId}`);
      setMsg({ ok: true, text: `Envoyé vers ${integ.name}` });
    } catch (e) {
      setMsg({ ok: false, text: errMsg(e) });
    }
    onChange(); // un échec figure aussi dans l'historique des envois
  };

  return (
    <div className="card-hover rounded-lg border border-slate-200 p-3 transition hover:border-blue-200">
      <div className="flex items-center justify-between">
        <p className="font-medium text-slate-900">{integ.name}</p>
        <span
          className={`rounded-full px-2 py-0.5 text-xs ${
            integ.enabled ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-500"
          }`}
        >
          {integ.enabled ? "Configurée" : "Non configurée"}
        </span>
      </div>
      {integ.enabled && integ.auto_send && <p className="mt-1 text-xs text-slate-500">Envoi automatique activé</p>}
      {canSend && (
        <button className="btn-primary mt-2 w-full" disabled={!sendable || !docId || !integ.enabled} onClick={send}>
          <Send size={16} /> Envoyer vers {integ.name}
        </button>
      )}
      {canConfig && (
        <button
          type="button"
          className="btn-secondary mt-2 w-full"
          aria-expanded={configOpen}
          onClick={() => setConfigOpen((open) => !open)}
        >
          <Settings size={15} />
          Configurer
          <ChevronDown size={15} className={`transition-transform ${configOpen ? "rotate-180" : ""}`} />
        </button>
      )}
      {/* Replié sans être démonté : une correspondance en cours de saisie n'est pas perdue */}
      {canConfig && (
        <div hidden={!configOpen}>
          <div className="mt-2 flex flex-col gap-2 sm:flex-row">
            <input
              className="input"
              placeholder="https://erp.exemple.com/api/documents"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
            <button
              className="btn-secondary"
              onClick={() => patch({ url, enabled: !!url }, "Configuration enregistrée")}
            >
              {integ.enabled ? "Mettre à jour" : "Activer"}
            </button>
            {integ.enabled && (
              <button
                className="btn-secondary"
                onClick={() => patch({ enabled: false, auto_send: false }, "Désactivée")}
              >
                Désactiver
              </button>
            )}
          </div>
          {integ.enabled && (
            <label className="mt-2 flex items-center gap-2 text-xs text-slate-600">
              <input
                type="checkbox"
                checked={integ.auto_send}
                onChange={(e) =>
                  patch(
                    { auto_send: e.target.checked },
                    e.target.checked ? "Envoi automatique activé" : "Envoi automatique désactivé",
                  )
                }
              />
              Envoyer automatiquement chaque document validé (webhook)
            </label>
          )}
          <MappingEditor integ={integ} onSaved={onChange} />
        </div>
      )}
      {msg && <p className={`mt-2 text-xs ${msg.ok ? "text-emerald-600" : "text-red-600"}`}>{msg.text}</p>}
    </div>
  );
}
