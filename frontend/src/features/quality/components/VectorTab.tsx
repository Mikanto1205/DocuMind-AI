import { RefreshCw } from "lucide-react";
import { useFetch } from "@/shared/hooks/useFetch";
import { api } from "@/shared/api/client";
import type { VectorStatus } from "@/features/quality/types";
import { Notice } from "@/features/quality/components/Notice";
import { useAct } from "@/features/quality/hooks/useAct";

export function VectorTab() {
  const { data, reload } = useFetch<VectorStatus>("/quality/vector", undefined, (s) => s.running);
  const [msg, act] = useAct();
  if (!data) return <div className="shimmer h-24 rounded-xl" />;
  if (!data.enabled) {
    return (
      <div className="card space-y-3 p-4">
        <h3 className="font-semibold text-slate-900">Recherche vectorielle de l'assistant</h3>
        <p className="text-sm text-amber-700">
          Désactivée : Groq ne propose pas d'embeddings. L'assistant retrouve les documents par mots-clés.
        </p>
      </div>
    );
  }
  return (
    <div className="card space-y-3 p-4">
      <h3 className="font-semibold text-slate-900">Recherche vectorielle de l'assistant</h3>
      <p className="text-sm text-slate-600">
        Modèle d'embedding : <b>{data.model}</b>
      </p>
      <p className="text-sm text-slate-600">
        Documents indexés :{" "}
        <b className="tabular-nums">
          {data.indexed}/{data.eligible}
        </b>
        {data.running && " · indexation en cours…"}
      </p>
      <button
        className="btn-secondary"
        disabled={data.running}
        onClick={() =>
          act(async () => {
            await api.post("/quality/vector/reindex");
            await reload();
          }, "Indexation lancée")
        }
      >
        <RefreshCw size={16} />
        Indexer / réindexer
      </button>
      <Notice msg={msg} />
    </div>
  );
}
