import { useState } from "react";
import { Eye } from "lucide-react";
import type { AliasData } from "@/features/quality/types";
import { Pager } from "@/features/quality/components/integrity/ui";
import { AliasStatusPill, Step } from "@/features/quality/components/harmonization/parts";

const SIZE = 4;

/** Correspondances validées (et désactivées) : chargées depuis la base, 4 par page. */
export function RulesTable({ data, onView }: { data: AliasData; onView: (id: string) => void }) {
  const [page, setPage] = useState(1);
  const [showBuiltin, setShowBuiltin] = useState(false);
  const rows = data.rules;
  const pages = Math.max(1, Math.ceil(rows.length / SIZE));
  const current = Math.min(page, pages);
  const shown = rows.slice((current - 1) * SIZE, current * SIZE);

  return (
    <section className="card overflow-hidden" aria-labelledby="rules-title">
      <div className="p-5 pb-3">
        <Step n={2} id="rules-title" title="Correspondances déjà validées" count={data.counts.validated}>
          Ces règles sont appliquées automatiquement lors de l'extraction des prochains documents, pour les types de
          documents qui comportent le champ standard. Les documents déjà traités ne sont pas modifiés.
        </Step>
      </div>
      {rows.length === 0 ? (
        <p className="mx-5 mb-4 rounded-xl bg-slate-50 px-4 py-5 text-center text-sm text-slate-600">
          Aucune règle validée pour l'instant : approuvez une proposition ou ajoutez une correspondance ci-dessous.
        </p>
      ) : (
        <div className="overflow-x-auto px-3 sm:px-5">
          <table className="w-full sm:min-w-[640px] text-left text-sm">
            <caption className="sr-only">Correspondances validées</caption>
            <thead className="bg-slate-50 text-xs text-slate-600">
              <tr>
                <th scope="col" className="rounded-l-lg px-3 py-2.5 font-semibold">
                  Nom alternatif
                </th>
                <th scope="col" className="px-3 py-2.5 font-semibold">
                  Champ standard
                </th>
                <th scope="col" className="px-3 py-2.5 font-semibold">
                  Statut
                </th>
                <th scope="col" className="hidden px-3 py-2.5 text-right font-semibold sm:table-cell">
                  Utilisations
                </th>
                <th scope="col" className="rounded-r-lg px-3 py-2.5 text-right font-semibold">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id} className="border-b border-slate-100 last:border-0">
                  <td className="px-3 py-2.5">
                    <code className="break-all font-medium text-slate-900">{r.alias}</code>
                  </td>
                  <td className="px-3 py-2.5">
                    <code className="break-all text-slate-800">{r.canonical}</code>
                  </td>
                  <td className="px-3 py-2.5">
                    <AliasStatusPill status={r.status} />
                  </td>
                  <td
                    className="hidden px-3 py-2.5 text-right tabular-nums text-slate-700 sm:table-cell"
                    title="Champs harmonisés par cette règle"
                  >
                    {r.applied}
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    <button type="button" className="btn-secondary !px-2.5 !py-1" onClick={() => onView(r.id)}>
                      <Eye size={14} aria-hidden />
                      Voir<span className="sr-only"> la correspondance {r.alias}</span>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pager page={current} total={rows.length} size={SIZE} onPage={setPage} label="correspondances validées" />
      <div className="border-t border-slate-100 px-5 py-3 text-sm text-slate-600">
        {data.builtin.count} correspondances intégrées à DocuMind s'appliquent aussi (ex. <code>total_ttc</code> →{" "}
        <code>montant_ttc</code>).{" "}
        <button
          type="button"
          className="text-blue-700 hover:underline"
          aria-expanded={showBuiltin}
          onClick={() => setShowBuiltin((v) => !v)}
        >
          {showBuiltin ? "Masquer la liste" : "Afficher la liste"}
        </button>
        {showBuiltin && (
          <ul className="mt-2 grid max-h-56 grid-cols-1 gap-x-6 gap-y-1 overflow-y-auto text-xs sm:grid-cols-2 lg:grid-cols-3">
            {data.builtin.items.map((b) => (
              <li key={b.alias}>
                <code>{b.alias}</code> → <code>{b.canonical}</code>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
