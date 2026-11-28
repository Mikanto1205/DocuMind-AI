import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ExternalLink, FileSearch } from "lucide-react";
import { Dialog } from "@/shared/components/Dialog";
import { NumberedPager } from "@/shared/components/NumberedPager";
import { useFetch } from "@/shared/hooks/useFetch";
import { EVENT_LABELS, fmtDate, humanize, STATUS_LABELS } from "@/shared/utils";
import type { DocDetail, DocRow } from "@/features/purchases/types";
import { day, DOSSIER, money } from "@/features/purchases/format";
import { Empty, LevelBadge, Loading } from "@/features/purchases/components/shared";

const PAGE = 4;

export function PurchaseDocDialog({ id, onClose }: { id: string; onClose: () => void }) {
  const { data, error } = useFetch<DocDetail>(`/purchases/documents/${id}`);
  return (
    <Dialog
      title={data ? `${data.kind_label} — ${data.reference ?? data.filename}` : "Document"}
      onClose={onClose}
      width="max-w-3xl"
    >
      {error && <p className="text-sm text-red-600">{error}</p>}
      {!data ? (
        <Loading />
      ) : (
        <div className="space-y-4 text-sm">
          <p className="text-slate-600">
            {data.filename} · {data.supplier ?? "fournisseur non lu"}
            {data.supplier_nif ? ` (NIF ${data.supplier_nif})` : ""} · {day(data.date)} ·{" "}
            {money(data.amount, data.currency)} · {STATUS_LABELS[data.status] ?? data.status}
          </p>
          <Link to={`/documents/${data.id}`} className="btn-secondary inline-flex !py-1.5 text-sm">
            <ExternalLink size={15} aria-hidden />
            Aperçu du document original et texte OCR complet
          </Link>
          <section>
            <p className="font-semibold">Données structurées</p>
            <dl className="mt-1 grid gap-x-4 gap-y-1 sm:grid-cols-2">
              {data.fields.slice(0, 16).map((f) => (
                <div key={f.name} className="flex justify-between gap-2 border-b border-slate-100 py-0.5">
                  <dt className="text-slate-500">{humanize(f.name)}</dt>
                  <dd className="truncate font-medium" title={f.value}>
                    {f.value}
                  </dd>
                </div>
              ))}
            </dl>
          </section>
          {data.lines.length > 0 && (
            <section>
              <p className="font-semibold">Articles (vérifiés : quantité × prix = total)</p>
              <ul className="mt-1 space-y-0.5">
                {data.lines.map((l, i) => (
                  <li key={i} className="flex justify-between gap-2">
                    <span className="truncate">{l.description}</span>
                    <span className="shrink-0 tabular-nums text-slate-600">
                      {l.quantity ?? "quantité non lue"}
                      {l.delivered !== null ? ` (livré ${l.delivered})` : ""} ×{" "}
                      {l.unit_price?.toLocaleString("fr-FR") ?? "prix non lu"} ={" "}
                      {l.total?.toLocaleString("fr-FR") ?? "total non lu"}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <section>
            <p className="font-semibold">Résultats des contrôles</p>
            {data.controls.length || data.system_anomalies.length ? (
              <ul className="mt-1 space-y-1">
                {data.controls.map((a) => (
                  <li key={a.key} className="flex items-center justify-between gap-2">
                    <span>{a.title}</span>
                    <LevelBadge level={a.level} />
                  </li>
                ))}
                {data.system_anomalies.map((a, i) => (
                  <li key={i} className="text-slate-600">
                    Contrôle à l'import : {a.message}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-emerald-700">Aucune anomalie.</p>
            )}
          </section>
          <section>
            <p className="font-semibold">Documents associés</p>
            {data.dossier ? (
              <p className="mt-1">
                <span className={`mr-2 rounded-full px-2 py-0.5 text-xs ${DOSSIER[data.dossier.status].tone}`}>
                  {DOSSIER[data.dossier.status].label}
                </span>
                {data.dossier.members
                  .filter((m) => m.id !== data.id)
                  .map((m) => `${m.kind_label} ${m.reference ?? ""}`)
                  .join(" · ") || "Aucun autre document"}
              </p>
            ) : (
              <p className="text-slate-500">Aucun document rapproché.</p>
            )}
          </section>
          <section>
            <p className="font-semibold">Historique des validations et corrections</p>
            {data.history.length ? (
              <ul className="mt-1 space-y-0.5 text-slate-600">
                {data.history.map((h, i) => (
                  <li key={i}>
                    {EVENT_LABELS[h.action] ?? humanize(h.action)} · {fmtDate(h.at)}
                    {h.user ? ` · ${h.user}` : ""}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-slate-500">Aucun événement.</p>
            )}
          </section>
        </div>
      )}
    </Dialog>
  );
}

/** Documents d'achat analysés : filtres, recherche, pagination par 4, fiche détaillée. */
export function DocumentsView({ params }: { params: Record<string, unknown> }) {
  const { data, loading, error } = useFetch<DocRow[]>("/purchases/documents", params);
  const [kind, setKind] = useState("");
  const [supplier, setSupplier] = useState("");
  const [status, setStatus] = useState("");
  const [withAnomalies, setWithAnomalies] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);
  const kinds = useMemo(() => [...new Map((data ?? []).map((d) => [d.kind, d.kind_label])).entries()], [data]);
  const suppliers = useMemo(
    () => [...new Set((data ?? []).map((d) => d.supplier).filter(Boolean))].sort() as string[],
    [data],
  );
  const rows = (data ?? [])
    .filter(
      (d) =>
        (!kind || d.kind === kind) &&
        (!supplier || d.supplier === supplier) &&
        (!status || d.status === status) &&
        (!withAnomalies || (withAnomalies === "oui" ? d.anomalies > 0 : d.anomalies === 0)) &&
        (!search.trim() ||
          [d.filename, d.reference, d.supplier].some((x) => x?.toLowerCase().includes(search.trim().toLowerCase()))),
    )
    .sort((a, b) => (b.date ?? "").localeCompare(a.date ?? ""));
  useEffect(() => setPage(1), [kind, supplier, status, withAnomalies, search]);
  if (error)
    return (
      <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
        {error}
      </p>
    );
  if (!data) return loading ? <Loading /> : null;
  const visible = rows.slice((page - 1) * PAGE, page * PAGE);

  return (
    <section className="card p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="mr-auto font-semibold text-slate-900">Documents analysés ({rows.length})</h3>
        <input
          type="search"
          className="input !w-48 !py-1.5 text-sm"
          placeholder="Nom, référence…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          aria-label="Rechercher un document d'achat"
        />
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
          aria-label="Type de document"
        >
          <option value="">Tous les types</option>
          {kinds.map(([k, l]) => (
            <option key={k} value={k}>
              {l}
            </option>
          ))}
        </select>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={supplier}
          onChange={(e) => setSupplier(e.target.value)}
          aria-label="Fournisseur"
        >
          <option value="">Tous les fournisseurs</option>
          {suppliers.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          aria-label="Statut"
        >
          <option value="">Tous les statuts</option>
          {["a_valider", "valide", "integre"].map((s) => (
            <option key={s} value={s}>
              {STATUS_LABELS[s] ?? s}
            </option>
          ))}
        </select>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={withAnomalies}
          onChange={(e) => setWithAnomalies(e.target.value)}
          aria-label="Anomalies"
        >
          <option value="">Avec ou sans anomalie</option>
          <option value="oui">Avec anomalies</option>
          <option value="non">Sans anomalie</option>
        </select>
      </div>
      {rows.length === 0 ? (
        <Empty>Aucun document pour ces filtres.</Empty>
      ) : (
        <table className="mt-3 w-full table-fixed text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <th className="th !px-2 w-[22%]">Document</th>
              <th className="th !px-2 w-[14%]">Type</th>
              <th className="th !px-2 w-[17%]">Fournisseur</th>
              <th className="th !px-2 w-[10%]">Date</th>
              <th className="th !px-2 w-[14%] text-right">Montant</th>
              <th className="th !px-2 w-[10%]">Statut</th>
              <th className="th !px-2 w-[8%]">Anomalies</th>
              <th className="th !px-2 w-[5%]">
                <span className="sr-only">Action</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {visible.map((d) => (
              <tr key={d.id} className="cursor-pointer hover:bg-slate-50" onClick={() => setOpen(d.id)}>
                <td className="td !px-2 !py-2.5">
                  <span className="block truncate font-medium" title={d.filename}>
                    {d.reference ?? d.filename}
                  </span>
                  <span className="text-[11px] text-slate-500">importé le {day(d.imported_at)}</span>
                </td>
                <td className="td !px-2 !py-2.5">
                  <span className="block truncate">{d.kind_label}</span>
                </td>
                <td className="td !px-2 !py-2.5">
                  <span className="block truncate" title={d.supplier ?? ""}>
                    {d.supplier ?? "Non identifié"}
                  </span>
                </td>
                <td className="td !px-2 !py-2.5 whitespace-nowrap">{day(d.date)}</td>
                <td className="td !px-2 !py-2.5 text-right tabular-nums">
                  <span className="block truncate">{money(d.amount, d.currency)}</span>
                </td>
                <td className="td !px-2 !py-2.5 text-xs">{STATUS_LABELS[d.status] ?? d.status}</td>
                <td className="td !px-2 !py-2.5 tabular-nums">{d.anomalies || "Aucune"}</td>
                <td className="td !px-2 !py-2.5 text-right">
                  <button
                    type="button"
                    className="rounded p-1 text-blue-700 hover:bg-blue-50"
                    aria-label={`Détail de ${d.filename}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      setOpen(d.id);
                    }}
                  >
                    <FileSearch size={15} />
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
            noun="documents"
            label="Pagination des documents d'achat"
          />
        </div>
      )}
      {open && <PurchaseDocDialog id={open} onClose={() => setOpen(null)} />}
    </section>
  );
}
