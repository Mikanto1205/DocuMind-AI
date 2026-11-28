import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDownCircle, ArrowUpCircle } from "lucide-react";
import { NumberedPager } from "@/shared/components/NumberedPager";
import type { ForecastFlow } from "@/features/finance/types";
import { dateOnly, money } from "@/features/finance/format";

const PAGE_SIZE = 4;

/** Encaissements ou décaissements à venir : échéance, montant, retard, nature (confirmé / estimé). */
export function FlowTable({
  title,
  kind,
  flows,
  undated,
  empty,
}: {
  title: string;
  kind: ForecastFlow["kind"];
  flows: ForecastFlow[];
  undated: ForecastFlow[];
  empty: string;
}) {
  const items = [...flows, ...undated].filter((f) => f.kind === kind);
  const [page, setPage] = useState(1);
  const pages = Math.max(1, Math.ceil(items.length / PAGE_SIZE));
  useEffect(() => {
    setPage((p) => Math.min(p, pages));
  }, [pages]);
  const visible = items.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  const Icon = kind === "encaissement" ? ArrowUpCircle : ArrowDownCircle;

  return (
    <section className="card flex min-w-0 flex-col p-4 fit:min-h-0 card-scroll">
      <h3 className="flex items-center gap-2 font-semibold text-slate-900">
        <Icon size={18} className={kind === "encaissement" ? "text-emerald-600" : "text-red-600"} aria-hidden />
        {title}
      </h3>
      {items.length === 0 ? (
        <p className="mt-3 flex flex-1 items-center justify-center rounded-lg bg-slate-50 p-4 text-center text-sm text-slate-500">
          {empty}
        </p>
      ) : (
        <>
          <table className="mt-3 w-full table-fixed text-sm">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                <th className="th !px-3 w-[36%]">Origine</th>
                <th className="th !px-3 w-[22%]">Date prévue</th>
                <th className="th !px-3 w-[24%] text-right">Montant</th>
                <th className="th !px-3 w-[18%]">Nature</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visible.map((f, i) => (
                <tr key={`${f.document?.id ?? f.party}-${f.date}-${i}`}>
                  <td className="td !px-3 !py-2.5">
                    {f.document ? (
                      <Link
                        to={`/documents/${f.document.id}`}
                        className="block truncate font-medium text-blue-700 hover:underline"
                        title={f.document.filename}
                        dir="auto"
                      >
                        {f.party ?? f.document.filename}
                      </Link>
                    ) : (
                      <span className="block truncate font-medium text-slate-800" title={f.basis}>
                        {f.party}
                      </span>
                    )}
                    <span className="block truncate text-xs text-slate-500" title={f.basis ?? f.source}>
                      {f.source}
                      {f.reference ? ` · ${f.reference}` : ""}
                    </span>
                  </td>
                  <td className="td !px-3 !py-2.5 text-slate-600">
                    {f.date ? dateOnly(f.date) : <i className="text-slate-400">Sans échéance</i>}
                    {f.late_days > 0 && (
                      <span
                        className="block whitespace-nowrap text-xs font-medium text-red-600"
                        title={`Échue le ${dateOnly(f.due)}`}
                      >
                        Retard : {f.late_days} j
                      </span>
                    )}
                  </td>
                  <td className="td !px-3 !py-2.5 text-right tabular-nums font-medium">
                    <span className="block truncate" title={money(f.amount, f.currency)}>
                      {money(f.amount, f.currency)}
                    </span>
                  </td>
                  <td className="td !px-3 !py-2.5">
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                        f.nature === "confirme" ? "bg-emerald-50 text-emerald-700" : "bg-violet-50 text-violet-700"
                      }`}
                    >
                      {f.nature === "confirme" ? "Confirmé" : "Estimé"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {items.length > PAGE_SIZE && (
            <div className="mt-3">
              <NumberedPager
                page={page}
                pageSize={PAGE_SIZE}
                total={items.length}
                onPage={setPage}
                noun={kind === "encaissement" ? "encaissements" : "décaissements"}
                label={`Pagination : ${title}`}
              />
            </div>
          )}
        </>
      )}
    </section>
  );
}
