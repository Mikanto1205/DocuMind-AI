import { useState } from "react";
import { useFetch } from "@/shared/hooks/useFetch";
import { api } from "@/shared/api/client";
import type { ErpTemplates } from "@/features/quality/types";
import { Notice } from "@/features/quality/components/Notice";
import { useAct } from "@/features/quality/hooks/useAct";

export function ErpTab({ admin }: { admin: boolean }) {
  const { data } = useFetch<ErpTemplates>("/quality/erp-templates");
  const [integ, setInteg] = useState("");
  const [tpl, setTpl] = useState("");
  const [msg, act] = useAct();
  const chosen = data?.templates.find((t) => t.id === tpl);
  return (
    <div className="card space-y-3 p-4">
      <h3 className="font-semibold text-slate-900">Modèles de mapping ERP</h3>
      <p className="text-xs text-slate-500">
        Modèles indicatifs : vérifiez-les avec la documentation de votre version de l'ERP. Le mapping appliqué reste
        modifiable dans « Données & intégrations ».
      </p>
      <div className="flex flex-col gap-2 sm:flex-row">
        <select className="input" value={integ} onChange={(e) => setInteg(e.target.value)} aria-label="Intégration">
          <option value="">Intégration cible…</option>
          {data?.integrations.map((i) => (
            <option key={i.id} value={i.id}>
              {i.name} ({i.kind})
            </option>
          ))}
        </select>
        <select className="input" value={tpl} onChange={(e) => setTpl(e.target.value)} aria-label="Modèle">
          <option value="">Modèle…</option>
          {data?.templates.map((t) => (
            <option key={t.id} value={t.id}>
              {t.label}
            </option>
          ))}
        </select>
      </div>
      {chosen && (
        <div className="animate-fade rounded-lg bg-slate-50 p-3 text-xs">
          <p className="mb-2 text-amber-700">{chosen.note}</p>
          <ul className="space-y-0.5 font-mono">
            {Object.entries(chosen.mapping).map(([t, s]) => (
              <li key={t}>
                {t} ← {s}
              </li>
            ))}
          </ul>
        </div>
      )}
      {admin ? (
        <button
          className="btn-primary"
          disabled={!integ || !tpl}
          onClick={() =>
            act(
              () => api.post("/quality/erp-templates/apply", { integration_id: integ, template: tpl }),
              "Modèle appliqué",
            )
          }
        >
          Appliquer à l'intégration
        </button>
      ) : (
        <p className="text-xs text-slate-400">Application réservée à l'administrateur.</p>
      )}
      <Notice msg={msg} />
    </div>
  );
}
