import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Eye, Truck } from "lucide-react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { Dialog } from "@/shared/components/Dialog";
import { NumberedPager } from "@/shared/components/NumberedPager";
import { useFetch } from "@/shared/hooks/useFetch";
import type { SupplierDetail, SupplierRow } from "@/features/purchases/types";
import { day, money, monthLabel } from "@/features/purchases/format";
import { Box, Empty, LevelBadge, Loading } from "@/features/purchases/components/shared";

const PAGE = 4;

/** Fiche d'un fournisseur (fenêtre) : documents, dépenses par mois, prix pratiqués, anomalies. */
function SupplierDialog({ supplierKey, onClose }: { supplierKey: string; onClose: () => void }) {
  const { data, error } = useFetch<SupplierDetail>("/purchases/suppliers/detail", { key: supplierKey });
  const byKind = (data?.documents ?? []).reduce<Record<string, number>>(
    (m, d) => ({ ...m, [d.kind_label]: (m[d.kind_label] ?? 0) + 1 }),
    {},
  );
  return (
    <Dialog title={data?.name ?? "Fiche du fournisseur"} onClose={onClose} width="max-w-4xl">
      {error && <p className="text-sm text-red-600">{error}</p>}
      {!data ? (
        !error && <Loading />
      ) : (
        <div className="space-y-4 text-sm">
          <p className="text-xs text-slate-500">
            NIF : {data.nif.join(", ") || "non lu"} · {data.categories.join(", ")}
          </p>
          <div className="flex flex-wrap gap-2 text-xs">
            {Object.entries(byKind).map(([k, n]) => (
              <span key={k} className="rounded-full bg-slate-100 px-2.5 py-1">
                {k} : {n}
              </span>
            ))}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              <p className="font-semibold">Historique des documents</p>
              <ul className="mt-1 divide-y divide-slate-100">
                {data.documents.slice(0, 8).map((d) => (
                  <li key={d.id} className="flex justify-between gap-2 py-1.5">
                    <Link to={`/documents/${d.id}`} className="min-w-0 truncate text-blue-700 hover:underline">
                      {d.kind_label} {d.reference ?? d.filename}
                    </Link>
                    <span className="shrink-0 tabular-nums text-slate-600">
                      {day(d.date)} · {money(d.amount, d.currency)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <p className="font-semibold">Dépenses par mois</p>
              {data.monthly.length ? (
                <div className="h-36">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.monthly}>
                      <XAxis dataKey="month" tickFormatter={monthLabel} tick={{ fontSize: 10, fill: "#64748b" }} />
                      <Tooltip
                        labelFormatter={(v) => monthLabel(String(v))}
                        formatter={(v) => [money(Number(v), data.currency), "Achats"]}
                      />
                      <Bar dataKey="amount" fill="#2563eb" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <Empty>Aucune facture avec un montant lisible.</Empty>
              )}
            </div>
            <div>
              <p className="font-semibold">Prix pratiqués</p>
              {data.prices.length ? (
                <ul className="mt-1 space-y-1">
                  {data.prices.slice(0, 6).map((p, i) => (
                    <li key={i} className="flex justify-between gap-2">
                      <span className="min-w-0 truncate">{p.article}</span>
                      <span className="shrink-0 tabular-nums">
                        {money(p.price, p.currency)} · {p.document}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty>Aucun prix unitaire lisible sur ses documents.</Empty>
              )}
            </div>
            <div>
              <p className="font-semibold">Anomalies</p>
              {data.anomalies.length ? (
                <ul className="mt-1 space-y-1">
                  {data.anomalies.slice(0, 6).map((a) => (
                    <li key={a.key} className="flex justify-between gap-2">
                      <span className="min-w-0 truncate">{a.title}</span>
                      <LevelBadge level={a.level} />
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty>Aucune anomalie.</Empty>
              )}
            </div>
          </div>
          <p className="text-xs text-slate-500">{data.notes.join(" ")}</p>
        </div>
      )}
    </Dialog>
  );
}

/** Bloc 3 — Performance des fournisseurs : tableau compact ; un clic ouvre la fiche du fournisseur. */
export function SuppliersView({ params, className = "" }: { params: Record<string, unknown>; className?: string }) {
  const { data, loading, error } = useFetch<SupplierRow[]>("/purchases/suppliers", params);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);
  const needle = search.trim().toLowerCase();
  const rows = (data ?? []).filter((s) => !needle || [s.name, s.nif].some((x) => x?.toLowerCase().includes(needle)));
  useEffect(() => setPage(1), [search]);
  const visible = rows.slice((page - 1) * PAGE, page * PAGE);

  return (
    <Box
      scroll
      className={className}
      icon={<Truck size={18} className="text-blue-600" aria-hidden />}
      title={`Performance des fournisseurs${data ? ` (${rows.length})` : ""}`}
      action={
        <input
          type="search"
          className="input !w-44 !py-1 text-sm"
          placeholder="Nom ou NIF…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          aria-label="Rechercher un fournisseur"
        />
      }
    >
      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
      {!data ? (
        loading && (
          <div className="mt-3">
            <Loading />
          </div>
        )
      ) : rows.length === 0 ? (
        <Empty>Aucun fournisseur identifié.</Empty>
      ) : (
        <table className="mt-3 w-full table-fixed text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <th className="th !px-2 w-[34%]">Fournisseur</th>
              <th className="th !px-2 w-[13%]">Commandes</th>
              <th className="th !px-2 w-[20%] text-right">Montant total</th>
              <th className="th !px-2 w-[20%] text-right">Prix moyen</th>
              <th className="th !px-2 w-[13%]">Retards</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {visible.map((s) => (
              <tr key={s.key} className="cursor-pointer hover:bg-slate-50" onClick={() => setOpen(s.key)}>
                <td className="td !px-2 !py-2">
                  <button
                    type="button"
                    className="flex w-full min-w-0 items-center gap-1.5 text-left"
                    onClick={(e) => {
                      e.stopPropagation();
                      setOpen(s.key);
                    }}
                    aria-label={`Fiche du fournisseur ${s.name}`}
                  >
                    <Eye size={14} className="shrink-0 text-blue-600" aria-hidden />
                    <span className="truncate font-medium" title={s.name}>
                      {s.name}
                    </span>
                  </button>
                  <span className="text-[11px] text-slate-500">
                    {s.invoices} facture(s){s.anomalies ? ` · ${s.anomalies} anomalie(s)` : ""}
                  </span>
                </td>
                <td className="td !px-2 !py-2 tabular-nums">{s.orders}</td>
                <td className="td !px-2 !py-2 text-right tabular-nums">
                  {s.total ? money(s.total, s.currency) : "Aucun montant"}
                </td>
                <td className="td !px-2 !py-2 text-right tabular-nums" title="Montant moyen par facture">
                  {s.average !== null ? money(s.average, s.currency) : "Non calculable"}
                </td>
                <td
                  className="td !px-2 !py-2 text-xs text-slate-500"
                  title="Non mesurable : aucune date de livraison prévue sur les commandes"
                >
                  Non mesuré
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {rows.length > PAGE && (
        <div className="mt-auto pt-3">
          <NumberedPager
            page={page}
            pageSize={PAGE}
            total={rows.length}
            onPage={setPage}
            noun="fournisseurs"
            label="Pagination des fournisseurs"
          />
        </div>
      )}
      <p className="mt-2 text-xs text-slate-500">
        Prix moyen = montant moyen par facture. Retards : non mesurables sans date de livraison prévue sur les
        commandes.
      </p>
      {open && <SupplierDialog key={open} supplierKey={open} onClose={() => setOpen(null)} />}
    </Box>
  );
}
