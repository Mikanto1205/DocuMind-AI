import { useState } from "react";
import { ScanSearch } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import { typeLabel } from "@/shared/utils";

interface Candidate {
  id: string;
  filename: string;
  doc_type: string;
  doc_type_label: string | null;
  analysis: string | null;
}

/** Analyse d'un document déjà présent dans DocuMind, sans réimport. La classification décide s'il est contractuel. */
export function AnalyzeExisting({ onDone }: { onDone: () => Promise<void> | void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="btn-primary !py-2 text-sm" onClick={() => setOpen(true)}>
        <ScanSearch size={16} aria-hidden />
        Analyser un document
      </button>
      {open && <Picker onClose={() => setOpen(false)} onDone={onDone} />}
    </>
  );
}

function Picker({ onClose, onDone }: { onClose: () => void; onDone: () => Promise<void> | void }) {
  const { data, loading, error } = useFetch<Candidate[]>("/contracts/candidates");
  const [pick, setPick] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ tone: string; text: string } | null>(null);

  const run = async () => {
    setBusy(true);
    setResult(null);
    try {
      const r = await api.post<{ kind: string; label: string; reason: string }>(`/contracts/${pick}/analyze`, {
        use_ai: false,
      });
      const contractual = r.data.kind !== "non_contractuel";
      setResult({
        tone: contractual ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-800",
        text: contractual
          ? `Analysé : ${r.data.label}. ${r.data.reason}`
          : `Non analysé comme contrat : ${r.data.reason}`,
      });
      await onDone();
    } catch (e) {
      setResult({ tone: "bg-red-50 text-red-700", text: errMsg(e) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog title="Analyser un document existant" onClose={onClose}>
      <p className="text-sm text-slate-600">
        Choisissez un document déjà traité. Les factures, reçus, bons de commande et de livraison ne sont pas proposés :
        ils relèvent de leurs propres modules.
      </p>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      <select
        className="input mt-3"
        value={pick}
        onChange={(e) => setPick(e.target.value)}
        aria-label="Document à analyser"
        disabled={loading || !data?.length}
      >
        <option value="">
          {loading ? "Chargement…" : data?.length ? "Choisir un document…" : "Aucun document disponible"}
        </option>
        {data?.map((d) => (
          <option key={d.id} value={d.id}>
            {d.filename} · {typeLabel(d.doc_type, d.doc_type_label)}
            {d.analysis === "principal" || d.analysis === "complementaire" ? " (déjà analysé)" : ""}
          </option>
        ))}
      </select>
      {result && (
        <p className={`mt-3 rounded-lg px-3 py-2 text-sm ${result.tone}`} role="status">
          {result.text}
        </p>
      )}
      <div className="mt-4 flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={onClose}>
          Fermer
        </button>
        <button type="button" className="btn-primary" onClick={run} disabled={!pick || busy}>
          {busy ? "Analyse…" : "Analyser"}
        </button>
      </div>
    </Dialog>
  );
}
