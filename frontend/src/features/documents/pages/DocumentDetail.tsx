import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, CheckCircle2, Crosshair, RefreshCw, Save, Trash2, XCircle } from "lucide-react";
import AnalysisProgress from "@/features/documents/components/AnalysisProgress";
import BankMatching from "@/features/bank/components/BankMatching";
import CommentsPanel from "@/features/exceptions/components/CommentsPanel";
import ConfidenceBadge from "@/shared/components/ConfidenceBadge";
import DocumentViewer from "@/features/documents/components/DocumentViewer";
import { DocumentTabs } from "@/features/documents/components/DocumentTabs";
import { StructuredView } from "@/features/documents/components/StructuredView";
import RiskBadge from "@/shared/components/RiskBadge";
import StatusBadge from "@/shared/components/StatusBadge";
import { useAuth } from "@/features/auth/useAuth";
import { useFetch } from "@/shared/hooks/useFetch";
import { api, errMsg } from "@/shared/api/client";
import { useToast } from "@/shared/components/toast/useToast";
import type { ToastEvent } from "@/shared/components/toast/toastContext";
import { ResolutionNote } from "@/features/anomalies/components/ResolutionNote";
import type { DocumentDetail as Detail, LinkItem } from "@/features/documents/types";
import {
  EVENT_LABELS,
  fmtDate,
  fmtNum,
  humanize,
  KIND_LABELS,
  parseAmount,
  SOURCE_LABELS,
  STATUS_LABELS,
  typeLabel,
} from "@/shared/utils";

const TABS = [
  ["extraction", "Extraction"],
  ["structure", "Données structurées"],
  ["anomalies", "Anomalies"],
  ["echanges", "Échanges"],
  ["ocr", "Texte OCR"],
  ["json", "JSON"],
  ["historique", "Historique"],
] as const;

const SECONDARY = new Set(["ocr", "json", "historique"]);
// Grand écran : panneau collé sous la barre d'actions, à la hauteur de l'écran, avec son propre défilement
const PANEL = "xl:sticky xl:top-[calc(var(--doc-head)+0.75rem)] xl:max-h-[calc(100vh_-_var(--doc-head)_-_1.5rem)]";

