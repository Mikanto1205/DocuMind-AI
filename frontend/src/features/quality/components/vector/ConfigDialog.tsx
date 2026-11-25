import { useState, type FormEvent } from "react";
import { CheckCircle2, Loader2, PlugZap, XCircle } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import type { EmbedProvider, VectorStatus } from "@/features/quality/types";

type TestResult = { ok: boolean; error: string | null; dimension: number | null; latency_ms?: number };

/** Configuration du fournisseur d'embeddings (distinct de Groq). La connexion est testée réellement ; la
 * configuration n'est enregistrée que si le test réussit. La clé API n'est jamais réaffichée. */
export function ConfigDialog({
  current,
  onSaved,
  onClose,
}: {
  current: VectorStatus["config"];
  onSaved: (message: string) => void;
  onClose: () => void;
}) {
  const providers = useFetch<EmbedProvider[]>("/quality/vector/providers");
  const [provider, setProvider] = useState(current?.source === "organisation" ? current.provider : "openai");
  const [baseUrl, setBaseUrl] = useState(current?.source === "organisation" ? current.base_url : "");
  const [model, setModel] = useState(current?.source === "organisation" ? current.model : "");
  const [apiKey, setApiKey] = useState("");
  const [test, setTest] = useState<TestResult | null>(null);
  const [busy, setBusy] = useState<"test" | "save" | null>(null);
  const [error, setError] = useState("");
  const p = providers.data?.find((x) => x.id === provider);
  const url = baseUrl || p?.base_url || "";
  const hasStoredKey = !!current?.has_api_key && current.source === "organisation" && current.provider === provider;
  const body = () => ({ provider, base_url: url, model: model.trim(), api_key: apiKey.trim() || null });
  const knownDim = p?.models[model.trim()];
  const willChangeIndex =
    !!current && (current.model !== model.trim() || (test?.dimension && test.dimension !== current.dimension));

  const choose = (id: string) => {
    const next = providers.data?.find((x) => x.id === id);
    setProvider(id);
    setBaseUrl(next?.base_url ?? "");
    setModel(Object.keys(next?.models ?? {})[0] ?? "");
    setTest(null);
  };
  const runTest = async () => {
    setBusy("test");
    setError("");
    try {
      setTest((await api.post<TestResult>("/quality/vector/test", body())).data);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(null);
    }
  };
  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy("save");
    setError("");
    try {
      const r = await api.put<TestResult & { reindex_required: boolean }>("/quality/vector/config", body());
      onSaved(
        r.data.reindex_required
          ? `Configuration enregistrée (dimension ${r.data.dimension}). Lancez une indexation pour construire l'index de ce modèle.`
          : "Configuration enregistrée.",
      );
    } catch (x) {
      setError(errMsg(x));
    } finally {
      setBusy(null);
    }
  };

  return (
    <Dialog title="Configuration des embeddings" onClose={onClose} width="max-w-xl">
      <form onSubmit={save} className="space-y-4 text-sm">
        <p className="rounded-lg bg-blue-50 px-3 py-2 text-blue-900">
          Le fournisseur d'embeddings transforme les textes en vecteurs pour retrouver les passages pertinents. Il est
          distinct de Groq, qui continue de rédiger les réponses de l'assistant.
        </p>
        <label className="block">
          <span className="font-medium text-slate-700">Fournisseur</span>
          <select className="input mt-1" value={provider} onChange={(e) => choose(e.target.value)}>
            {providers.data?.map((x) => (
              <option key={x.id} value={x.id}>
                {x.label}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="font-medium text-slate-700">Adresse du service (compatible OpenAI)</span>
          <input
            className="input mt-1 font-mono"
            value={url}
            onChange={(e) => {
              setBaseUrl(e.target.value);
              setTest(null);
            }}
            placeholder="https://…/v1"
            required
          />
        </label>
        <label className="block">
          <span className="font-medium text-slate-700">Modèle</span>
          <input
            className="input mt-1 font-mono"
            list="embed-models"
            value={model}
            onChange={(e) => {
              setModel(e.target.value);
              setTest(null);
            }}
            required
          />
          <datalist id="embed-models">
            {Object.entries(p?.models ?? {}).map(([m, d]) => (
              <option key={m} value={m}>
                {d} dimensions
              </option>
            ))}
          </datalist>
          {knownDim && (
            <span className="mt-1 block text-xs text-slate-600">
              Dimension annoncée : {knownDim} (confirmée par le test).
            </span>
          )}
        </label>
        {(p?.needs_key || provider === "compatible") && (
          <label className="block">
            <span className="font-medium text-slate-700">
              Clé API {p?.needs_key ? "" : "(si le service en exige une)"}
            </span>
            <input
              className="input mt-1"
              type="password"
              autoComplete="off"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={hasStoredKey ? "Clé enregistrée (laisser vide pour la conserver)" : "sk-…"}
            />
            <span className="mt-1 block text-xs text-slate-600">
              Chiffrée en base, jamais réaffichée ni journalisée.
            </span>
          </label>
        )}
        {!current?.local && provider !== "ollama" && (
          <p className="text-xs text-slate-600">
            Fournisseur externe : les documents que DocuMind garde en local (CV, mentions sensibles) ne lui seront pas
            envoyés et resteront hors de l'index.
          </p>
        )}

        {test && (
          <p
            role="status"
            className={`flex items-start gap-2 rounded-lg px-3 py-2 ${test.ok ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-800"}`}
          >
            {test.ok ? (
              <CheckCircle2 size={16} className="mt-0.5 shrink-0" aria-hidden />
            ) : (
              <XCircle size={16} className="mt-0.5 shrink-0" aria-hidden />
            )}
            {test.ok
              ? `Connexion réussie : vecteurs de ${test.dimension} dimensions (${test.latency_ms} ms).`
              : test.error}
          </p>
        )}
        {test?.ok && willChangeIndex && (
          <p className="rounded-lg bg-amber-50 px-3 py-2 text-amber-900">
            Nouveau modèle : un nouvel index sera construit à la prochaine indexation. L'index actuel est conservé et ne
            sera retiré que par « Nettoyer l'index ».
          </p>
        )}
        {error && (
          <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-red-800">
            {error}
          </p>
        )}

        <div className="flex flex-wrap justify-between gap-2 border-t border-slate-100 pt-4">
          <button type="button" className="btn-secondary" onClick={runTest} disabled={!!busy || !url || !model.trim()}>
            {busy === "test" ? (
              <Loader2 size={16} className="animate-spin" aria-hidden />
            ) : (
              <PlugZap size={16} aria-hidden />
            )}
            Tester la connexion
          </button>
          <div className="flex gap-2">
            <button type="button" className="btn-secondary" onClick={onClose}>
              Annuler
            </button>
            <button className="btn-primary" disabled={!!busy || !url || !model.trim()}>
              {busy === "save" && <Loader2 size={16} className="animate-spin" aria-hidden />}
              Tester et enregistrer
            </button>
          </div>
        </div>
      </form>
    </Dialog>
  );
}
