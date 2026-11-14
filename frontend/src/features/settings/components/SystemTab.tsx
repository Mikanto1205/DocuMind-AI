import { useState, type ReactNode } from "react";
import { CheckCircle2, Loader2, Play, XCircle } from "lucide-react";
import { useFetch } from "@/shared/hooks/useFetch";
import { api, errMsg } from "@/shared/api/client";
import { typeLabel } from "@/shared/utils";

const LLM_MODES = {
  actif: "Envoi actif",
  simulation: "Simulation : envois tracés, rien ne part",
  coupe: "Envoi coupé : traitement local uniquement",
};

interface Sys {
  database: { ok: boolean; error?: string };
  llm: {
    ok: boolean;
    error?: string;
    configured_model?: string;
    model_available?: boolean;
    mode?: keyof typeof LLM_MODES;
    allowed_types?: string[];
    mask_names?: boolean;
  };
  tesseract: { ok: boolean; error?: string; version?: string; languages?: string[] };
}
interface SelfTest {
  ocr: { ok: boolean; seconds?: number; text?: string; error?: string };
  llm: { ok: boolean; seconds?: number; model?: string; result?: unknown; error?: string };
}

function Row({ ok, title, children }: { ok: boolean; title: string; children: ReactNode }) {
  return (
    <div className="card flex items-start gap-3 p-4">
      {ok ? <CheckCircle2 className="shrink-0 text-emerald-500" /> : <XCircle className="shrink-0 text-red-500" />}
      <div className="min-w-0 text-sm">
        <p className="font-semibold text-slate-900">{title}</p>
        <div className="mt-1 text-slate-600">{children}</div>
      </div>
    </div>
  );
}

export default function SystemTab() {
  const { data, loading } = useFetch<Sys>("/system");
  const [test, setTest] = useState<SelfTest | null>(null);
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState("");

  const runTest = async () => {
    setRunning(true);
    setErr("");
    setTest(null);
    try {
      setTest((await api.post<SelfTest>("/system/self-test")).data);
    } catch (e) {
      setErr(errMsg(e));
    } finally {
      setRunning(false);
    }
  };

  if (loading || !data) return <div className="shimmer h-24 rounded-xl" />;
  const { database: db, llm, tesseract: t } = data;

  return (
    <div className="space-y-5">
      <div className="grid gap-4 lg:grid-cols-3">
        <Row ok={db.ok} title="PostgreSQL">
          {db.ok ? "Connecté" : db.error}
        </Row>
        <Row ok={llm.ok && !!llm.model_available} title="Groq (IA externe)">
          {llm.ok ? (
            <>
              <p>
                Modèle : {llm.configured_model} —{" "}
                {llm.model_available ? "disponible ✔" : "NON disponible chez Groq (vérifier GROQ_MODEL)"}
              </p>
              {llm.mode && <p className="font-medium">{LLM_MODES[llm.mode]}</p>}
              <p className="text-xs text-slate-400">
                Partent vers ce service : {llm.allowed_types?.map((t) => typeLabel(t)).join(", ")}. IBAN, e-mails et
                téléphones sont masqués
                {llm.mask_names ? ", ainsi que les noms de personnes" : " ; les noms de personnes ne le sont pas"}.
              </p>
            </>
          ) : (
            llm.error
          )}
        </Row>
        <Row ok={t.ok} title="Tesseract (OCR)">
          {t.ok ? (
            <>
              <p>Version {t.version}</p>
              <p className="text-xs text-slate-400">Langues : {t.languages?.join(", ")}</p>
            </>
          ) : (
            t.error
          )}
        </Row>
      </div>

      <div className="card space-y-4 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="font-semibold text-slate-900">Auto-test de la chaîne OCR + IA</h3>
            <p className="text-xs text-slate-500">
              Lit une image générée avec Tesseract, puis interroge Groq sur une facture d'exemple.
            </p>
          </div>
          <button className="btn-primary" disabled={running} onClick={runTest}>
            {running ? <Loader2 size={16} className="animate-spin" /> : <Play size={16} />}
            {running ? "Test en cours…" : "Lancer le test"}
          </button>
        </div>

        {running && (
          <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
            <div className="progress-stripes h-full w-2/3 rounded-full" />
          </div>
        )}
        {err && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{err}</p>}

        {test && (
          <div className="stagger grid gap-4 lg:grid-cols-2">
            <Row ok={test.ocr.ok} title="OCR Tesseract">
              {test.ocr.error ?? (
                <>
                  <p>
                    {test.ocr.ok ? "Texte reconnu" : "Texte non reconnu"} en {test.ocr.seconds} s
                  </p>
                  <pre className="mt-1 whitespace-pre-wrap rounded bg-slate-50 p-2 text-xs">{test.ocr.text}</pre>
                </>
              )}
            </Row>
            <Row ok={test.llm.ok} title="IA Groq">
              {test.llm.error ?? (
                <>
                  <p>
                    {test.llm.ok ? "Champs extraits" : "Aucun champ extrait"} en {test.llm.seconds} s ({test.llm.model})
                  </p>
                  <pre className="mt-1 max-h-48 overflow-auto rounded bg-slate-900 p-2 text-xs text-emerald-300">
                    {JSON.stringify(test.llm.result, null, 2)}
                  </pre>
                </>
              )}
            </Row>
          </div>
        )}
      </div>
    </div>
  );
}
