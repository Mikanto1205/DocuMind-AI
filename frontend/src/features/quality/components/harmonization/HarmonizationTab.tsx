import { useState } from "react";
import { ArrowRight, BarChart3, Check, CheckCircle2, Info, Loader2, Sparkles, X } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { useFetch } from "@/shared/hooks/useFetch";
import { typeLabel } from "@/shared/utils";
import type { AliasData, AliasRule } from "@/features/quality/types";
import { InfoTip } from "@/features/quality/components/integrity/ui";
import { RulesTable } from "@/features/quality/components/harmonization/RulesTable";
import { ManualForm } from "@/features/quality/components/harmonization/ManualForm";
import { RejectDialog, RuleDialog } from "@/features/quality/components/harmonization/RuleDialog";
import { Step } from "@/features/quality/components/harmonization/parts";
import { pct } from "@/features/quality/components/harmonization/format";

/** Harmonisation des champs : propositions à vérifier, règles validées, ajout manuel. Données du serveur. */
export function HarmonizationTab({ admin }: { admin: boolean }) {
  const { data, error, reload } = useFetch<AliasData>("/quality/aliases");
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState<AliasRule | null>(null);
  const [viewing, setViewing] = useState<string | null>(null);

  const done = async (text: string) => {
    setNotice({ ok: true, text });
    await reload();
  };
  const approve = async (p: AliasRule) => {
    setBusy(p.id);
    try {
      await api.post(`/quality/aliases/${p.id}/approve`);
      await done(
        `Correspondance « ${p.alias} → ${p.canonical} » approuvée : elle s'appliquera aux prochains traitements.`,
      );
    } catch (x) {
      setNotice({ ok: false, text: errMsg(x) });
    } finally {
      setBusy(null);
    }
  };

  if (error && !data)
    return (
      <p role="alert" className="card p-4 text-sm text-red-800">
        {error}
      </p>
    );
  if (!data) return <div className="shimmer h-64 rounded-xl" aria-label="Chargement" />;

  return (
    <div className="space-y-5">
      {/* A. Pourquoi harmoniser */}
      <section
        className="flex flex-col gap-5 rounded-2xl border border-blue-100 bg-blue-50/60 p-5 lg:flex-row lg:items-center"
        aria-labelledby="why-title"
      >
        <span
          className="hidden h-11 w-11 shrink-0 items-center justify-center rounded-full bg-blue-600 text-white sm:flex"
          aria-hidden
        >
          <Info size={22} />
        </span>
        <div className="min-w-0 flex-1">
          <h2 id="why-title" className="font-semibold text-blue-950">
            Pourquoi harmoniser les champs ?
          </h2>
          <p className="mt-1 text-sm text-slate-700">
            L'IA peut extraire une même information sous différents noms (ex. : <code>montant_global</code>,{" "}
            <code>total_facture</code>, <code>montant_ttc</code>). Une correspondance validée les associe à un champ
            standard : les données restent cohérentes et exploitables, et la valeur lue sur le document est conservée.
          </p>
        </div>
        <figure className="flex shrink-0 items-center gap-3" aria-label="Exemple : trois noms ramenés à montant_ttc">
          <div className="space-y-1.5">
            {["montant_global", "total_facture", "total_ttc"].map((x) => (
              <code
                key={x}
                className="block rounded-lg bg-white px-2.5 py-1 text-xs font-medium text-slate-800 shadow-sm"
              >
                {x}
              </code>
            ))}
          </div>
          <ArrowRight size={20} className="text-blue-600" aria-hidden />
          <span className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3 py-2 text-sm font-semibold text-white shadow">
            <CheckCircle2 size={16} aria-hidden />
            montant_ttc
          </span>
        </figure>
      </section>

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

      {/* B. Correspondances à vérifier */}
      <section className="card p-5" aria-labelledby="todo-title">
        <Step n={1} id="todo-title" title="Correspondances à vérifier" count={data.counts.proposals}>
          Le système a repéré, dans les documents traités, des noms de champs qui pourraient correspondre à un champ
          standard. Rien n'est appliqué avant votre décision.
        </Step>
        {data.proposals.length === 0 ? (
          <p className="mt-4 rounded-xl bg-slate-50 px-4 py-5 text-center text-sm text-slate-600">
            Aucune correspondance à vérifier. Les nouvelles propositions apparaissent ici lorsqu'un nom non standard est
            vu au moins deux fois.
          </p>
        ) : (
          <ul className="mt-4 space-y-3">
            {data.proposals.map((p) => (
              <li
                key={p.id}
                className="grid gap-3 rounded-xl border border-amber-200 bg-amber-50/60 p-4 md:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)_auto] md:items-center xl:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)_auto_auto]"
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span
                    className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-100 text-amber-700"
                    aria-hidden
                  >
                    <Sparkles size={18} />
                  </span>
                  <div className="min-w-0">
                    <code className="block truncate font-semibold text-slate-900" title={p.alias}>
                      {p.alias}
                    </code>
                    <span className="text-xs text-slate-600">
                      Détecté dans : {p.doc_type ? typeLabel(p.doc_type) : "—"} · {p.occurrences} occurrence
                      {p.occurrences > 1 ? "s" : ""}
                    </span>
                  </div>
                </div>
                <ArrowRight size={18} className="hidden text-slate-500 md:block" aria-label="correspond à" />
                <div className="min-w-0">
                  <code className="block truncate font-semibold text-slate-900">{p.canonical}</code>
                  <span className="text-xs text-slate-600">Champ standard proposé</span>
                </div>
                <span className="inline-flex w-fit items-center gap-1.5 rounded-lg bg-blue-50 px-2.5 py-1.5 text-sm font-medium text-blue-800 ring-1 ring-blue-100">
                  <BarChart3 size={15} aria-hidden />
                  Confiance : {pct(p.confidence)}
                  <InfoTip label="Niveau de confiance">
                    Similarité entre les deux noms, pondérée par la nature des valeurs déjà lues (une date pour un champ
                    date, un montant pour un champ montant). Une confiance élevée ne valide jamais la règle seule.
                  </InfoTip>
                </span>
                {admin ? (
                  <div className="flex flex-wrap gap-2 md:col-span-4 md:justify-end xl:col-span-1">
                    <button type="button" className="btn-primary" disabled={!!busy} onClick={() => approve(p)}>
                      {busy === p.id ? (
                        <Loader2 size={16} className="animate-spin" aria-hidden />
                      ) : (
                        <Check size={16} aria-hidden />
                      )}
                      Approuver
                      <span className="sr-only"> {`${p.alias} vers ${p.canonical}`}</span>
                    </button>
                    <button type="button" className="btn-secondary" disabled={!!busy} onClick={() => setRejecting(p)}>
                      <X size={16} aria-hidden />
                      Refuser
                      <span className="sr-only"> {`${p.alias} vers ${p.canonical}`}</span>
                    </button>
                  </div>
                ) : (
                  <span className="text-xs text-slate-600 md:col-span-4 xl:col-span-1">
                    Décision réservée à l'administrateur
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* C. Correspondances validées */}
      <RulesTable data={data} onView={setViewing} />

      {/* D. Ajout manuel */}
      {admin ? (
        <ManualForm data={data} onAdded={done} />
      ) : (
        <p className="card p-4 text-sm text-slate-600">
          L'ajout manuel de correspondances est réservé à l'administrateur.
        </p>
      )}

      {data.refused.length > 0 && (
        <details className="card p-5">
          <summary className="cursor-pointer text-sm font-semibold text-slate-800">
            Propositions refusées ({data.refused.length}) — ne sont plus proposées et ne sont jamais appliquées
          </summary>
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {data.refused.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
                <code className="text-slate-800">{r.alias}</code>
                <span className="text-slate-500" aria-hidden>
                  ↛
                </span>
                <code className="text-slate-600 line-through decoration-slate-400">{r.canonical}</code>
                <span className="text-xs text-slate-600">
                  Refusée par {r.decided_by ?? "—"}
                  {r.note ? ` · motif : ${r.note}` : ""}
                </span>
                <button
                  type="button"
                  className="ml-auto text-xs text-blue-700 hover:underline"
                  onClick={() => setViewing(r.id)}
                >
                  Voir
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}

      {rejecting && (
        <RejectDialog
          rule={rejecting}
          onDone={async (m) => {
            setRejecting(null);
            await done(m);
          }}
          onClose={() => setRejecting(null)}
        />
      )}
      {viewing && (
        <RuleDialog
          id={viewing}
          admin={admin}
          categories={data.categories}
          onChanged={done}
          onClose={() => setViewing(null)}
        />
      )}
    </div>
  );
}