export default function DocumentDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const { user } = useAuth();
  const {
    data: doc,
    reload,
    loading,
    error,
  } = useFetch<Detail>(`/documents/${id}`, undefined, (d) => d.status === "uploaded" || d.status === "processing");
  const [tab, setTab] = useState<string>("extraction");
  const [headHeight, setHeadHeight] = useState(0);
  const headObserver = useRef<ResizeObserver | null>(null);
  const headRef = useCallback((el: HTMLDivElement | null) => {
    headObserver.current?.disconnect();
    if (!el) return;
    headObserver.current = new ResizeObserver(() => setHeadHeight(el.offsetHeight));
    headObserver.current.observe(el);
  }, []);
  const [values, setValues] = useState<Record<string, string>>({});
  const [active, setActive] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const json = useFetch<Record<string, unknown>>(tab === "json" ? `/documents/${id}/json` : null);
  const links = useFetch<LinkItem[]>(tab === "anomalies" ? `/documents/${id}/links` : null);

  // On ne réinitialise les champs que si les valeurs serveur changent (pas à chaque commentaire).
  const sig = doc ? doc.fields.map((f) => `${f.id}:${f.value ?? ""}`).join("|") : "";
  useEffect(() => {
    if (doc) setValues(Object.fromEntries(doc.fields.map((f) => [f.name, f.value ?? ""])));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sig, doc?.id]);

  if (loading && !doc) return <div className="shimmer h-40 rounded-xl" />;
  if (error || !doc) return <p className="text-red-600">{error ?? "Document introuvable"}</p>;

  const canWrite = user?.role !== "auditeur";
  const editable = canWrite && doc.status === "a_valider";
  const dirty = doc.fields.filter((f) => (values[f.name] ?? "") !== (f.value ?? ""));
  // Champs attendus pour ce type mais absents du document (ajoutés vides par le pipeline)
  const missing = doc.fields.filter((f) => !(f.value ?? "").trim());
  const processing = doc.status === "uploaded" || doc.status === "processing";
  const openAnomalies = doc.anomalies.filter((a) => !a.resolved).length;
  const blocking = doc.anomalies.filter((a) => !a.resolved && a.severity === "haute").length;
  const operatorLocked = user?.role === "operateur" && editable && (doc.escalated || blocking > 0);

  // Message de confirmation affiché après la réponse du serveur (succès) ou avec son explication (échec)
  const run = async (fn: () => Promise<unknown>, ok: string, event: ToastEvent = "modification") => {
    setBusy(true);
    try {
      await fn();
      await reload();
      toast.success(ok, { event });
    } catch (e) {
      toast.error("Impossible d'enregistrer les modifications.", { detail: errMsg(e) });
    } finally {
      setBusy(false);
    }
  };
  const save = () =>
    api.put(`/documents/${id}/fields`, { fields: dirty.map((f) => ({ name: f.name, value: values[f.name] })) });

  const onValidate = () =>
    run(async () => {
      if (dirty.length) await save();
      await api.post(`/documents/${id}/validate`);
    }, "Document validé avec succès.");
  const onSave = () => run(save, "Corrections enregistrées.", "enregistrement");
  const onReject = () => {
    const reason = window.prompt("Motif du rejet ?");
    if (reason !== null) run(() => api.post(`/documents/${id}/reject`, { reason }), "Document rejeté.");
  };
  const onDelete = async () => {
    if (!window.confirm("Supprimer définitivement ce document et ses données (RGPD) ?")) return;
    try {
      await api.delete(`/documents/${id}`);
      toast.success("Document supprimé avec succès.", { event: "suppression" });
      nav("/documents");
    } catch (e) {
      toast.error("Impossible de supprimer le document.", { detail: errMsg(e) });
    }
  };

  return (
    <div className="space-y-5" style={{ "--doc-head": `${headHeight}px` } as CSSProperties}>
      {/* Barre d'actions collée en haut sur grand écran : sa hauteur réelle place les deux panneaux juste dessous */}
      <div
        ref={headRef}
        className="flex flex-wrap items-start justify-between gap-3 xl:sticky xl:top-0 xl:z-20 xl:-mx-2 xl:bg-slate-50/95 xl:px-2 xl:py-2 xl:backdrop-blur"
      >
        <div className="min-w-0">
          <Link
            to="/documents"
            className="mb-1 inline-flex items-center gap-1 text-sm text-slate-500 transition hover:text-blue-600"
          >
            <ArrowLeft size={14} /> Documents
          </Link>
          <h1 className="truncate text-xl font-bold text-slate-900 sm:text-2xl" dir="auto">
            {doc.filename}
          </h1>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <StatusBadge status={doc.status} />
            {doc.escalated && (
              <span className="rounded-full bg-fuchsia-100 px-2.5 py-0.5 font-medium text-fuchsia-700">Escaladé</span>
            )}
            {doc.fraud_score > 0 && <RiskBadge score={doc.fraud_score} />}
            <span className="font-medium text-slate-700">{typeLabel(doc.doc_type, doc.doc_type_label)}</span>·
            <span>{SOURCE_LABELS[doc.source] ?? doc.source}</span>
            {doc.language && (
              <>
                ·<span className="uppercase">{doc.language}</span>
              </>
            )}
            ·<span>{fmtDate(doc.created_at)}</span>
            {doc.engine && (
              <>
                ·<span>{doc.engine}</span>
              </>
            )}
            {!!doc.processing_seconds && (
              <>
                ·<span>{doc.processing_seconds}s</span>
              </>
            )}
            {doc.assigned_to_name && (
              <>
                ·<span>Assigné à {doc.assigned_to_name}</span>
              </>
            )}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {editable && (
            <button className="btn-success" disabled={busy} onClick={onValidate}>
              <CheckCircle2 size={16} />
              Valider
            </button>
          )}
          {editable && (
            <button className="btn-secondary" disabled={busy || !dirty.length} onClick={onSave}>
              <Save size={16} />
              Corriger
            </button>
          )}
          {editable && (
            <button className="btn-danger" disabled={busy} onClick={onReject}>
              <XCircle size={16} />
              Rejeter
            </button>
          )}
          {canWrite && !["valide", "integre"].includes(doc.status) && (
            <button
              className="btn-secondary"
              disabled={busy || processing}
              onClick={() => run(() => api.post(`/documents/${id}/reprocess`), "Retraitement lancé.")}
            >
              <RefreshCw size={16} />
              Retraiter
            </button>
          )}
          {user?.role === "admin" && (
            <button className="btn-danger" disabled={processing} onClick={onDelete} aria-label="Supprimer le document">
              <Trash2 size={16} />
            </button>
          )}
        </div>
      </div>

      {processing && <AnalysisProgress status={doc.status} stage={doc.stage} />}
      {doc.status === "erreur" && (
        <div
          role="alert"
          className="animate-fade rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          Erreur : {doc.error_message}
        </div>
      )}
      {!processing && doc.engine === "heuristique (local)" && (
        <div className="animate-fade rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <p className="font-semibold">Document gardé en local : il n'a pas été envoyé à l'IA.</p>
          <p className="mt-0.5">
            Le type de ce document est sensible ou incertain. L'extraction locale ne trouve qu'une partie des
            informations : comparez chaque champ à l'original et complétez les champs vides avant de valider. Le texte
            lu est dans l'onglet « Texte OCR ».
          </p>
        </div>
      )}
      {!processing && doc.status !== "erreur" && doc.global_confidence !== null && (
        <div className="animate-fade rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          Extraction réussie · Confiance de lecture : {Math.round((doc.global_confidence ?? 0) * 100)}% des champs lus ·
          OCR : {doc.ocr_method} ({doc.ocr_confidence}%)
          {doc.fraud_score > 0 && <> · Risque de fraude : {doc.fraud_score}/100 (indépendant de la lecture)</>}
        </div>
      )}
      {operatorLocked && (
        <div className="animate-fade rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          {doc.escalated
            ? "Ce document est escaladé : seul un superviseur peut le valider."
            : `${blocking} anomalie(s) critique(s) bloquent la validation. Corrigez les champs concernés, ou escaladez le document depuis l'onglet « Échanges ».`}
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-2 xl:items-start">
        <div className={`card order-2 min-w-0 p-4 xl:order-1 xl:overflow-y-auto ${PANEL}`}>
          <DocumentViewer
            id={doc.id}
            filename={doc.filename}
            analyzing={processing}
            fields={doc.fields}
            activeField={active}
          />
        </div>

        <div className={`card order-1 min-w-0 xl:order-2 xl:flex xl:flex-col ${PANEL}`}>
          <DocumentTabs
            primary={TABS.filter(([k]) => !SECONDARY.has(k) && (k !== "structure" || doc.structured)).map(
              ([key, label]) => ({
                key,
                label,
                count: key === "anomalies" ? openAnomalies : key === "echanges" ? doc.comments.length : undefined,
              }),
            )}
            secondary={TABS.filter(([k]) => SECONDARY.has(k)).map(([key, label]) => ({ key, label }))}
            active={tab}
            onChange={setTab}
          />

          <div
            key={tab}
            role="tabpanel"
            className="animate-fade min-w-0 break-words p-4 xl:min-h-0 xl:flex-1 xl:overflow-y-auto"
          >
            {tab === "extraction" && (
              <div className="stagger space-y-3">
                {processing &&
                  doc.fields.length === 0 &&
                  [1, 2, 3, 4].map((i) => <div key={i} className="shimmer h-16 rounded-lg" />)}
                {!processing && doc.fields.length === 0 && (
                  <p className="text-sm text-slate-500">Aucun champ extrait.</p>
                )}
                {!processing && missing.length > 0 && (
                  <div
                    role="note"
                    className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800"
                  >
                    <p className="font-medium">
                      {missing.length} champ(s) vide(s) ou absent(s) du document «{" "}
                      {typeLabel(doc.doc_type, doc.doc_type_label)} » :
                    </p>
                    <p className="mt-0.5">{missing.map((f) => humanize(f.name)).join(" · ")}</p>
                    <p className="mt-1 text-amber-700">
                      Complétez-les s'ils figurent sur le document, sinon laissez-les vides avant de valider.
                    </p>
                  </div>
                )}
                {!processing && doc.fields.length > missing.length && (
                  <p className="text-xs text-slate-500">
                    {doc.fields.length - missing.length} information(s) extraite(s) du document.
                  </p>
                )}
                {doc.fields.map((f) => {
                  const warn = f.status === "a_verifier";
                  const pct = Math.round(f.confidence * 100);
                  const bar =
                    f.confidence >= 0.9 ? "bg-emerald-500" : f.confidence >= 0.75 ? "bg-amber-500" : "bg-red-500";
                  return (
                    <div
                      key={f.id}
                      onMouseEnter={() => setActive(f.name)}
                      onMouseLeave={() => setActive(null)}
                      className={`rounded-lg border p-3 transition-all duration-200 hover:shadow-md ${active === f.name ? "ring-2 ring-amber-300" : ""} ${warn ? "border-amber-300 bg-amber-50" : "border-slate-200"}`}
                    >
                      <div className="mb-1 flex items-center justify-between">
                        <label
                          htmlFor={`f-${f.id}`}
                          className="flex items-center gap-1.5 text-xs font-medium text-slate-600"
                        >
                          {humanize(f.name)}
                          {f.bbox && <Crosshair size={12} className="text-blue-500" aria-label="Zone source repérée" />}
                        </label>
                        <div className="flex items-center gap-2">
                          {f.status === "corrige" && <span className="text-xs text-blue-600">corrigé</span>}
                          {warn && <span className="text-xs font-medium text-amber-700">À vérifier</span>}
                          <ConfidenceBadge value={f.confidence} />
                        </div>
                      </div>
                      <input
                        id={`f-${f.id}`}
                        className="input"
                        dir="auto"
                        disabled={!editable}
                        value={values[f.name] ?? ""}
                        onFocus={() => setActive(f.name)}
                        onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}
                      />
                      <div className="mt-2 h-1 overflow-hidden rounded-full bg-slate-100">
                        <div className={`bar-grow h-full rounded-full ${bar}`} style={{ width: `${pct}%` }} />
                      </div>
                      {f.source_name && (
                        <p className="mt-1 text-xs text-slate-500">
                          Lu sur le document sous le nom « {f.source_name} » (champ harmonisé)
                        </p>
                      )}
                      {f.original_value && f.original_value !== (values[f.name] ?? "") && (
                        <p className="mt-1 text-xs text-slate-400" dir="auto">
                          Valeur extraite : {f.original_value}
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            {tab === "anomalies" && (
              <div className="space-y-3">
                {doc.doc_type === "releve_bancaire" && <BankMatching id={doc.id} />}
                {!!links.data?.length && (
                  <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm">
                    <p className="mb-2 font-medium text-blue-900">
                      Documents rapprochés (commande n° {links.data[0].reference ?? "—"})
                    </p>
                    <ul className="space-y-1.5">
                      {links.data.map((l) => (
                        <li key={l.id} className="flex flex-wrap items-center justify-between gap-2">
                          <Link to={`/documents/${l.id}`} className="min-w-0 truncate text-blue-700 hover:underline">
                            {typeLabel(l.doc_type)} · {l.filename}
                          </Link>
                          <span className="text-xs text-slate-500">
                            {STATUS_LABELS[l.status] ?? l.status}
                            {l.montant_ttc ? ` · ${fmtNum(parseAmount(l.montant_ttc))}` : ""}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                <ul className="space-y-3">
                  {doc.anomalies.length === 0 && <li className="text-sm text-slate-500">Aucune anomalie détectée.</li>}
                  {doc.anomalies.map((a) => (
                    <li
                      key={a.id}
                      className={`rounded-lg border p-3 text-sm ${a.resolved ? "border-slate-200 opacity-60" : "border-red-200 bg-red-50"}`}
                    >
                      <p className="font-medium text-slate-900">
                        {KIND_LABELS[a.kind] ?? a.kind}{" "}
                        <span className="text-xs font-normal text-slate-500">
                          ({a.severity}){a.resolved && " · résolue"}
                        </span>
                      </p>
                      <p className="mt-0.5 text-slate-700" dir="auto">
                        {a.message}
                      </p>
                      {a.resolved && <ResolutionNote anomaly={a} />}
                      {a.related_document_id && (
                        <Link
                          className="mt-1 inline-block text-xs text-blue-600 hover:underline"
                          to={`/documents/${a.related_document_id}`}
                        >
                          Voir le document lié
                        </Link>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {tab === "echanges" && <CommentsPanel doc={doc} onChange={reload} />}

            {tab === "ocr" && (
              <pre
                dir="auto"
                className="max-h-[60vh] overflow-y-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 text-xs text-slate-700 xl:max-h-none xl:overflow-visible"
              >
                {doc.ocr_text || "Pas encore de texte."}
              </pre>
            )}
            {tab === "structure" && doc.structured && <StructuredView data={doc.structured} />}
            {tab === "json" && (
              <pre className="max-h-[60vh] overflow-y-auto whitespace-pre-wrap break-all rounded-lg bg-slate-900 p-3 text-xs text-emerald-300 xl:max-h-none xl:overflow-visible">
                {json.data ? JSON.stringify(json.data, null, 2) : "Chargement…"}
              </pre>
            )}

            {tab === "historique" && (
              <ul className="space-y-3">
                {doc.events.map((e) => (
                  <li key={e.id} className="border-l-2 border-blue-200 pl-3 text-sm">
                    <p className="font-medium text-slate-800">
                      {EVENT_LABELS[e.action] ?? humanize(e.action)}{" "}
                      <span className="font-normal text-slate-500">· {e.user_name}</span>
                    </p>
                    <p className="text-xs text-slate-400">{fmtDate(e.created_at)}</p>
                    {Object.keys(e.details).length > 0 && (
                      <p className="mt-0.5 break-all text-xs text-slate-500" dir="auto">
                        {JSON.stringify(e.details)}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
