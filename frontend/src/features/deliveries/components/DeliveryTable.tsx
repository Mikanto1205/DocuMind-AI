import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Circle, ExternalLink, Eye, ListChecks } from "lucide-react";
import { Dialog } from "@/shared/components/Dialog";
import { NumberedPager } from "@/shared/components/NumberedPager";
import StatusBadge from "@/shared/components/StatusBadge";
import { Box, Empty, LevelBadge } from "@/features/purchases/components/shared";
import type { DeliveryRow } from "@/features/deliveries/types";
import { CONTROL, day, FLOW, STATUS } from "@/features/deliveries/format";

const PAGE = 4;
const qty = (n: number | null) => (n === null ? "Non lue" : n.toLocaleString("fr-FR"));

function Pill({ tone, children }: { tone: string; children: string }) {
  return (
    <span
      className={`inline-block rounded-full px-2 py-0.5 text-xs md:whitespace-nowrap fit:whitespace-normal font-medium ${tone}`}
    >
      {children}
    </span>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-slate-50 px-3 py-2">
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="truncate font-medium text-slate-900" title={value}>
        {value}
      </dd>
    </div>
  );
}

/** Détail d'une livraison : dates, articles commandés / livrés, pièces de la chaîne documentaire, contrôles. */
function DeliveryDialog({ row, inUse, onClose }: { row: DeliveryRow; inUse: Set<string>; onClose: () => void }) {
  return (
    <Dialog title={`${row.kind_label} ${row.reference}`} onClose={onClose} width="max-w-3xl">
      <div className="space-y-4 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <Pill tone={FLOW[row.flow].tone}>{`Livraison ${FLOW[row.flow].label.toLowerCase()}`}</Pill>
          <Pill tone={STATUS[row.status].tone}>{STATUS[row.status].label}</Pill>
          <Pill tone={CONTROL[row.control].tone}>{`Contrôle : ${CONTROL[row.control].label.toLowerCase()}`}</Pill>
          <StatusBadge status={row.doc_status} />
        </div>
        <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          <Field label={row.flow === "sortante" ? "Client" : "Fournisseur"} value={row.party ?? "Non identifié"} />
          <Field label="Transporteur" value={row.carrier ?? "Non indiqué"} />
          <Field label="Commande liée" value={row.order ?? "Non indiquée"} />
          <Field label="Date d'expédition" value={row.shipped ? day(row.shipped) : "Non indiquée"} />
          <Field label="Date prévue" value={row.planned ? day(row.planned) : "Non indiquée"} />
          <Field
            label="Date de livraison"
            value={row.actual ? day(row.actual) : `Non indiquée (document du ${day(row.document_date)})`}
          />
          {row.remainder_due && (
            <Field
              label="Reliquat attendu au plus tard le"
              value={`${day(row.remainder_due)}${row.late_days ? ` · dépassé de ${row.late_days} j` : ""}`}
            />
          )}
        </dl>

        <div>
          <p className="font-semibold">Articles</p>
          {row.lines.length ? (
            <table className="mt-1 w-full table-fixed">
              <thead className="border-b border-slate-200 bg-slate-50">
                <tr>
                  <th className="th !px-2 w-[56%]">Article</th>
                  <th className="th !px-2 w-[22%] text-right">Commandée</th>
                  <th className="th !px-2 w-[22%] text-right">Livrée</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {row.lines.map((ln, i) => {
                  const gap = ln.ordered !== null && ln.delivered !== null && ln.ordered !== ln.delivered;
                  return (
                    <tr key={i} className={gap ? "bg-amber-50/60" : ""}>
                      <td className="td !px-2 !py-1.5">
                        <span className="block truncate" title={ln.description}>
                          {ln.description}
                        </span>
                        {ln.ref && <span className="text-[11px] text-slate-500">{ln.ref}</span>}
                      </td>
                      <td className="td !px-2 !py-1.5 text-right tabular-nums">{qty(ln.ordered)}</td>
                      <td
                        className={`td !px-2 !py-1.5 text-right tabular-nums ${gap ? "font-semibold text-amber-800" : ""}`}
                      >
                        {qty(ln.delivered)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ) : (
            <Empty>Aucun tableau d'articles lisible sur ce document.</Empty>
          )}
        </div>

        <div>
          <p className="font-semibold">Documents justificatifs</p>
          <ul className="mt-1 grid gap-1 sm:grid-cols-2">
            {row.chain
              .filter((c) => c.present || inUse.has(c.key))
              .map((c) => (
                <li key={c.key} className="flex items-center gap-1.5">
                  {c.present ? (
                    <CheckCircle2 size={15} className="text-emerald-600" aria-hidden />
                  ) : (
                    <Circle size={15} className="text-red-400" aria-hidden />
                  )}
                  <span className={c.present ? "text-slate-800" : "text-red-700"}>
                    {c.label} : {c.present ? "rattaché" : "manquant"}
                  </span>
                </li>
              ))}
          </ul>
        </div>

        <div>
          <p className="font-semibold">Contrôles</p>
          {row.anomalies.length ? (
            <ul className="mt-1 space-y-2">
              {row.anomalies.map((a, i) => (
                <li key={i} className="rounded-lg border border-slate-100 p-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium">{a.type_label}</span>
                    <LevelBadge level={a.level} />
                  </div>
                  <p className="mt-0.5 text-slate-600">{a.description}</p>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>Aucune anomalie détectée sur cette livraison.</Empty>
          )}
        </div>

        <Link
          to={`/documents/${row.id}`}
          className="inline-flex items-center gap-1 font-medium text-blue-700 hover:underline"
        >
          <ExternalLink size={14} aria-hidden />
          Ouvrir le document {row.filename}
        </Link>
      </div>
    </Dialog>
  );
}

/** Bloc 6 — Historique des livraisons : tableau paginé sans défilement horizontal ; le détail s'ouvre en fenêtre. */
export function DeliveryTable({
  rows,
  inUse,
  className = "",
}: {
  rows: DeliveryRow[];
  inUse: Set<string>;
  className?: string;
}) {
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<DeliveryRow | null>(null);
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  useEffect(() => setPage(1), [rows]);
  useEffect(() => {
    setPage((p) => Math.min(p, pages));
  }, [pages]);

  return (
    <Box
      scroll
      className={className}
      icon={<ListChecks size={18} className="text-blue-600" aria-hidden />}
      title={`Historique des livraisons (${rows.length})`}
    >
      {rows.length === 0 ? (
        <Empty>Aucune livraison sur la période et le flux choisis.</Empty>
      ) : (
        <table className="mt-3 w-full table-fixed text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <th className="th !px-2 w-[30%] md:w-[17%]">Référence</th>
              <th className="hidden md:table-cell th !px-2 w-[10%]">Type</th>
              <th className="th !px-2 w-[30%] md:w-[20%]">Fournisseur / client</th>
              <th className="hidden md:table-cell th !px-2 w-[11%]">Date prévue</th>
              <th className="hidden md:table-cell th !px-2 w-[11%]">Date réelle</th>
              <th className="th !px-2 w-[28%] md:w-[14%]">Statut</th>
              <th className="hidden md:table-cell th !px-2 w-[12%]">Contrôle</th>
              <th className="th !px-2 w-[12%] md:w-[5%]">
                <span className="sr-only">Détail</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.slice((page - 1) * PAGE, page * PAGE).map((r) => (
              <tr key={r.id} className="cursor-pointer hover:bg-slate-50" onClick={() => setOpen(r)}>
                <td className="td !px-2 !py-2">
                  <span className="block truncate font-medium" title={r.reference}>
                    {r.reference}
                  </span>
                  <span className="text-[11px] text-slate-500">{r.kind_label}</span>
                </td>
                <td className="hidden md:table-cell td !px-2 !py-2">
                  <Pill tone={FLOW[r.flow].tone}>{FLOW[r.flow].label}</Pill>
                </td>
                <td className="td !px-2 !py-2">
                  <span className="block truncate" title={r.party ?? undefined}>
                    {r.party ?? "Non identifié"}
                  </span>
                  {r.carrier && <span className="block truncate text-[11px] text-slate-500">{r.carrier}</span>}
                </td>
                <td className="hidden md:table-cell td !px-2 !py-2 tabular-nums">
                  {r.planned ? day(r.planned) : <span className="text-xs text-slate-500">Non indiquée</span>}
                </td>
                <td className="hidden md:table-cell td !px-2 !py-2 tabular-nums">
                  {r.actual ? (
                    day(r.actual)
                  ) : (
                    <span className="text-xs text-slate-500" title={`Date du document : ${day(r.document_date)}`}>
                      Non indiquée
                    </span>
                  )}
                </td>
                <td className="td !px-2 !py-2">
                  <Pill tone={STATUS[r.status].tone}>{STATUS[r.status].label}</Pill>
                </td>
                <td className="hidden md:table-cell td !px-2 !py-2">
                  <Pill tone={CONTROL[r.control].tone}>{CONTROL[r.control].label}</Pill>
                </td>
                <td className="td !px-1 !py-2 text-right">
                  <button
                    type="button"
                    className="rounded p-1 text-blue-700 hover:bg-blue-50"
                    onClick={(e) => {
                      e.stopPropagation();
                      setOpen(r);
                    }}
                    aria-label={`Détail de la livraison ${r.reference}`}
                  >
                    <Eye size={16} aria-hidden />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {rows.length > PAGE && (
        <div className="mt-3">
          <NumberedPager
            page={page}
            pageSize={PAGE}
            total={rows.length}
            onPage={setPage}
            noun="livraisons"
            label="Pagination des livraisons"
          />
        </div>
      )}
      {open && <DeliveryDialog row={open} inUse={inUse} onClose={() => setOpen(null)} />}
    </Box>
  );
}
