import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDown, ArrowUp, ArrowUpDown, ExternalLink, FileSearch, FolderOpen, Lock } from "lucide-react";
import { Dialog } from "@/shared/components/Dialog";
import { NumberedPager } from "@/shared/components/NumberedPager";
import { STATUS_LABELS } from "@/shared/utils";
import type { HrOverview, HrRow, Level } from "@/features/hr/types";
import { day, humanMessage, LEVEL, VERDICT } from "@/features/hr/format";

const PAGE = 4;
const RANK: Record<string, number> = { eleve: 3, modere: 2, faible: 1 };
type SortKey = "name" | "date" | "level";

/** Documents RH : 12 catégories, recherche, filtres, tri, 4 lignes par page, document original et résultat d'analyse. */
export function HrDocuments({ data, search }: { data: HrOverview; search: string }) {
  const [category, setCategory] = useState("");
  const [verdict, setVerdict] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "date", dir: -1 });
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<HrRow | null>(null);

  const rows = useMemo(() => {
    const s = search.trim().toLowerCase();
    const list = data.rows.filter(
      (r) =>
        (!category || r.category === category) &&
        (!verdict || r.verdict === verdict) &&
        (!s || [r.name, r.filename, r.type, r.employee].some((x) => x?.toLowerCase().includes(s))),
    );
    const val = (r: HrRow) =>
      sort.key === "level" ? (RANK[r.level ?? ""] ?? 0) : sort.key === "date" ? (r.date ?? "") : r.name.toLowerCase();
    return [...list].sort((a, b) => (val(a) < val(b) ? -1 : val(a) > val(b) ? 1 : 0) * sort.dir);
  }, [data.rows, search, category, verdict, sort]);
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const visible = rows.slice((page - 1) * PAGE, page * PAGE);
  useEffect(() => setPage(1), [search, category, verdict, sort, data.rows]);
  useEffect(() => {
    setPage((p) => Math.min(p, pages));
  }, [pages]);

  const head = (key: SortKey, label: string, cls: string) => {
    const active = sort.key === key;
    const Icon = !active ? ArrowUpDown : sort.dir === 1 ? ArrowUp : ArrowDown;
    return (
      <th className={`th !px-3 ${cls}`} aria-sort={active ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
        <button
          type="button"
          className="inline-flex items-center gap-1 uppercase"
          onClick={() =>
            setSort((x) => (x.key === key ? { key, dir: x.dir === 1 ? -1 : 1 } : { key, dir: key === "name" ? 1 : -1 }))
          }
        >
          {label}
          <Icon size={12} className={active ? "text-blue-600" : "text-slate-400"} aria-hidden />
        </button>
      </th>
    );
  };

  return (
    <section className="card min-w-0 p-4 fit:col-span-6 fit:min-h-0 card-scroll" aria-label="Documents RH">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="mr-auto flex items-center gap-2 font-semibold text-slate-900">
          <FolderOpen size={18} className="text-blue-600" aria-hidden />
          Documents RH
        </h3>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={verdict}
          onChange={(e) => setVerdict(e.target.value)}
          aria-label="Filtrer par résultat"
        >
          <option value="">Tous les résultats</option>
          {Object.entries(VERDICT).map(([k, v]) => (
            <option key={k} value={k}>
              {v.label}
            </option>
          ))}
        </select>
      </div>

      <div className="mt-3 flex flex-wrap gap-1.5" role="group" aria-label="Catégories de documents RH">
        <button
          type="button"
          aria-pressed={!category}
          onClick={() => setCategory("")}
          className={`chip !py-1 text-xs ${!category ? "chip-on" : ""}`}
        >
          Toutes ({data.rows.length})
        </button>
        {data.categories.map((c) => (
          <button
            key={c.key}
            type="button"
            aria-pressed={category === c.key}
            onClick={() => setCategory(c.key)}
            title={c.priority ? "Catégorie prioritaire" : "Catégorie prévue : documents classés et listés"}
            className={`chip !py-1 text-xs ${category === c.key ? "chip-on" : ""} ${c.count === 0 ? "opacity-60" : ""}`}
          >
            {c.label} ({c.count}){!c.priority && " ·"}
          </button>
        ))}
      </div>
      <p className="mt-1 text-[11px] text-slate-500">
        « · » : catégorie prévue (classement et liste, sans analyse dédiée pour l'instant).
      </p>

      <div className="mt-3 rounded-xl border border-slate-200">
        <table className="w-full table-fixed text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              {head("name", "Document", "w-[22%]")}
              <th className="th !px-3 w-[15%]">Type</th>
              <th className="th !px-3 w-[16%]">Employé</th>
              {head("date", "Date", "w-[11%]")}
              <th className="th !px-3 w-[14%]">Catégorie</th>
              <th className="th !px-3 w-[10%]">Résultat</th>
              {head("level", "Niveau", "w-[8%]")}
              <th className="th !px-3 w-[4%]">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {visible.length === 0 && (
              <tr>
                <td className="td !px-3 text-slate-500" colSpan={8}>
                  Aucun document ne correspond à la recherche ou aux filtres.
                </td>
              </tr>
            )}
            {visible.map((r) => (
              <tr key={r.id} className="hover:bg-slate-50">
                <td className="td !px-3 !py-2.5">
                  <span className="block truncate font-medium text-slate-900" title={r.filename}>
                    {r.name}
                  </span>
                  <span className="text-[11px] text-slate-500">{STATUS_LABELS[r.status] ?? r.status}</span>
                </td>
                <td className="td !px-3 !py-2.5">
                  <span className="block truncate">{r.type}</span>
                </td>
                <td className="td !px-3 !py-2.5">
                  <span className="block truncate text-slate-700">
                    {r.restricted ? (
                      <>
                        <Lock size={12} className="mr-1 inline" aria-hidden />
                        Accès restreint
                      </>
                    ) : r.category === "recrutement" ? (
                      "Candidat"
                    ) : (
                      (r.employee ?? "—")
                    )}
                  </span>
                </td>
                <td className="td !px-3 !py-2.5 whitespace-nowrap text-slate-600">{day(r.date)}</td>
                <td className="td !px-3 !py-2.5">
                  <span className="block truncate text-slate-600">{r.category_label}</span>
                </td>
                <td className="td !px-3 !py-2.5">
                  <span
                    className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${VERDICT[r.verdict].tone}`}
                  >
                    {VERDICT[r.verdict].label}
                  </span>
                </td>
                <td className="td !px-3 !py-2.5">
                  {r.level ? (
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${LEVEL[r.level as Level].tone}`}
                    >
                      {LEVEL[r.level as Level].label}
                    </span>
                  ) : (
                    <span className="text-slate-400">—</span>
                  )}
                </td>
                <td className="td !px-3 !py-2.5 text-right">
                  <button
                    type="button"
                    className="rounded-lg p-1.5 text-blue-700 hover:bg-blue-50"
                    onClick={() => setOpen(r)}
                    aria-label={`Résultat d'analyse de ${r.name}`}
                    title="Résultat de l'analyse"
                  >
                    <FileSearch size={16} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-3">
        <NumberedPager
          page={page}
          pageSize={PAGE}
          total={rows.length}
          onPage={setPage}
          noun={rows.length > 1 ? "documents" : "document"}
          label="Pagination des documents RH"
        />
      </div>

      {open && (
        <Dialog title={`Analyse — ${open.type}`} onClose={() => setOpen(null)}>
          <p className="text-sm text-slate-600">
            {open.filename} · {open.category_label} · {day(open.date)}
          </p>
          <p
            className={`mt-3 inline-flex rounded-full px-2.5 py-0.5 text-sm font-medium ${VERDICT[open.verdict].tone}`}
          >
            {VERDICT[open.verdict].label}
          </p>
          {open.restricted ? (
            <p className="mt-3 text-sm text-slate-600">Document de santé : son contenu n'est pas détaillé ici.</p>
          ) : open.reasons.length ? (
            <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-700">
              {open.reasons.map((x) => (
                <li key={x}>{humanMessage(x)}</li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-slate-600">
              Aucune anomalie ni écart : informations cohérentes avec les autres documents.
            </p>
          )}
          <div className="mt-4 flex justify-end gap-2">
            <Link to={`/documents/${open.id}`} className="btn-primary !py-2 text-sm">
              <ExternalLink size={15} aria-hidden />
              Ouvrir le document original
            </Link>
          </div>
        </Dialog>
      )}
    </section>
  );
}
