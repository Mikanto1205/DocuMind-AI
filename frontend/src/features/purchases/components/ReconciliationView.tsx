import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Link2, Unlink } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { NumberedPager } from "@/shared/components/NumberedPager";
import { useFetch } from "@/shared/hooks/useFetch";
import type { Dossier, Reconciliation } from "@/features/purchases/types";
import { day, DOSSIER, money } from "@/features/purchases/format";
import { Empty, LevelBadge, Loading } from "@/features/purchases/components/shared";

const PAGE = 4;
// Valeur absente : le document correspondant ne figure pas dans le dossier (ou ne porte pas cet article)
const n = (v: number | null | undefined) => (v === null || v === undefined ? "Absent" : v.toLocaleString("fr-FR"));

function DossierCard({ d, canWrite, onDetach }: { d: Dossier; canWrite: boolean; onDetach: (id: string) => void }) {
  const hasCredit = d.items.some((i) => i.q_credit !== undefined);
  const hasQty = d.items.some(
    (i) =>
      i.ordered !== undefined ||
      i.q_delivered !== undefined ||
      i.q_invoice !== undefined ||
      i.q_quote !== undefined ||
      i.q_credit !== undefined,
  );
  return (
    <div className="rounded-xl border border-slate-200 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-semibold text-slate-900">Dossier {d.label}</p>
          <p className="text-xs text-slate-500">
            {d.supplier ?? "Fournisseur non identifié"}
            {d.reasons.length ? ` · ${d.reasons.join(" ; ")}` : ""}
          </p>
        </div>
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${DOSSIER[d.status].tone}`}>
          {DOSSIER[d.status].label}
        </span>
      </div>
      <ol className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
        {d.members.map((m, i) => (
          <li key={m.id} className="flex items-center gap-1.5">
            {i > 0 && <ArrowRight size={12} className="text-slate-400" aria-hidden />}
            <span className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2 py-1">
              <Link to={`/documents/${m.id}`} className="font-medium text-blue-700 hover:underline">
                {m.kind_label}
              </Link>
              <span className="text-slate-500">
                {m.reference ?? ""} {m.date ? `· ${day(m.date)}` : ""}{" "}
                {m.amount ? `· ${money(m.amount, m.currency)}` : ""}
              </span>
              {canWrite && d.members.length > 1 && (
                <button
                  type="button"
                  title="Retirer ce document du dossier (association incorrecte)"
                  aria-label={`Retirer ${m.kind_label} du dossier`}
                  className="ml-1 rounded p-0.5 text-slate-400 hover:bg-white hover:text-red-600"
                  onClick={() => onDetach(m.id)}
                >
                  <Unlink size={12} />
                </button>
              )}
            </span>
          </li>
        ))}
      </ol>
      {hasQty && d.items.length > 0 && (
        <table className="mt-3 w-full table-fixed text-xs">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <th className="th !px-2 w-[34%]">Article</th>
              <th className="th !px-2">Devis</th>
              <th className="th !px-2">Commandé</th>
              <th className="th !px-2">Livré</th>
              <th className="th !px-2">Facturé</th>
              <th className="th !px-2">Prix commande / devis</th>
              <th className="th !px-2">Prix facture</th>
              {hasCredit && <th className="th !px-2">Avoir</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {d.items.map((i) => (
              <tr key={i.label}>
                <td className="td !px-2 !py-1.5">
                  <span className="block truncate" title={i.label}>
                    {i.label}
                  </span>
                </td>
                <td className="td !px-2 !py-1.5 tabular-nums">{n(i.q_quote)}</td>
                <td className="td !px-2 !py-1.5 tabular-nums">{n(i.ordered)}</td>
                <td className="td !px-2 !py-1.5 tabular-nums">{n(i.q_delivered)}</td>
                <td className="td !px-2 !py-1.5 tabular-nums">{n(i.q_invoice)}</td>
                <td className="td !px-2 !py-1.5 tabular-nums">{n(i.p_order ?? i.p_quote)}</td>
                <td className="td !px-2 !py-1.5 tabular-nums">{n(i.p_invoice)}</td>
                {hasCredit && <td className="td !px-2 !py-1.5 tabular-nums">{n(i.q_credit)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {d.gaps.map((g, i) => (
        <p
          key={i}
          className="mt-2 flex flex-wrap items-center gap-2 rounded-lg bg-red-50 px-3 py-1.5 text-xs text-red-800"
        >
          <LevelBadge level={g.level} /> {g.title} — {g.article} : {g.gap}
        </p>
      ))}
      {d.missing.map((m) => (
        <p key={m} className="mt-2 rounded-lg bg-amber-50 px-3 py-1.5 text-xs text-amber-900">
          {m}
        </p>
      ))}
    </div>
  );
}

/** Rapprochement documentaire : dossiers d'achat, écarts, suggestions à confirmer, corrections manuelles tracées. */
export function ReconciliationView({ refresh, canWrite }: { refresh: number; canWrite: boolean }) {
  const { data, loading, error, reload } = useFetch<Reconciliation>("/purchases/reconciliation", {
    r: refresh || undefined,
  });
  const [page, setPage] = useState(1);
  const [msg, setMsg] = useState("");
  useEffect(() => setPage(1), [data?.dossiers.length]);
  if (error)
    return (
      <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
        {error}
      </p>
    );
  if (!data) return loading ? <Loading /> : null;

  const decide = async (a: string, b: string, decision: "associe" | "refuse") => {
    setMsg("");
    try {
      await api.post("/purchases/links", { a, b, decision });
      setMsg(
        decision === "associe"
          ? "Documents associés."
          : "Association refusée : elle ne sera plus proposée ni faite automatiquement.",
      );
      await reload();
    } catch (e) {
      setMsg(errMsg(e));
    }
  };
  const detach = async (d: Dossier, id: string) => {
    for (const m of d.members) if (m.id !== id) await decide(id, m.id, "refuse");
  };
  const visible = data.dossiers.slice((page - 1) * PAGE, page * PAGE);

  return (
    <div className="space-y-4">
      {msg && (
        <p className="rounded-lg bg-slate-100 px-3 py-2 text-sm text-slate-700" role="status">
          {msg}
        </p>
      )}
      <section className="card p-4">
        <h3 className="font-semibold text-slate-900">Dossiers d'achat rapprochés ({data.dossiers.length})</h3>
        <p className="text-xs text-slate-500">
          Rapprochement automatique sur les références écrites (numéro de commande, devis cité, facture d'origine),
          jamais sur un montant seul. Une association incorrecte se retire avec l'icône de déliaison.
        </p>
        {data.dossiers.length === 0 ? (
          <Empty>Aucun document rapprochable pour l'instant.</Empty>
        ) : (
          <div className="mt-3 space-y-3">
            {visible.map((d) => (
              <DossierCard key={d.key} d={d} canWrite={canWrite} onDetach={(id) => detach(d, id)} />
            ))}
          </div>
        )}
        {data.dossiers.length > PAGE && (
          <div className="mt-3">
            <NumberedPager
              page={page}
              pageSize={PAGE}
              total={data.dossiers.length}
              onPage={setPage}
              noun="dossiers"
              label="Pagination des dossiers"
            />
          </div>
        )}
      </section>
      <section className="card p-4">
        <h3 className="flex items-center gap-2 font-semibold text-slate-900">
          <Link2 size={18} className="text-blue-600" aria-hidden />
          Rapprochements à confirmer ({data.suggestions.length})
        </h3>
        <p className="text-xs text-slate-500">
          Même fournisseur, dates proches, mais aucune référence commune : rien n'est associé sans votre accord.
        </p>
        {data.suggestions.length === 0 ? (
          <Empty>Aucune proposition.</Empty>
        ) : (
          <ul className="mt-3 divide-y divide-slate-100">
            {data.suggestions.map((s) => (
              <li key={`${s.a}-${s.b}`} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                <span className="min-w-0">
                  <span className="block truncate font-medium">
                    {s.a_label} ↔ {s.b_label}
                  </span>
                  <span className="text-xs text-slate-500">{s.reason}</span>
                </span>
                {canWrite && (
                  <span className="flex shrink-0 gap-2">
                    <button
                      type="button"
                      className="btn-primary !px-3 !py-1 text-xs"
                      onClick={() => decide(s.a, s.b, "associe")}
                    >
                      Associer
                    </button>
                    <button
                      type="button"
                      className="btn-secondary !px-3 !py-1 text-xs"
                      onClick={() => decide(s.a, s.b, "refuse")}
                    >
                      Refuser
                    </button>
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
