import { useState, type ReactNode } from "react";
import {
  AlertTriangle,
  Boxes,
  CheckCircle2,
  Cpu,
  Database,
  FileSearch,
  FileText,
  Layers,
  ListChecks,
  Loader2,
  Power,
  RefreshCw,
  Settings2,
  Sparkles,
  Trash2,
  Wrench,
} from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { ConfirmDialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import { useAuth } from "@/features/auth/useAuth";
import type { SyncReport, VectorState, VectorStatus } from "@/features/quality/types";
import { InfoTip, StatusPill } from "@/features/quality/components/integrity/ui";
import { fmtTs } from "@/features/quality/components/integrity/format";
import { ConfigDialog } from "@/features/quality/components/vector/ConfigDialog";
import { ReindexDialog } from "@/features/quality/components/vector/ReindexDialog";
import { providerText } from "@/features/quality/components/vector/provider";
import { SearchTester } from "@/features/quality/components/vector/SearchTester";
import { CleanDialog, DetailsDialog, SyncDialog } from "@/features/quality/components/vector/MaintenanceDialogs";

const STATE: Record<VectorState, { tone: "ok" | "warn" | "error" | "neutral"; label: string; text: string }> = {
  operationnel: {
    tone: "ok",
    label: "Système opérationnel",
    text: "Le fournisseur répond et l'index est exploitable par l'assistant.",
  },
  configuration: {
    tone: "warn",
    label: "Configuration incomplète",
    text: "Le fournisseur est configuré mais l'index n'est pas encore construit ou n'est pas à jour.",
  },
  indexation: { tone: "neutral", label: "Indexation en cours", text: "Des documents sont en cours de vectorisation." },
  erreur: {
    tone: "error",
    label: "Erreur",
    text: "Le dernier test du fournisseur ou la dernière indexation a échoué.",
  },
  desactive: {
    tone: "neutral",
    label: "Désactivée",
    text: "Aucun fournisseur d'embeddings : l'assistant retrouve les documents par mots-clés uniquement.",
  },
};
const n = (x: number | null | undefined) => (x == null ? "—" : x.toLocaleString("fr-FR"));
type Modal = "config" | "reindex" | "clean" | "details" | "disable" | { sync: SyncReport } | null;

function Kpi({
  icon,
  label,
  value,
  sub,
  help,
}: {
  icon: ReactNode;
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  help: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 p-3.5">
      <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
        {icon}
        {label}
        <InfoTip label={label}>{help}</InfoTip>
      </div>
      <div className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{value}</div>
      {sub && <div className="text-xs text-slate-600">{sub}</div>}
    </div>
  );
}

function Row({ k, children }: { k: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-slate-100 py-2 last:border-0">
      <dt className="text-sm text-slate-600">{k}</dt>
      <dd className="text-right text-sm font-medium text-slate-900">{children}</dd>
    </div>
  );
}

/** Recherche vectorielle de l'assistant : configuration du fournisseur d'embeddings (distinct de Groq),
 * supervision de l'index, test de pertinence et maintenance. Toutes les valeurs proviennent du serveur. */
export function VectorTab() {
  const { user } = useAuth();
  const admin = user?.role === "admin";
  const { data, error, reload } = useFetch<VectorStatus>("/quality/vector", undefined, (s) => !!s.running);
  const [modal, setModal] = useState<Modal>(null);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [syncing, setSyncing] = useState(false);

  if (error && !data)
    return (
      <p role="alert" className="card p-4 text-sm text-red-800">
        {error}
      </p>
    );
  if (!data) return <div className="shimmer h-64 rounded-xl" aria-label="Chargement" />;

  const st = STATE[data.state];
  const c = data.config;
  const k = data.counts;
  const run = data.running;
  const done = (text: string, ok = true) => {
    setModal(null);
    setNotice({ ok, text });
    reload();
  };
  const sync = async () => {
    setSyncing(true);
    try {
      setModal({ sync: (await api.post<SyncReport>("/quality/vector/sync")).data });
      reload();
    } catch (x) {
      setNotice({ ok: false, text: errMsg(x) });
    } finally {
      setSyncing(false);
    }
  };
  const disabledReason = !c
    ? admin
      ? "Configurez d'abord un fournisseur d'embeddings pour tester la recherche."
      : "Un administrateur doit d'abord configurer un fournisseur d'embeddings."
    : k.chunks === 0
      ? "L'index est vide : lancez une indexation avant de tester la recherche."
      : "";

  return (
    <div className="space-y-5">
      {/* En-tête */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Recherche vectorielle</h2>
          <p className="text-sm text-slate-600">
            Configuration, supervision et évaluation de la recherche sémantique de l'assistant.
          </p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <span role="status">
            <StatusPill tone={st.tone}>{st.label}</StatusPill>
          </span>
          <span className="text-xs text-slate-600">Vérifié le {fmtTs(data.checked_at)}</span>
        </div>
      </div>

      {notice && (
        <div
          role={notice.ok ? "status" : "alert"}
          className={`flex items-start justify-between gap-3 rounded-xl px-4 py-2.5 text-sm ${notice.ok ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-800"}`}
        >
          <span>{notice.text}</span>
          <button type="button" className="text-xs underline" onClick={() => setNotice(null)}>
            Masquer
          </button>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-2">
        {/* État du moteur */}
        <section className="card p-5" aria-labelledby="engine-title">
          <h3 id="engine-title" className="flex items-center gap-2 font-semibold text-slate-900">
            <Cpu size={18} className="text-blue-600" aria-hidden />
            État du moteur de recherche
          </h3>
          <p className="mt-1 text-sm text-slate-600">{st.text}</p>
          <dl className="mt-3">
            <Row k="État">
              <StatusPill tone={st.tone}>{st.label}</StatusPill>
            </Row>
            <Row k="Fournisseur d'embeddings">{c ? providerText(c) : "Non configuré"}</Row>
            <Row k="Modèle">{c ? <span className="font-mono">{c.model}</span> : "—"}</Row>
            <Row k="Disponibilité">
              {!c ? (
                "—"
              ) : c.last_test_ok == null ? (
                "Non testée"
              ) : c.last_test_ok ? (
                <span className="inline-flex items-center gap-1 text-emerald-700">
                  <CheckCircle2 size={14} aria-hidden /> Joignable
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-red-700" title={c.last_test_error ?? ""}>
                  <AlertTriangle size={14} aria-hidden /> Injoignable
                </span>
              )}
            </Row>
            <Row k="Dernier test">{fmtTs(c?.last_test_at)}</Row>
            <Row k="Génération des réponses">Groq (inchangé)</Row>
          </dl>
          {c?.last_test_ok === false && c.last_test_error && (
            <p className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{c.last_test_error}</p>
          )}
          <div className="mt-4 rounded-xl bg-slate-50 p-3 text-sm text-slate-700">
            <p className="flex items-center gap-1.5 font-medium text-slate-900">
              <Sparkles size={15} className="text-blue-600" aria-hidden />
              Comment l'assistant s'en sert
            </p>
            <p className="mt-1">
              Les documents sont découpés en fragments transformés en vecteurs. À chaque question, l'assistant retrouve
              les passages proches par le sens (même sans les mots exacts), puis Groq rédige la réponse en citant ses
              sources.
            </p>
          </div>
        </section>

        {/* Configuration */}
        <section className="card p-5" aria-labelledby="config-title">
          <div className="flex items-start justify-between gap-2">
            <h3 id="config-title" className="flex items-center gap-2 font-semibold text-slate-900">
              <Settings2 size={18} className="text-blue-600" aria-hidden />
              Configuration des embeddings
            </h3>
            {admin && (
              <button type="button" className="btn-secondary !py-1.5" onClick={() => setModal("config")}>
                {c ? "Modifier" : "Configurer"}
              </button>
            )}
          </div>
          {c ? (
            <dl className="mt-3">
              <Row k="Fournisseur">{c.provider_label}</Row>
              <Row k="Adresse du service">
                <span className="break-all font-mono text-xs">{c.base_url}</span>
              </Row>
              <Row k="Modèle">
                <span className="font-mono">{c.model}</span>
              </Row>
              <Row k="Dimension des vecteurs">{c.dimension ? n(c.dimension) : "non testée"}</Row>
              <Row k="Clé API">{c.has_api_key ? "Enregistrée, chiffrée" : "Aucune"}</Row>
              <Row k="Origine">
                {c.source === "organisation" ? "Paramètres de l'organisation" : "Configuration du serveur"}
              </Row>
            </dl>
          ) : (
            <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
              Aucun fournisseur configuré. Groq ne propose pas d'embeddings : choisissez un service dédié (OpenAI,
              Mistral, Ollama en local ou un service compatible).
              {!admin && " Seul un administrateur peut le configurer."}
            </p>
          )}
          {c && !c.local && (
            <p className="mt-3 text-xs text-slate-600">
              Fournisseur externe : les documents gardés en local par DocuMind (CV, mentions sensibles) ne lui sont pas
              envoyés ({n(k.excluded)} exclu{k.excluded > 1 ? "s" : ""}).
            </p>
          )}
          {admin && c?.source === "organisation" && (
            <button
              type="button"
              className="mt-3 inline-flex items-center gap-1.5 text-sm text-red-700 hover:underline"
              onClick={() => setModal("disable")}
            >
              <Power size={14} aria-hidden />
              Désactiver la recherche vectorielle
            </button>
          )}
        </section>
      </div>

      {/* Indexation */}
      <section className="card p-5" aria-labelledby="index-title">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 id="index-title" className="flex items-center gap-2 font-semibold text-slate-900">
              <Database size={18} className="text-blue-600" aria-hidden />
              Indexation des documents
            </h3>
            <p className="text-sm text-slate-600">Dernière indexation : {fmtTs(data.last_indexed_at)}</p>
          </div>
          <button type="button" className="btn-primary" disabled={!c || !!run} onClick={() => setModal("reindex")}>
            <RefreshCw size={16} aria-hidden />
            Réindexer
          </button>
        </div>
        <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Kpi
            icon={<FileText size={14} aria-hidden />}
            label="Documents indexés"
            value={n(k.indexed)}
            sub={`sur ${n(k.indexable)} indexable${k.indexable > 1 ? "s" : ""}`}
            help="Un document est indexé quand tous ses fragments ont été vectorisés avec le modèle actuel."
          />
          <Kpi
            icon={<Layers size={14} aria-hidden />}
            label="Fragments"
            value={n(k.chunks)}
            sub="fiche + passages du texte"
            help="Un fragment est un extrait d'environ 900 caractères (avec chevauchement) ou la fiche résumée du document. Chaque fragment reçoit son vecteur."
          />
          <Kpi
            icon={<Boxes size={14} aria-hidden />}
            label="Couverture"
            value={k.coverage == null ? "—" : `${k.coverage} %`}
            sub={`${n(k.eligible)} document${k.eligible > 1 ? "s" : ""} validé${k.eligible > 1 ? "s" : ""} ou intégré${k.eligible > 1 ? "s" : ""}`}
            help="Part des documents indexables présents dans l'index. Seuls les documents validés ou intégrés sont éligibles."
          />
          <Kpi
            icon={<AlertTriangle size={14} aria-hidden />}
            label="À traiter"
            value={n(k.pending)}
            sub={`dont ${n(k.outdated)} modifié${k.outdated > 1 ? "s" : ""} · ${n(k.failed)} en échec · ${n(k.excluded)} exclu${k.excluded > 1 ? "s" : ""}`}
            help="Documents nouveaux, ou modifiés depuis leur indexation (validation, correction), pas encore revectorisés. Les exclus sont gardés en local et ne sont jamais envoyés à un fournisseur externe."
          />
        </div>

        {run && (
          <div className="mt-4 rounded-xl bg-blue-50 p-3" role="status" aria-live="polite">
            <div className="flex items-center justify-between text-sm text-blue-900">
              <span className="inline-flex items-center gap-2 font-medium">
                <Loader2 size={15} className="animate-spin" aria-hidden />
                Indexation en cours · {run.done}/{run.total} documents
              </span>
              <span className="tabular-nums">{run.total ? Math.round((100 * run.done) / run.total) : 0} %</span>
            </div>
            <div
              className="mt-2 h-2 rounded-full bg-blue-100"
              role="progressbar"
              aria-label="Progression de l'indexation"
              aria-valuemin={0}
              aria-valuemax={run.total}
              aria-valuenow={run.done}
            >
              <div
                className="h-2 rounded-full bg-blue-600 transition-all"
                style={{ width: `${run.total ? (100 * run.done) / run.total : 0}%` }}
              />
            </div>
            <p className="mt-1.5 text-xs text-blue-900">
              {run.ok} réussi(s) · {run.failed} échec(s) · {n(run.chunks)} fragments. L'index précédent reste utilisable
              pendant le traitement.
            </p>
          </div>
        )}

        {!run && data.failed_documents.length > 0 && (
          <div className="mt-4 rounded-xl bg-red-50 p-3 text-sm text-red-900">
            <p className="font-medium">
              {data.failed_documents.length} document(s) en échec lors de la dernière indexation (leur index précédent
              est conservé) :
            </p>
            <ul className="mt-1 list-inside list-disc">
              {data.failed_documents.slice(0, 4).map((f, i) => (
                <li key={i}>
                  {f.filename ?? "Document"} : {f.error}
                </li>
              ))}
            </ul>
            {data.failed_documents.length > 4 && (
              <button type="button" className="mt-1 text-xs underline" onClick={() => setModal("details")}>
                Voir les {data.failed_documents.length} échecs
              </button>
            )}
          </div>
        )}
      </section>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <SearchTester enabled={!!c && k.chunks > 0} disabledReason={disabledReason} />
        </div>

        {/* Maintenance */}
        <section className="card p-5" aria-labelledby="maint-title">
          <h3 id="maint-title" className="flex items-center gap-2 font-semibold text-slate-900">
            <Wrench size={18} className="text-blue-600" aria-hidden />
            Actions de maintenance
          </h3>
          <p className="text-sm text-slate-600">Dernière synchronisation : {fmtTs(data.last_sync_at)}</p>
          <ul className="mt-3 space-y-2">
            <li>
              <button
                type="button"
                className="btn-secondary w-full !justify-start"
                disabled={!c || syncing}
                onClick={sync}
              >
                {syncing ? (
                  <Loader2 size={16} className="animate-spin" aria-hidden />
                ) : (
                  <FileSearch size={16} aria-hidden />
                )}
                <span className="text-left">
                  Synchroniser
                  <span className="block text-xs font-normal text-slate-600">
                    Compare documents et index, sans rien modifier
                  </span>
                </span>
              </button>
            </li>
            {admin && (
              <li>
                <button
                  type="button"
                  className="btn-secondary w-full !justify-start"
                  disabled={!!run}
                  onClick={() => setModal("clean")}
                >
                  <Trash2 size={16} aria-hidden />
                  <span className="text-left">
                    Nettoyer l'index
                    <span className="block text-xs font-normal text-slate-600">
                      Aperçu puis confirmation ; documents intacts
                    </span>
                  </span>
                </button>
              </li>
            )}
            <li>
              <button type="button" className="btn-secondary w-full !justify-start" onClick={() => setModal("details")}>
                <ListChecks size={16} aria-hidden />
                <span className="text-left">
                  Voir les détails
                  <span className="block text-xs font-normal text-slate-600">
                    Couverture par type, historique, échecs
                  </span>
                </span>
              </button>
            </li>
          </ul>
          <p className="mt-3 text-xs text-slate-600">
            Évaluations de recherche : {data.feedback.pertinent} pertinent(s), {data.feedback.partiel} partiel(s),{" "}
            {data.feedback.non} non pertinent(s).
          </p>
        </section>
      </div>

      {modal === "config" && <ConfigDialog current={c} onSaved={(m) => done(m)} onClose={() => setModal(null)} />}
      {modal === "reindex" && <ReindexDialog onStarted={(m) => done(m)} onClose={() => setModal(null)} />}
      {modal === "clean" && <CleanDialog onDone={(m) => done(m)} onClose={() => setModal(null)} />}
      {modal === "details" && <DetailsDialog data={data} onClose={() => setModal(null)} />}
      {modal && typeof modal === "object" && (
        <SyncDialog report={modal.sync} onReindex={() => setModal("reindex")} onClose={() => setModal(null)} />
      )}
      {modal === "disable" && (
        <ConfirmDialog
          title="Désactiver la recherche vectorielle"
          message="L'assistant reviendra à la recherche par mots-clés. L'index existant est conservé (il peut être retiré ensuite avec « Nettoyer l'index »)."
          confirmLabel="Désactiver"
          onConfirm={async () => {
            await api.delete("/quality/vector/config");
            done("Recherche vectorielle désactivée. L'assistant utilise la recherche par mots-clés.");
          }}
          onClose={() => setModal(null)}
        />
      )}
    </div>
  );
}
