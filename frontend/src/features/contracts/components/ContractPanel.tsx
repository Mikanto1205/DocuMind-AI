import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  BadgeCheck,
  Bot,
  CheckCircle2,
  CircleDashed,
  Download,
  ExternalLink,
  FileSignature,
  Link2,
  RefreshCw,
  X,
  XCircle,
} from "lucide-react";
import { api, downloadBlob, errMsg } from "@/shared/api/client";
import { useFetch } from "@/shared/hooks/useFetch";
import { fmtDate } from "@/shared/utils";
import type { ContractDetail, Evidence } from "@/features/contracts/types";
import { CHECK, day } from "@/features/contracts/format";
import { RiskBadge } from "@/features/contracts/components/ContractTable";
import type { PanelTab } from "@/features/contracts/components/FeatureBlocks";

const TABS: [PanelTab, string][] = [
  ["synthese", "Synthèse"],
  ["clauses", "Clauses"],
  ["risques", "Risques"],
  ["echeances", "Échéances"],
  ["conformite", "Conformité"],
  ["documents", "Documents"],
];
const STATE: Record<Evidence["status"], { label: string; tone: string }> = {
  trouve: { label: "Trouvé", tone: "bg-emerald-50 text-emerald-700" },
  a_verifier: { label: "À vérifier", tone: "bg-amber-50 text-amber-700" },
  non_detecte: { label: "Non détecté", tone: "bg-slate-100 text-slate-500" },
};

