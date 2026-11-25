import { useState, type FormEvent, type ReactNode } from "react";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  CalendarDays,
  CheckCircle2,
  Eye,
  FileText,
  Info,
  Loader2,
  Minus,
  Play,
  Scale,
  ShieldCheck,
  Target,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import type { ConfigView, EvaluationOverview, RunMode } from "@/features/quality/types";
import { ComparisonDetail } from "@/features/quality/components/evaluation/ComparisonDetail";
import { EvaluationHistory } from "@/features/quality/components/evaluation/EvaluationHistory";
import { ReferenceDialog, RunDetailDialog } from "@/features/quality/components/evaluation/RunDialogs";
import { COMPARISON, fmtDateTime, pct, pts } from "@/features/quality/components/evaluation/format";

const MODES: [RunMode, string, string][] = [
  ["heuristique", "Heuristique (rapide)", "Règles locales seules, instantané, sans Groq."],
  [
    "complet",
    "Complet (avec Groq)",
    "Extraction Groq sans exemples : consomme le quota. Indiquez un modèle pour le tester.",
  ],
  ["apprentissage", "Apprentissage (exemples)", "Groq avec les exemples validés jusqu'à maintenant."],
];

function Delta({ v, inverse = false }: { v: number | null; inverse?: boolean }) {
  if (v === null) return <span className="text-xs text-slate-400">Évolution n/d</span>;
  const good = inverse ? v < 0 : v > 0;
  const Icon = v === 0 ? Minus : v > 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <span
      className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-xs font-semibold ${v === 0 ? "bg-slate-100 text-slate-600" : good ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}
      title="Écart avec l'évaluation précédente du même mode"
    >
      <Icon size={13} />
      {pts(v)}
    </span>
  );
}

function Stat({
  icon: Icon,
  tone,
  value,
  label,
  extra,
}: {
  icon: LucideIcon;
  tone: string;
  value: string;
  label: string;
  extra?: ReactNode;
}) {
  return (
    <div className="card flex items-center gap-4 p-4">
      <span className={`rounded-full p-3 ${tone}`}>
        <Icon size={24} />
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-2xl font-bold tabular-nums text-slate-900">{value}</p>
        <p className="text-sm text-slate-600">{label}</p>
      </div>
      {extra}
    </div>
  );
}

function ConfigCard({
  title,
  dot,
  config,
  footer,
}: {
  title: string;
  dot: string;
  config: ConfigView | null;
  footer?: ReactNode;
}) {
  const run = config?.run;
  const bar = run?.precision ?? 0;
  return (
    <div className="flex min-w-0 flex-1 flex-col overflow-hidden rounded-xl border border-slate-200 bg-white">
      <p className="flex items-center gap-2 bg-slate-50 px-4 py-2.5 font-semibold text-slate-800">
        <span className={`h-2.5 w-2.5 rounded-full ${dot}`} />
        {title}
      </p>
      {!config ? (
        <p className="flex-1 p-4 text-sm text-slate-500">Aucune évaluation candidate : lancez-en une ci-dessous.</p>
      ) : (
        <dl className="grid flex-1 grid-cols-[auto_1fr] gap-x-4 gap-y-2 px-4 py-3 text-sm">
          <dt className="text-slate-500">Fournisseur IA</dt>
          <dd className="text-slate-800">{config.provider}</dd>
          <dt className="text-slate-500">Modèle</dt>
          <dd className="break-all text-slate-800">{config.model ?? "—"}</dd>
          <dt className="text-slate-500">Prompt</dt>
          <dd className="font-mono text-xs text-slate-800" title="Empreinte des consignes envoyées au modèle">
            {config.prompt_version ?? "—"}
          </dd>
          <dt className="text-slate-500">Règles d'extraction</dt>
          <dd className="text-slate-800">{config.extraction_rules}</dd>
        </dl>
      )}
      <div className="border-t border-slate-100 px-4 py-3">
        <p className="flex items-baseline gap-2">
          <span className="text-2xl font-bold tabular-nums text-slate-900">{pct(run?.precision)}</span>
          <span className="text-xs text-slate-500">Précision des champs</span>
        </p>
        <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
          <div className={`h-full rounded-full ${dot}`} style={{ width: `${bar}%` }} />
        </div>
        <p className="mt-1.5 text-[11px] text-slate-400">
          {run
            ? `${run.mode_label} · ${fmtDateTime(run.started_at)} · ${run.done}/${run.total} documents`
            : "Aucune évaluation de cette configuration"}
        </p>
        {footer}
      </div>
    </div>
  );
}

