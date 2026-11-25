import { useCallback, useEffect, useState } from "react";
import { BrainCircuit, CheckCircle2, FileCheck2, FilePenLine, History, Info, UserCheck } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { useFetch } from "@/shared/hooks/useFetch";
import type { FtCriteria, FtOverview, FtPreview } from "@/features/quality/types";
import { InfoTip, StatusPill } from "@/features/quality/components/integrity/ui";
import { fmtTs } from "@/features/quality/components/integrity/format";
import { CriteriaForm } from "@/features/quality/components/finetune/CriteriaForm";
import { PreviewPanel } from "@/features/quality/components/finetune/PreviewPanel";
import { ExportHistory } from "@/features/quality/components/finetune/ExportHistory";

const STATE = { pret: "ok", vide: "warn", erreur: "error" } as const;

function Kpi({ icon, label, value, help }: { icon: React.ReactNode; label: string; value: number; help: string }) {
  return (
    <div className="card p-4">
      <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
        {icon}
        {label}
        <InfoTip label={label}>{help}</InfoTip>
      </div>
      <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{value.toLocaleString("fr-FR")}</p>
    </div>
  );
}

/** Export fine-tuning : préparation, contrôle qualité, anonymisation et export des corrections humaines. */
export function FinetuneTab() {
  const overview = useFetch<FtOverview>("/quality/finetune");
  const [criteria, setCriteria] = useState<FtCriteria | null>(null);
  const [applied, setApplied] = useState<string>(""); // critères de l'aperçu affiché
  const [preview, setPreview] = useState<FtPreview | null>(null);
  const [filter, setFilter] = useState<"" | "conforme" | "non_conforme" | "doublon">("");
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [historyKey, setHistoryKey] = useState(0);

  useEffect(() => {
    if (overview.data && !criteria) setCriteria(overview.data.defaults);
  }, [overview.data, criteria]);

  const run = useCallback(
    async (c: FtCriteria, p = 1, status = filter) => {
      setBusy(true);
      setError("");
      try {
        const r = await api.post<FtPreview>("/quality/finetune/preview", c, {
          params: { page: p, size: 8, ...(status ? { status } : {}) },
        });
        setPreview(r.data);
        setApplied(JSON.stringify(c));
        setPage(p);
      } catch (x) {
        setError(errMsg(x));
      } finally {
        setBusy(false);
      }
    },
    [filter],
  );
  useEffect(() => {
    if (criteria && !applied) run(criteria);
  }, [criteria, applied, run]);

  if (overview.error && !overview.data)
    return (
      <p role="alert" className="card p-4 text-sm text-red-800">
        {overview.error}
      </p>
    );
  if (!overview.data || !criteria) return <div className="shimmer h-64 rounded-xl" aria-label="Chargement" />;
  const o = overview.data;
  const stale = applied !== JSON.stringify(criteria);

  return (
    <div className="space-y-5">
      {/* A. En-tête */}
      <section className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between" aria-labelledby="ft-title">
        <div>
          <h2 id="ft-title" className="flex items-center gap-2 text-lg font-semibold text-slate-900">
            <BrainCircuit size={20} className="text-blue-600" aria-hidden />
            Export fine-tuning
          </h2>
          <p className="max-w-3xl text-sm text-slate-600">
            Constituez un jeu de données à partir des corrections validées par vos équipes : sélection, contrôle
            qualité, anonymisation, puis fichier JSONL au format de la plateforme visée. Aucun entraînement n'est lancé
            par DocuMind ; Groq reste le moteur d'extraction.
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-start gap-1 sm:items-end">
          <span role="status">
            <StatusPill tone={STATE[o.state]}>{o.state_label}</StatusPill>
          </span>
          <span className="text-xs text-slate-600">Dernière correction validée : {fmtTs(o.updated_at)}</span>
        </div>
      </section>

      {/* B. Indicateurs */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi
          icon={<FilePenLine size={14} aria-hidden />}
          label="Documents corrigés"
          value={o.stats.corrected_documents}
          help="Documents dont au moins un champ a été modifié par un utilisateur avant validation."
        />
        <Kpi
          icon={<UserCheck size={14} aria-hidden />}
          label="Corrections validées"
          value={o.stats.human_corrections}
          help="Champs corrigés appartenant à des documents validés par un utilisateur (et non automatiquement)."
        />
        <Kpi
          icon={<FileCheck2 size={14} aria-hidden />}
          label="Exemples exportables"
          value={o.stats.conforming}
          help="Exemples conformes avec les critères par défaut : documents corrigés, validés par un humain, complets, sans doublon."
        />
        <Kpi
          icon={<History size={14} aria-hidden />}
          label="Exports réalisés"
          value={o.stats.exports}
          help="Exports générés avec succès (les tentatives en échec figurent aussi dans l'historique)."
        />
      </div>

      <p className="flex items-start gap-2 rounded-xl bg-blue-50/70 px-4 py-2.5 text-sm text-slate-700">
        <Info size={16} className="mt-0.5 shrink-0 text-blue-700" aria-hidden />
        Les corrections portent sur les champs extraits : elles servent à améliorer un LLM d'extraction (formats
        conversation ou prompt / completion) ou un modèle d'extraction spécialisé (format annoté). Elles ne permettent
        pas d'entraîner un OCR : DocuMind ne conserve pas de transcription du texte corrigée par un humain.
      </p>

      <div className="grid gap-5 xl:grid-cols-[22rem_minmax(0,1fr)]">
        {/* C. Configuration */}
        <CriteriaForm overview={o} value={criteria} onChange={setCriteria} />

        {/* D. Aperçu et contrôle qualité */}
        <PreviewPanel
          overview={o}
          criteria={criteria}
          preview={preview}
          stale={stale}
          busy={busy}
          error={error}
          filter={filter}
          page={page}
          onRefresh={() => run(criteria, 1)}
          onFilter={(f) => {
            setFilter(f);
            run(criteria, 1, f);
          }}
          onPage={(p) => run(criteria, p)}
          onGenerated={() => {
            setHistoryKey((k) => k + 1);
            overview.reload();
          }}
        />
      </div>

      {/* E. Historique */}
      <ExportHistory refreshKey={historyKey} />
      <p className="flex items-center gap-1.5 text-xs text-slate-600">
        <CheckCircle2 size={13} aria-hidden />
        Fichiers chiffrés sur le serveur, téléchargeables par un administrateur pendant {o.retention_days} jours, chaque
        téléchargement étant journalisé.
      </p>
    </div>
  );
}