/** Une information extraite avec sa preuve : statut, origine, extrait et page du document. */
function Fact({ label, ev, value }: { label: string; ev: Evidence; value?: string | null }) {
  const shown = value ?? ev.value;
  return (
    <div className="border-b border-slate-100 py-1.5 text-sm last:border-0">
      <div className="flex items-start justify-between gap-2">
        <dt className="shrink-0 text-slate-500">{label}</dt>
        <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium ${STATE[ev.status].tone}`}>
          {STATE[ev.status].label}
        </span>
      </div>
      <dd className="break-words font-medium text-slate-800" dir="auto">
        {shown || (
          <span className="font-normal text-slate-400">{ev.status === "non_detecte" ? "Absent du texte lu" : "—"}</span>
        )}
      </dd>
      {(ev.excerpt || ev.note) && (
        <details className="text-xs text-slate-500">
          <summary className="cursor-pointer text-blue-700">
            {ev.source === "champ" ? "Champ extrait" : ev.source === "texte" ? "Passage du contrat" : "Détail"}
            {ev.page ? ` · p. ${ev.page}` : ""}
          </summary>
          {ev.excerpt && <q className="mt-1 block italic">{ev.excerpt}</q>}
          {ev.note && <p className="mt-1">{ev.note}</p>}
        </details>
      )}
    </div>
  );
}

/** Fiche détaillée d'un contrat : six sections, accès au document original, actions de vérification. */
export function ContractPanel({
  id,
  tab,
  onTab,
  canWrite,
  onChanged,
  principals,
  onClose,
}: {
  id: string | null;
  tab: PanelTab;
  onTab: (t: PanelTab) => void;
  canWrite: boolean;
  onChanged: () => Promise<void> | void;
  /** Contrats principaux proposés pour rattacher un avenant ou une annexe */
  principals: { id: string; label: string }[];
  /** Ferme la fiche (croix ou touche Échap) */
  onClose: () => void;
}) {
  const { data, loading, error, reload } = useFetch<ContractDetail>(id ? `/contracts/${id}` : null);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState("");
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && !document.querySelector("[role=dialog]") && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  if (!id) return null;
  if (error) return <aside className="card w-full p-4 text-sm text-red-600">{error}</aside>;
  if (!data || (loading && data.id !== id))
    return <aside className="shimmer min-h-80 w-full rounded-xl" aria-busy="true" />;

  const act = async (key: string, fn: () => Promise<unknown>, done: string) => {
    setBusy(key);
    setMsg("");
    try {
      const r = await fn();
      const ai = (r as { data?: { ai?: { used: boolean; reason: string | null } } })?.data?.ai;
      setMsg(ai && !ai.used && ai.reason ? ai.reason : done);
      await reload();
      await onChanged();
    } catch (e) {
      setMsg(errMsg(e));
    } finally {
      setBusy("");
    }
  };
  const i = data.identification;
  const open = data.risks;

  return (
    <aside className="card flex h-full w-full min-w-0 flex-col p-4" aria-label="Détail du contrat">
      <div className="flex items-start gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
          <FileSignature size={20} aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold text-slate-900" title={data.filename}>
            {i?.reference.value ?? data.filename}
          </p>
          <p className="text-xs text-slate-500">
            {data.classification.label} · {data.category_label}
          </p>
        </div>
        <RiskBadge level={data.risk_level} />
        <button
          type="button"
          onClick={onClose}
          className="-mr-1 -mt-1 rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          aria-label="Fermer la fiche du contrat"
          title="Fermer (Échap)"
        >
          <X size={18} />
        </button>
      </div>
      <p className="mt-1 text-[11px] text-slate-500">
        Analysé {data.automatic ? "automatiquement" : "à la demande"} le {fmtDate(data.analyzed_at)} · moteur{" "}
        {data.engine === "local+ia" ? "local + relecture IA" : "local"} ·{" "}
        {data.status === "verifie" ? `vérifié le ${fmtDate(data.reviewed_at)}` : "à vérifier par un humain"}
      </p>

      <div className="mt-3 flex flex-wrap gap-1 border-b border-slate-200" role="tablist" aria-label="Fiche du contrat">
        {TABS.map(([k, label]) => (
          <button
            key={k}
            role="tab"
            aria-selected={tab === k}
            onClick={() => onTab(k)}
            className={`-mb-px border-b-2 px-2 py-1.5 text-xs font-semibold ${tab === k ? "border-blue-600 text-blue-700" : "border-transparent text-slate-600 hover:text-slate-900"}`}
          >
            {label}
            {k === "risques" && open.length > 0 && ` (${open.length})`}
          </button>
        ))}
      </div>

      <div className="mt-3 max-h-[30rem] min-h-0 flex-1 overflow-y-auto pr-1 2xl:max-h-none" role="tabpanel">
        {tab === "synthese" && i && (
          <>
            <p className="mb-2 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-700">{data.summary}</p>
            {data.warnings.map((w) => (
              <p key={w} className="mb-2 rounded-lg bg-amber-50 px-3 py-1.5 text-xs text-amber-800">
                {w}
              </p>
            ))}
            <dl>
              <Fact label="Référence" ev={i.reference} />
              <Fact label="Objet" ev={i.subject} />
              {i.parties.length ? (
                i.parties.map((p) => <Fact key={p.role + p.name} label={p.role} ev={p.evidence} value={p.name} />)
              ) : (
                <Fact
                  label="Parties"
                  ev={{
                    ...i.reference,
                    value: null,
                    status: "non_detecte",
                    excerpt: null,
                    note: "Aucune partie identifiée.",
                  }}
                />
              )}
              <Fact
                label="Date de signature"
                ev={i.signature_date}
                value={i.signature_date.value ? day(i.signature_date.value) : null}
              />
              <Fact label="Durée" ev={i.duration} />
              <Fact label="Montant" ev={i.amount} />
              <Fact label="Modalités de paiement" ev={i.payment_terms} />
            </dl>
          </>
        )}

        {tab === "clauses" && (
          <div className="space-y-3">
            {data.clauses.clauses.length === 0 && (
              <p className="text-sm text-slate-500">Aucune clause identifiée dans le texte lu.</p>
            )}
            {data.clauses.clauses.map((c) => (
              <div key={c.title + c.excerpt.slice(0, 20)} className="rounded-lg border border-slate-200 p-2.5 text-sm">
                <p className="font-medium text-slate-800">{c.title}</p>
                <p className="text-[11px] text-blue-700">
                  {c.labels.join(" · ") || "Type non reconnu"}
                  {c.page ? ` · p. ${c.page}` : ""}
                </p>
                <p className="mt-1 text-xs text-slate-600">{c.excerpt}</p>
              </div>
            ))}
            {data.clauses.mentioned.length > 0 && (
              <p className="text-xs text-slate-500">
                Traité sans article dédié : {data.clauses.mentioned.map((k) => data.clause_labels[k]).join(", ")}.
              </p>
            )}
            {data.clauses.obligations.length > 0 && (
              <div>
                <p className="text-sm font-semibold text-slate-800">Obligations de chaque partie</p>
                {data.clauses.obligations.map((o) => (
                  <div key={o.party} className="mt-1 text-xs">
                    <p className="font-medium text-slate-700">
                      {o.party} ({o.count})
                    </p>
                    <ul className="list-disc pl-4 text-slate-600">
                      {o.items.map((x) => (
                        <li key={x.text}>{x.text}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            )}
            {data.ai?.used && (data.ai.clauses?.length ?? 0) > 0 && (
              <div className="rounded-lg bg-violet-50 p-2 text-xs text-violet-900">
                <p className="font-semibold">Relecture IA (citations vérifiées dans le texte)</p>
                {data.ai.clauses?.map((c) => (
                  <p key={c.excerpt}>
                    • {c.type} : « {c.excerpt} »
                  </p>
                ))}
              </div>
            )}
          </div>
        )}

        {tab === "risques" && (
          <div className="space-y-2">
            {open.length === 0 && (
              <p className="flex items-center gap-2 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
                <CheckCircle2 size={16} aria-hidden />
                Aucun risque détecté par les règles d'analyse.
              </p>
            )}
            {[...open, ...((data.ai?.used && data.ai.risks) || [])].map((r, n) => (
              <div key={`${r.title}-${n}`} className="rounded-lg border border-slate-200 p-2.5 text-sm">
                <div className="flex items-start justify-between gap-2">
                  <p className="font-medium text-slate-800">{r.title}</p>
                  <RiskBadge level={r.level} />
                </div>
                <p className="text-[11px] text-slate-500">
                  {"source" in r ? "Relecture IA" : r.family_label}
                  {r.page ? ` · p. ${r.page}` : ""}
                </p>
                <p className="mt-1 text-xs text-slate-700">{r.explanation}</p>
                {r.excerpt && <q className="mt-1 block text-xs italic text-slate-500">{r.excerpt}</q>}
                <p className="mt-1 text-xs text-blue-800">Recommandation : {r.recommendation}</p>
              </div>
            ))}
          </div>
        )}

        {tab === "echeances" && data.deadlines && (
          <ul className="space-y-2">
            {[...data.deadlines.items, ...data.deadlines.payments].map((d, n) => (
              <li
                key={`${d.kind}-${n}`}
                className={`rounded-lg border p-2.5 text-sm ${d.alert ? "border-amber-300 bg-amber-50" : "border-slate-200"}`}
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="font-medium text-slate-800">{d.label}</p>
                  <span className="whitespace-nowrap text-xs font-semibold text-slate-700">
                    {d.date ? day(d.date) : "Date non identifiée"}
                  </span>
                </div>
                {d.days_left !== null && (
                  <p className={`text-xs ${d.alert ? "font-semibold text-amber-800" : "text-slate-500"}`}>
                    {d.days_left < 0 ? `Passée depuis ${-d.days_left} j` : `Dans ${d.days_left} j`}
                    {d.alert && " · alerte"}
                    {d.computed && " · date calculée"}
                  </p>
                )}
                {d.note && <p className="text-xs text-slate-500">{d.note}</p>}
              </li>
            ))}
            {data.deadlines.items.length + data.deadlines.payments.length === 0 && (
              <p className="text-sm text-slate-500">
                Aucune date ni condition de paiement identifiée : pas d'alerte possible.
              </p>
            )}
          </ul>
        )}

        {tab === "conformite" && (
          <ul className="space-y-2">
            {data.compliance.map((c) => {
              const s = CHECK[c.result];
              const Icon = c.result === "ok" ? CheckCircle2 : c.result === "echec" ? XCircle : CircleDashed;
              return (
                <li key={c.label} className="flex gap-2 text-sm">
                  <Icon size={17} className={`mt-0.5 shrink-0 ${s.tone}`} aria-label={s.label} />
                  <div>
                    <p className="font-medium text-slate-800">{c.label}</p>
                    <p className="text-xs text-slate-500">{c.detail}</p>
                  </div>
                </li>
              );
            })}
            <li className="text-[11px] text-slate-500">
              Conformité documentaire et règles configurées : pas une certification juridique.
            </li>
          </ul>
        )}

        {tab === "documents" && (
          <div className="space-y-2 text-sm">
            <p className="font-medium text-slate-800">
              {data.kind === "principal" ? "Contrat principal" : (data.complement_label ?? "Document complémentaire")}
            </p>
            {data.parent && (
              <p className="flex items-start gap-1.5 text-xs text-slate-600">
                <Link2 size={14} className="mt-0.5 shrink-0" aria-hidden />
                <span>
                  Rattaché à{" "}
                  <Link className="text-blue-700 hover:underline" to={`/documents/${data.parent.id}`}>
                    {data.parent.filename}
                  </Link>
                  {data.parent.reason && ` — ${data.parent.reason}`}
                </span>
              </p>
            )}
            {data.kind === "complementaire" && !data.parent && (
              <p className="text-xs text-amber-700">Contrat principal non identifié : à rattacher.</p>
            )}
            {data.kind === "complementaire" && canWrite && (
              <label className="block text-xs text-slate-600">
                Rattacher à un contrat principal
                <select
                  className="input mt-1 !py-1 text-sm"
                  value={data.parent?.id ?? ""}
                  disabled={!!busy}
                  onChange={(e) =>
                    act(
                      "link",
                      () => api.post(`/contracts/${data.id}/link`, { parent_id: e.target.value || null }),
                      e.target.value ? "Document rattaché." : "Rattachement retiré.",
                    )
                  }
                >
                  <option value="">Aucun contrat principal</option>
                  {principals
                    .filter((p) => p.id !== data.id)
                    .map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.label}
                      </option>
                    ))}
                </select>
              </label>
            )}
            {data.children.length > 0 ? (
              <ul className="space-y-1">
                {data.children.map((c) => (
                  <li key={c.id} className="text-xs">
                    <Link className="font-medium text-blue-700 hover:underline" to={`/documents/${c.id}`}>
                      {c.filename}
                    </Link>
                    <span className="text-slate-500">
                      {" "}
                      · {c.label}
                      {c.reason ? ` — ${c.reason}` : ""}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              data.kind === "principal" && <p className="text-xs text-slate-500">Aucun avenant ni annexe rattaché.</p>
            )}
          </div>
        )}
      </div>

      {msg && (
        <p className="mt-2 rounded-lg bg-slate-50 px-3 py-1.5 text-xs text-slate-700" role="status">
          {msg}
        </p>
      )}
      <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
        <Link to={`/documents/${data.id}`} className="btn-secondary !px-3 !py-1.5 text-xs">
          <ExternalLink size={14} aria-hidden />
          Voir le document
        </Link>
        <button
          type="button"
          className="btn-secondary !px-3 !py-1.5 text-xs"
          onClick={() =>
            act(
              "report",
              () => downloadBlob(`/contracts/${data.id}/report`, "synthese_contrat.md"),
              "Synthèse téléchargée.",
            )
          }
        >
          <Download size={14} aria-hidden />
          Synthèse
        </button>
        {canWrite && (
          <>
            <button
              type="button"
              className="btn-secondary !px-3 !py-1.5 text-xs"
              disabled={!!busy}
              onClick={() =>
                act("run", () => api.post(`/contracts/${data.id}/analyze`, { use_ai: false }), "Analyse relancée.")
              }
            >
              <RefreshCw size={14} className={busy === "run" ? "animate-spin" : ""} aria-hidden />
              Relancer
            </button>
            <button
              type="button"
              className="btn-secondary !px-3 !py-1.5 text-xs"
              disabled={!!busy}
              title="Relecture par le fournisseur d'IA, seulement si la politique d'envoi autorise les contrats"
              onClick={() =>
                act("ai", () => api.post(`/contracts/${data.id}/analyze`, { use_ai: true }), "Relecture IA effectuée.")
              }
            >
              <Bot size={14} aria-hidden />
              Relecture IA
            </button>
            <button
              type="button"
              className="btn-primary !px-3 !py-1.5 text-xs"
              disabled={!!busy}
              onClick={() =>
                act(
                  "review",
                  () =>
                    api.post(`/contracts/${data.id}/review`, {
                      status: data.status === "verifie" ? "a_verifier" : "verifie",
                    }),
                  data.status === "verifie" ? "Analyse remise à vérifier." : "Analyse marquée vérifiée.",
                )
              }
            >
              <BadgeCheck size={14} aria-hidden />
              {data.status === "verifie" ? "Remettre à vérifier" : "Marquer vérifiée"}
            </button>
          </>
        )}
      </div>
    </aside>
  );
}