/** Évaluations et validation avant adoption : configuration en production vs candidate, sur le jeu de référence,
 * puis décision (adopter, refuser). Toutes les valeurs viennent du serveur ; l'adoption change réellement le
 * modèle utilisé par l'extraction (configuration active du tenant). */
export function EvaluationModule({
  manage,
  admin,
  refreshKey,
}: {
  manage: boolean;
  admin: boolean;
  refreshKey: number;
}) {
  const [candidate, setCandidate] = useState("");
  const [version, setVersion] = useState(0);
  const params: Record<string, string | number> = { v: version + refreshKey };
  if (candidate) params.candidate = candidate;
  const ov = useFetch<EvaluationOverview>("/quality/evaluation", params, (o) => !!o.running);
  const [mode, setMode] = useState<RunMode>("heuristique");
  const [model, setModel] = useState("");
  const [launching, setLaunching] = useState(false);
  const [notice, setNotice] = useState<{ text: string; error?: boolean } | null>(null);
  const [showCompare, setShowCompare] = useState(false);
  const [detail, setDetail] = useState<string | null>(null);
  const [reference, setReference] = useState<string | null>(null);
  const [adopting, setAdopting] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const refresh = () => setVersion((v) => v + 1);
  const o = ov.data;

  const launch = async (e: FormEvent) => {
    e.preventDefault();
    setLaunching(true);
    setNotice(null);
    try {
      await api.post("/quality/runs", { mode, model: mode === "complet" && model.trim() ? model.trim() : null });
      setCandidate("");
      setNotice({ text: "Évaluation lancée : elle teste la configuration sans modifier la production." });
      refresh();
    } catch (x) {
      setNotice({ text: errMsg(x), error: true });
    } finally {
      setLaunching(false);
    }
  };

  if (ov.error && !o) return <p className="rounded-lg bg-red-50 p-4 text-sm text-red-700">{ov.error}</p>;
  if (!o) return <div className="shimmer h-96 rounded-xl" />;

  const cmp = o.comparison;
  const meta = COMPARISON[cmp.status];
  const candRun = o.candidate?.run ?? null;
  const ResultIcon =
    cmp.status === "amelioration"
      ? CheckCircle2
      : cmp.status === "regression"
        ? XCircle
        : cmp.status === "stable"
          ? Minus
          : Info;
  const iconTone =
    cmp.status === "amelioration"
      ? "bg-emerald-500"
      : cmp.status === "regression"
        ? "bg-red-500"
        : cmp.status === "stable"
          ? "bg-slate-400"
          : "bg-amber-500";

  return (
    <div className="space-y-5">
      {/* ─── En-tête ─── */}
      <header className="card flex flex-wrap items-center gap-4 p-5">
        <span className="rounded-2xl bg-blue-600 p-3.5 text-white shadow-sm">
          <ShieldCheck size={34} />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="flex flex-wrap items-center gap-2 text-xl font-bold text-slate-900">
            Évaluations et validation avant adoption
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${o.status === "actif" ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}
              title="État des envois vers Groq (GROQ_MODE)"
            >
              <CheckCircle2 size={13} />
              {o.status === "actif" ? "Actif" : o.status === "simulation" ? "Simulation" : "Coupé"}
            </span>
          </h2>
          <p className="text-sm text-slate-500">
            Testez les nouvelles configurations d'IA sur votre jeu de référence, comparez leurs performances et décidez
            de leur adoption.
          </p>
        </div>
        <div className="flex items-center gap-3 rounded-xl border border-blue-100 bg-blue-50/60 px-4 py-2.5">
          <CalendarDays size={20} className="text-blue-600" />
          <div>
            <p className="text-xs font-medium text-blue-700">Dernière évaluation</p>
            <p className="text-sm font-semibold text-slate-800">
              {o.last_evaluation ? fmtDateTime(o.last_evaluation) : "Aucune"}
            </p>
          </div>
        </div>
      </header>

      {/* ─── Statistiques ─── */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat
          icon={FileText}
          tone="bg-blue-50 text-blue-600"
          value={String(o.stats.reference_documents)}
          label="Documents de référence"
        />
        <Stat
          icon={Target}
          tone="bg-indigo-50 text-indigo-600"
          value={pct(o.stats.precision)}
          label={`Précision des champs${o.stats.latest_mode ? ` · ${o.stats.latest_mode.toLowerCase()}` : ""}`}
          extra={<Delta v={o.stats.precision_delta} />}
        />
        <Stat
          icon={CheckCircle2}
          tone="bg-emerald-50 text-emerald-600"
          value={pct(o.stats.classification)}
          label="Classification"
          extra={<Delta v={o.stats.classification_delta} />}
        />
        <Stat
          icon={AlertTriangle}
          tone={o.stats.regressions ? "bg-red-50 text-red-600" : "bg-slate-100 text-slate-500"}
          value={o.stats.regressions === null ? "—" : String(o.stats.regressions)}
          label={o.stats.regressions === null ? "Régressions (non mesurables)" : "Régression(s) détectée(s)"}
          extra={
            <button
              type="button"
              onClick={() => setShowCompare(true)}
              className="rounded-full p-1 text-blue-600 hover:bg-blue-50"
              aria-label="Voir les régressions détectées"
              title="Voir les régressions détectées"
            >
              <Info size={18} />
            </button>
          }
        />
      </section>

      {/* ─── Comparaison des configurations ─── */}
      <section className="card p-5">
        <h3 className="mb-4 flex items-center gap-2 text-lg font-semibold text-slate-900">
          <Scale size={20} className="text-blue-600" />
          Comparaison des configurations
        </h3>
        <div className="grid gap-4 xl:grid-cols-[1fr_auto_1fr_minmax(16rem,20rem)]">
          <ConfigCard
            title="Configuration actuelle (Production)"
            dot="bg-emerald-500"
            config={o.production}
            footer={
              <p className="mt-1 text-[11px] text-slate-400">
                {o.production.source === "adoptee"
                  ? `Adoptée le ${fmtDateTime(o.production.adopted_at)}${o.production.adopted_by ? ` par ${o.production.adopted_by}` : ""}`
                  : "Modèle défini par la configuration du serveur (aucune adoption enregistrée)"}
              </p>
            }
          />
          <div className="flex items-center justify-center">
            <span className="flex h-14 w-14 items-center justify-center rounded-full bg-blue-50 text-lg font-bold text-blue-700 ring-4 ring-white">
              VS
            </span>
          </div>
          <ConfigCard
            title="Configuration candidate (Test)"
            dot="bg-blue-500"
            config={o.candidate}
            footer={
              o.candidates.length > 0 && (
                <label className="mt-2 block text-xs text-slate-500">
                  Évaluation candidate
                  <select
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-700"
                    value={candidate || candRun?.id || ""}
                    onChange={(e) => setCandidate(e.target.value)}
                  >
                    {o.candidates.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.label} · {pct(c.precision)}
                        {c.decision ? ` · ${c.decision === "adoptee" ? "adoptée" : "refusée"}` : ""}
                      </option>
                    ))}
                  </select>
                </label>
              )
            }
          />
          <div className={`flex flex-col rounded-xl border p-4 ${meta.tone}`}>
            <p className="flex items-center gap-2 font-semibold text-slate-900">
              <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-white ${iconTone}`}>
                <ResultIcon size={20} />
              </span>
              {meta.title}
            </p>
            <p className="mt-2 flex-1 text-sm text-slate-700">{cmp.message}</p>
            {cmp.status !== "insuffisant" && (
              <p className="mt-1 text-xs text-slate-500">
                {cmp.improved_count} champ(s) amélioré(s) · {cmp.regressed_count} régressé(s) · sur {cmp.common_fields}{" "}
                champ(s) communs
              </p>
            )}
            <button type="button" className="btn-primary mt-3" onClick={() => setShowCompare(true)}>
              <BarChart3 size={16} />
              Voir le détail des résultats
              <ArrowRight size={15} />
            </button>
          </div>
        </div>

        {/* Lancement d'une évaluation : teste une configuration sans toucher à la production */}
        {manage && (
          <form onSubmit={launch} className="mt-4 rounded-xl border border-dashed border-slate-300 bg-slate-50/60 p-4">
            <p className="mb-2 text-sm font-medium text-slate-700">Tester une configuration candidate</p>
            <div className="flex flex-col gap-2 lg:flex-row">
              <select
                className="input lg:!w-60"
                value={mode}
                onChange={(e) => setMode(e.target.value as RunMode)}
                aria-label="Mode d'évaluation"
              >
                {MODES.map(([k, l]) => (
                  <option key={k} value={k}>
                    {l}
                  </option>
                ))}
              </select>
              <input
                className="input"
                placeholder={`Modèle Groq à tester (vide = modèle en production : ${o.production.model ?? "—"})`}
                value={model}
                disabled={mode !== "complet"}
                onChange={(e) => setModel(e.target.value)}
                aria-label="Modèle Groq à tester"
              />
              <button className="btn-primary shrink-0" disabled={launching || !!o.running}>
                {launching || o.running ? <Loader2 size={16} className="animate-spin" /> : <Play size={16} />}
                Lancer l'évaluation
              </button>
            </div>
            <p className="mt-1.5 text-xs text-slate-500">
              {MODES.find((m) => m[0] === mode)?.[2]} La production n'est jamais modifiée par un test.
            </p>
            {o.running && (
              <p className="mt-2 flex items-center gap-2 text-sm text-blue-700">
                <Loader2 size={14} className="animate-spin" />
                Évaluation {o.running.mode_label.toLowerCase()} en cours : {o.running.done} / {o.running.total}{" "}
                documents…
              </p>
            )}
            {notice && (
              <p className={`mt-2 text-sm ${notice.error ? "text-red-600" : "text-emerald-700"}`}>{notice.text}</p>
            )}
          </form>
        )}
      </section>

      {/* ─── Historique ─── */}
      <EvaluationHistory version={version + refreshKey} onDetail={setDetail} onReference={setReference} />

      {/* ─── Décision d'adoption ─── */}
      <section className={`flex flex-wrap items-center gap-5 rounded-xl border p-5 ${meta.tone}`}>
        <span className={`flex h-14 w-14 shrink-0 items-center justify-center rounded-full text-white ${iconTone}`}>
          <ResultIcon size={30} />
        </span>
        <div className="min-w-[16rem] flex-1">
          <h3 className="text-lg font-semibold text-slate-900">Décision d'adoption</h3>
          <p className="text-sm text-slate-700">
            {cmp.status === "insuffisant" ? cmp.message : `${meta.title} : ${cmp.message}`}
          </p>
          {!o.can_adopt && o.adoption_blocker && (
            <p className="mt-1 text-xs text-slate-500">Adoption impossible : {o.adoption_blocker}</p>
          )}
          {!admin && (
            <p className="mt-1 text-xs text-slate-500">
              Seul un administrateur peut adopter ou refuser une configuration.
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={!admin || !o.can_adopt}
            onClick={() => setAdopting(true)}
            className="flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-left text-white shadow-sm transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <CheckCircle2 size={20} />
            <span>
              <span className="block text-sm font-semibold">Adopter cette configuration</span>
              <span className="block text-[11px] opacity-90">La définir comme configuration active</span>
            </span>
          </button>
          <button
            type="button"
            disabled={!admin || !candRun || candRun.decision === "adoptee" || candRun.status !== "done"}
            onClick={() => setRejecting(true)}
            className="flex items-center gap-2 rounded-xl border border-red-300 bg-white px-4 py-2.5 text-left text-red-700 transition hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <XCircle size={20} />
            <span>
              <span className="block text-sm font-semibold">Refuser cette configuration</span>
              <span className="block text-[11px]">Conserver la configuration actuelle</span>
            </span>
          </button>
          <button
            type="button"
            onClick={() => setShowCompare(true)}
            className="flex items-center gap-2 rounded-xl border border-blue-300 bg-white px-4 py-2.5 text-left text-blue-700 transition hover:bg-blue-50"
          >
            <Eye size={20} />
            <span>
              <span className="block text-sm font-semibold">Voir les détails</span>
              <span className="block text-[11px]">Analyser en profondeur</span>
            </span>
          </button>
        </div>
      </section>

      {/* ─── Fenêtres ─── */}
      {showCompare && (
        <Dialog
          title="Analyse : configuration actuelle vs candidate"
          onClose={() => setShowCompare(false)}
          width="max-w-4xl"
        >
          <div className="max-h-[70vh] overflow-y-auto pr-1">
            <ComparisonDetail c={cmp} />
          </div>
        </Dialog>
      )}
      {detail && <RunDetailDialog runId={detail} onClose={() => setDetail(null)} />}
      {reference && (
        <ReferenceDialog runId={reference} manage={manage} onChanged={refresh} onClose={() => setReference(null)} />
      )}
      {adopting && candRun && (
        <AdoptDialog
          runId={candRun.id}
          model={candRun.model}
          regression={cmp.status === "regression"}
          message={cmp.message}
          onClose={() => setAdopting(false)}
          onDone={(text) => {
            setAdopting(false);
            setCandidate("");
            setNotice({ text });
            refresh();
          }}
        />
      )}
      {rejecting && candRun && (
        <RejectDialog
          runId={candRun.id}
          onClose={() => setRejecting(false)}
          onDone={() => {
            setRejecting(false);
            setNotice({ text: "Configuration refusée : la production reste inchangée, les résultats sont conservés." });
            refresh();
          }}
        />
      )}
    </div>
  );
}

function AdoptDialog({
  runId,
  model,
  regression,
  message,
  onClose,
  onDone,
}: {
  runId: string;
  model: string | null;
  regression: boolean;
  message: string;
  onClose: () => void;
  onDone: (text: string) => void;
}) {
  const [accept, setAccept] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      const r = await api.post<{ model: string; previous_model: string }>(`/quality/runs/${runId}/adopt`, {
        accept_regressions: accept,
        note: note.trim() || null,
      });
      onDone(
        `Configuration adoptée : l'extraction utilise désormais ${r.data.model} (précédent : ${r.data.previous_model}).`,
      );
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog title="Adopter cette configuration ?" onClose={onClose} width="max-w-lg">
      <div className="space-y-3 text-sm">
        <p className="text-slate-700">
          Le modèle <b>{model}</b> deviendra la configuration active : tous les prochains documents seront extraits avec
          lui. La configuration actuelle est conservée dans l'historique et la décision est enregistrée dans le journal
          d'audit.
        </p>
        <p className="rounded-lg bg-slate-50 px-3 py-2 text-slate-600">{message}</p>
        {regression && (
          <label className="flex items-start gap-2 rounded-lg bg-red-50 px-3 py-2 text-red-800">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 accent-red-600"
              checked={accept}
              onChange={(e) => setAccept(e.target.checked)}
            />
            J'ai vérifié les champs régressés et j'adopte malgré la régression.
          </label>
        )}
        <label className="block">
          <span className="text-xs font-medium text-slate-600">Motif (facultatif)</span>
          <input
            className="input mt-1"
            maxLength={500}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Ex. meilleure précision sur les factures"
          />
        </label>
        {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-red-700">{error}</p>}
        <div className="flex justify-end gap-2 pt-2">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Annuler
          </button>
          <button
            type="button"
            className="btn-primary !bg-emerald-600 hover:!bg-emerald-700"
            disabled={busy || (regression && !accept)}
            onClick={submit}
          >
            {busy ? "Adoption…" : "Confirmer l'adoption"}
          </button>
        </div>
      </div>
    </Dialog>
  );
}

function RejectDialog({ runId, onClose, onDone }: { runId: string; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      await api.post(`/quality/runs/${runId}/reject`, { reason: reason.trim() });
      onDone();
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog title="Refuser cette configuration ?" onClose={onClose} width="max-w-lg">
      <div className="space-y-3 text-sm">
        <p className="text-slate-700">
          La configuration actuelle reste en production. Les résultats de l'évaluation sont conservés dans l'historique
          avec votre motif. Pour un apprentissage déjà promu, ses exemples cessent d'être utilisés en production.
        </p>
        <label className="block">
          <span className="text-xs font-medium text-slate-600">Motif du refus (obligatoire)</span>
          <textarea
            className="input mt-1 min-h-[4rem]"
            maxLength={500}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Ex. régression sur les dates d'échéance"
          />
        </label>
        {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-red-700">{error}</p>}
        <div className="flex justify-end gap-2 pt-2">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Annuler
          </button>
          <button
            type="button"
            className="btn-primary !bg-red-600 hover:!bg-red-700"
            disabled={busy || reason.trim().length < 3}
            onClick={submit}
          >
            {busy ? "Enregistrement…" : "Confirmer le refus"}
          </button>
        </div>
      </div>
    </Dialog>
  );
}
