import { useState } from "react";
import { Download, RefreshCw, ShieldCheck } from "lucide-react";
import { useFetch } from "@/shared/hooks/useFetch";
import { api, downloadBlob } from "@/shared/api/client";
import type { IntegrityReport } from "@/features/quality/types";
import { fmtDate } from "@/shared/utils";
import { Notice } from "@/features/quality/components/Notice";
import { useAct } from "@/features/quality/hooks/useAct";

export function IntegrityTab({ admin }: { admin: boolean }) {
  const { data, loading, error, reload } = useFetch<IntegrityReport>("/integrity/verify");
  const [eid, setEid] = useState("");
  const [proof, setProof] = useState<unknown>(null);
  const [msg, act] = useAct();
  if (loading && !data) return <div className="shimmer h-24 rounded-xl" />;
  if (error || !data) return <p className="text-red-600">{error}</p>;
  return (
    <div className="space-y-4">
      <div
        className={`rounded-xl border px-4 py-3 text-sm ${data.ok ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-red-300 bg-red-50 text-red-800"}`}
      >
        <p className="font-semibold">{data.ok ? "Journal d'audit intègre" : "Anomalie d'intégrité détectée"}</p>
        {data.problems.map((p) => (
          <p key={p}>• {p}</p>
        ))}
        <p className="mt-1 text-xs">
          {data.entries} entrées · {data.seals} scellés · {data.unsealed} entrée(s) non encore scellée(s) (scellement
          automatique toutes les 5 minutes)
        </p>
      </div>
      <div className="card space-y-2 p-4 text-sm">
        <p>
          <b>Clé publique de signature</b> (à conserver par l'auditeur, par un autre canal) :
        </p>
        <p className="break-all font-mono text-xs">{data.public_key}</p>
        {!!data.retired_keys?.length && (
          <p className="break-all text-xs text-slate-500">
            Anciennes clés encore reconnues : <span className="font-mono">{data.retired_keys.join(", ")}</span>
          </p>
        )}
        {data.last_seal && (
          <p className="break-all text-xs text-slate-500">
            Dernier scellé n°{data.last_seal.id} ({fmtDate(data.last_seal.created_at)}) · racine de Merkle{" "}
            {data.last_seal.merkle_root}
          </p>
        )}
        <div className="flex flex-wrap gap-2 pt-1">
          <button className="btn-secondary" onClick={() => reload()}>
            <RefreshCw size={16} />
            Revérifier
          </button>
          {admin && (
            <button
              className="btn-secondary"
              onClick={() =>
                act(async () => {
                  await api.post("/integrity/seal");
                  await reload();
                }, "Journal scellé")
              }
            >
              <ShieldCheck size={16} />
              Sceller maintenant
            </button>
          )}
          <button
            className="btn-primary"
            onClick={() =>
              act(() => downloadBlob("/integrity/export", "documind_audit_export.json"), "Export téléchargé")
            }
          >
            <Download size={16} />
            Export signé
          </button>
        </div>
        <p className="text-xs text-slate-400">
          Vérification hors ligne : <code>python tools/verify_audit_export.py documind_audit_export.json</code>
        </p>
      </div>
      <div className="card space-y-2 p-4">
        <h3 className="font-semibold text-slate-900">Preuve d'inclusion d'une entrée</h3>
        <div className="flex gap-2">
          <input
            className="input"
            inputMode="numeric"
            placeholder="N° d'entrée d'audit"
            value={eid}
            onChange={(e) => setEid(e.target.value)}
          />
          <button
            className="btn-secondary shrink-0"
            disabled={!eid}
            onClick={() => act(async () => setProof((await api.get(`/integrity/proof/${eid}`)).data), "Preuve générée")}
          >
            Générer
          </button>
        </div>
        {!!proof && (
          <pre className="max-h-64 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-emerald-300">
            {JSON.stringify(proof, null, 2)}
          </pre>
        )}
      </div>
      <Notice msg={msg} />
    </div>
  );
}
