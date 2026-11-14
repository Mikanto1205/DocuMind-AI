import { useState } from "react";
import { Download } from "lucide-react";
import { downloadBlob } from "@/shared/api/client";
import { Notice } from "@/features/quality/components/Notice";
import { useAct } from "@/features/quality/hooks/useAct";

export function FinetuneTab() {
  const [corrected, setCorrected] = useState(true);
  const [iban, setIban] = useState(false);
  const [msg, act] = useAct();
  return (
    <div className="card space-y-3 p-4">
      <h3 className="font-semibold text-slate-900">Export des corrections pour fine-tuning</h3>
      <p className="text-sm text-slate-600">
        Fichier JSONL (messages système, utilisateur, assistant) prêt pour un fine-tuning externe. Ce n'est pas un
        réentraînement automatique : après l'entraînement, testez le nouveau modèle dans l'onglet « Jeu de référence »
        avant de l'adopter.
      </p>
      <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
        Le fichier contient des données personnelles issues de vos documents (RGPD) : stockez-le chiffré et ne le
        transmettez qu'à un prestataire habilité.
      </p>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={corrected} onChange={(e) => setCorrected(e.target.checked)} />
        Uniquement les documents corrigés par un humain
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={iban} onChange={(e) => setIban(e.target.checked)} />
        Inclure les IBAN (déconseillé)
      </label>
      <button
        className="btn-primary"
        onClick={() =>
          act(
            () =>
              downloadBlob("/quality/finetune-export", "documind_finetune.jsonl", {
                corrected_only: corrected,
                include_iban: iban,
              }),
            "Export téléchargé",
          )
        }
      >
        <Download size={16} />
        Télécharger le JSONL
      </button>
      <Notice msg={msg} />
    </div>
  );
}
