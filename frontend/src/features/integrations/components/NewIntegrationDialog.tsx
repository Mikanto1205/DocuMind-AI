import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import type { Integration } from "@/features/integrations/types";

const KINDS = [
  ["odoo", "Odoo", "Facture fournisseur par l'API XML-RPC d'Odoo"],
  ["dolibarr", "Dolibarr", "Facture fournisseur par l'API REST de Dolibarr"],
  ["erp", "ERP (JSON)", "Envoi HTTP d'un objet JSON à votre ERP"],
  ["crm", "CRM (JSON)", "Envoi HTTP d'un objet JSON à votre CRM"],
  ["webhook", "Webhook (JSON)", "Envoi HTTP vers toute adresse de réception"],
] as const;

/** Nouvelle connexion : créée inactive, à configurer (adresse, accès) puis à tester avant activation. */
export function NewIntegrationDialog({
  onCreated,
  onClose,
}: {
  onCreated: (i: Integration) => void;
  onClose: () => void;
}) {
  const [kind, setKind] = useState<string>("odoo");
  const [name, setName] = useState("Odoo");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      onCreated((await api.post<Integration>("/integrations", { name: name.trim(), kind })).data);
    } catch (x) {
      setError(errMsg(x));
      setBusy(false);
    }
  };
  return (
    <Dialog title="Nouvelle connexion" onClose={onClose} width="max-w-lg">
      <form onSubmit={submit} className="space-y-3 text-sm">
        <fieldset className="space-y-1.5">
          <legend className="mb-1 font-medium text-slate-700">Système cible</legend>
          {KINDS.map(([k, label, help]) => (
            <label
              key={k}
              className={`flex cursor-pointer gap-3 rounded-xl border p-2.5 ${kind === k ? "border-blue-500 bg-blue-50/60" : "border-slate-200 hover:bg-slate-50"}`}
            >
              <input
                type="radio"
                name="kind"
                className="mt-1"
                checked={kind === k}
                onChange={() => {
                  if (KINDS.some(([, l]) => l === name) || !name.trim()) setName(label);
                  setKind(k);
                }}
              />
              <span>
                <span className="block font-medium text-slate-900">{label}</span>
                <span className="text-slate-600">{help}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <label className="block">
          <span className="font-medium text-slate-700">Nom de la connexion</span>
          <input
            className="input mt-1"
            value={name}
            onChange={(e) => setName(e.target.value)}
            minLength={2}
            maxLength={80}
            required
          />
        </label>
        {error && (
          <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-red-800">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2 border-t border-slate-100 pt-3">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Annuler
          </button>
          <button className="btn-primary" disabled={busy || name.trim().length < 2}>
            {busy && <Loader2 size={16} className="animate-spin" aria-hidden />}
            Créer et configurer
          </button>
        </div>
      </form>
    </Dialog>
  );
}
