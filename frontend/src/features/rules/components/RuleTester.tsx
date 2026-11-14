import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, FileText, FlaskConical, ShieldCheck, UploadCloud } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import type { DocumentItem } from "@/features/documents/types";
import { humanize, STATUS_LABELS, typeLabel } from "@/shared/utils";
import { OUTCOMES, SEVERITIES } from "@/features/rules/labels";
import type { Rule, TestResult } from "@/features/rules/types";

/** Simulation d'une règle sur un document existant : le serveur applique le vrai moteur (check_rule) en lecture
 * seule. Le document, son statut et ses anomalies ne sont jamais modifiés. */
export function RuleTester({ rules, ruleId, onRule }: { rules: Rule[]; ruleId: string; onRule: (id: string) => void }) {
  const rule = rules.find((r) => r.id === ruleId) ?? null;
  const [docs, setDocs] = useState<DocumentItem[] | null>(null);
  const [docId, setDocId] = useState("");
  const [result, setResult] = useState<TestResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Documents compatibles : du type visé par la règle (tous types pour une règle « * »), avec des champs extraits
  useEffect(() => {
    setResult(null);
    setDocs(null);
    const params: Record<string, string | number> = { limit: 50 };
    if (rule && rule.doc_type !== "*") params.doc_type = rule.doc_type;
    api
      .get<DocumentItem[]>("/documents", { params })
      .then((r) => {
        const usable = r.data.filter((d) => !["uploaded", "processing", "erreur"].includes(d.status));
        setDocs(usable);
        setDocId((cur) => (usable.some((d) => d.id === cur) ? cur : (usable[0]?.id ?? "")));
      })
      .catch((e) => setError(errMsg(e)));
  }, [rule]);

  const run = async () => {
    if (!rule || !docId) return;
    setBusy(true);
    setError("");
    try {
      const r = await api.post<TestResult>("/rules/test", { rule_id: rule.id, document_id: docId });
      setResult(r.data);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  };

  const outcome = result ? OUTCOMES[result.outcome] : null;

  return (
    <section className="card flex h-full flex-col p-5">
      <h3 className="flex items-center gap-2 font-semibold text-slate-900">
        <span className="rounded-lg bg-violet-50 p-1.5 text-violet-600">
          <FlaskConical size={16} />
        </span>
        Tester une règle
      </h3>
      <p className="mt-1 text-sm text-slate-500">Vérifiez le fonctionnement d'une règle avant de l'activer.</p>

      <div className="mt-4 space-y-3">
        <label className="block">
          <span className="text-xs font-medium text-slate-600">Règle</span>
          <select className="input mt-1" value={ruleId} onChange={(e) => onRule(e.target.value)}>
            <option value="">Choisir une règle…</option>
            {rules.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
                {r.active ? "" : " (désactivée)"}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="text-xs font-medium text-slate-600">Document de test</span>
          <select
            className="input mt-1"
            value={docId}
            onChange={(e) => setDocId(e.target.value)}
            disabled={!rule || !docs?.length}
          >
            {!rule && <option value="">Choisissez d'abord une règle</option>}
            {rule && docs?.length === 0 && <option value="">Aucun document compatible</option>}
            {docs?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.filename} · {typeLabel(d.doc_type, d.doc_type_label)} · {STATUS_LABELS[d.status] ?? d.status}
              </option>
            ))}
          </select>
        </label>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link
            to="/upload"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-violet-700 hover:underline"
          >
            <UploadCloud size={14} />
            Importer un document de test
          </Link>
          <button
            type="button"
            className="btn-primary !bg-violet-600 hover:!bg-violet-700"
            disabled={!rule || !docId || busy}
            onClick={run}
          >
            {busy ? "Test en cours…" : "Lancer le test"}
            <ArrowRight size={15} />
          </button>
        </div>
      </div>

      {error && <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      {result && outcome && (
        <div className={`mt-4 rounded-xl border p-3 text-sm ${outcome.tone}`} aria-live="polite">
          <p className="font-semibold">{outcome.label}</p>
          <p className="mt-0.5">{result.explanation}</p>
          <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
            <dt className="opacity-70">Règle</dt>
            <dd>{result.rule}</dd>
            <dt className="opacity-70">Champ contrôlé</dt>
            <dd>{humanize(result.field)}</dd>
            <dt className="opacity-70">Valeur trouvée</dt>
            <dd className="font-mono">{result.found ?? "— (absente)"}</dd>
            <dt className="opacity-70">Attendu</dt>
            <dd>{result.expected}</dd>
            <dt className="opacity-70">Document</dt>
            <dd className="flex items-center gap-1">
              <FileText size={12} />
              <Link to={`/documents/${result.document.id}`} className="underline">
                {result.document.filename}
              </Link>
            </dd>
          </dl>
          {result.anomaly && (
            <p className="mt-2 text-xs">
              En traitement réel, une anomalie de gravité{" "}
              <b>{SEVERITIES[result.anomaly.severity].label.toLowerCase()}</b> serait levée : « {result.anomaly.message}{" "}
              »
            </p>
          )}
          <p className="mt-2 flex items-center gap-1 text-[11px] opacity-70">
            <ShieldCheck size={12} />
            Simulation : le document, son statut et ses anomalies n'ont pas été modifiés.
          </p>
        </div>
      )}
    </section>
  );
}
