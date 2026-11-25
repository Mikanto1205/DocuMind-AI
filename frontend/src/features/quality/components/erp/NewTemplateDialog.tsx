import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";
import { api, errDetail } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import { typeLabel } from "@/shared/utils";
import type { ErpId, ErpTemplate, ErpTemplatesData } from "@/features/integrations/types";

/** Création d'un modèle : vierge (champs du connecteur à compléter) ou copie d'un modèle existant. */
export function NewTemplateDialog({
  data,
  copyFrom,
  onCreated,
  onClose,
}: {
  data: ErpTemplatesData;
  copyFrom?: ErpTemplate;
  onCreated: (t: ErpTemplate) => void;
  onClose: () => void;
}) {
  const [name, setName] = useState(copyFrom ? `${copyFrom.name} (copie)` : "");
  const [erp, setErp] = useState<ErpId>(copyFrom?.erp ?? "odoo");
  const [docType, setDocType] = useState(copyFrom?.doc_type ?? "facture");
  const [source, setSource] = useState(copyFrom?.id ?? "");
  const [description, setDescription] = useState(copyFrom?.description ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ message: string; errors: string[] } | null>(null);
  const copies = data.templates.filter((t) => t.erp === erp);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api.post<ErpTemplate>("/quality/erp-templates", {
        name: name.trim(),
        erp,
        doc_type: docType,
        description: description.trim() || null,
        copy_from: source || null,
      });
      onCreated(r.data);
    } catch (x) {
      setError(errDetail(x));
      setBusy(false);
    }
  };

  return (
    <Dialog title={copyFrom ? "Dupliquer le modèle" : "Nouveau modèle ERP"} onClose={onClose} width="max-w-lg">
      <form onSubmit={submit} className="space-y-3 text-sm">
        <label className="block">
          <span className="font-medium text-slate-700">Nom du modèle</span>
          <input
            className="input mt-1"
            value={name}
            onChange={(e) => setName(e.target.value)}
            minLength={2}
            maxLength={120}
            required
          />
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="font-medium text-slate-700">Logiciel ERP</span>
            <select
              className="input mt-1"
              value={erp}
              disabled={!!copyFrom}
              onChange={(e) => {
                setErp(e.target.value as ErpId);
                setSource("");
              }}
            >
              {data.erps.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.label}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="font-medium text-slate-700">Type de document</span>
            <select className="input mt-1" value={docType} onChange={(e) => setDocType(e.target.value)}>
              {data.doc_types.map((t) => (
                <option key={t} value={t}>
                  {typeLabel(t)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="block">
          <span className="font-medium text-slate-700">Point de départ</span>
          <select className="input mt-1" value={source} onChange={(e) => setSource(e.target.value)}>
            <option value="">{erp === "generique" ? "Modèle vide" : "Champs du connecteur, à compléter"}</option>
            {copies.map((t) => (
              <option key={t.id} value={t.id}>
                Copie de « {t.name} »
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="font-medium text-slate-700">Description (facultatif)</span>
          <textarea
            className="input mt-1 min-h-16"
            value={description}
            maxLength={1000}
            onChange={(e) => setDescription(e.target.value)}
          />
        </label>
        {error && (
          <div role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-red-800">
            <p>{error.message}</p>
            {error.errors.length > 0 && (
              <ul className="mt-1 list-inside list-disc">
                {error.errors.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
            )}
          </div>
        )}
        <div className="flex justify-end gap-2 border-t border-slate-100 pt-3">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Annuler
          </button>
          <button className="btn-primary" disabled={busy || name.trim().length < 2}>
            {busy && <Loader2 size={16} className="animate-spin" aria-hidden />}
            Créer le modèle
          </button>
        </div>
      </form>
    </Dialog>
  );
}
