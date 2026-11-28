import { useEffect, useMemo, useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, Download, Eye, FileText, Search } from "lucide-react";
import { downloadBlob, errMsg } from "@/shared/api/client";
import { NumberedPager } from "@/shared/components/NumberedPager";
import type { Category, FinanceRow, Verdict } from "@/features/finance/types";
import { CATEGORY_LABELS, dateOnly, money, VERDICTS } from "@/features/finance/format";

const PAGE_SIZE = 4; // règle d'affichage des tableaux de DocuMind
type SortKey = "filename" | "party" | "amount" | "date";

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  const v = VERDICTS[verdict];
  return (
    <span className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ${v.tone}`}>
      {v.label}
    </span>
  );
}

/** Information absente des données extraites : un tiret discret, l'explication au survol. */
function Missing({ what }: { what: string }) {
  return (
    <span
      className="text-slate-400"
      title={`Aucun ${what} extrait de ce document : à compléter dans la page Validation`}
    >
      —
    </span>
  );
}

/** Tableau des documents financiers : recherche, filtres, tri, 4 lignes par page, export CSV des lignes filtrées. */
export function FinanceTable({
  rows,
  truncated,
  selected,
  onSelect,
  params,
}: {
  rows: FinanceRow[];
  truncated: boolean;
  selected: string | null;
  onSelect: (id: string) => void;
  params: Record<string, string | undefined>;
}) {
  const [search, setSearch] = useState("");
  const [verdict, setVerdict] = useState<Verdict | "">("");
  const [category, setCategory] = useState<Category | "">("");
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "date", dir: -1 });
  const [page, setPage] = useState(1);
  const [exportError, setExportError] = useState("");

  const shown = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const list = rows.filter(
      (r) =>
        (!verdict || r.verdict === verdict) &&
        (!category || r.category === category) &&
        (!needle || [r.filename, r.party, r.type_label].some((x) => x?.toLowerCase().includes(needle))),
    );
    const val = (r: FinanceRow): string | number => {
      if (sort.key === "amount") return r.amount ?? -Infinity;
      if (sort.key === "date") return r.date ?? "";
      return (r[sort.key] ?? "").toLowerCase();
    };
    return [...list].sort((a, b) => {
      if (sort.key === "amount") {
        // Sans montant : toujours en fin de liste ; sinon comparés seulement dans une même devise
        if ((a.amount === null) !== (b.amount === null)) return a.amount === null ? 1 : -1;
        if (a.currency !== b.currency) return (a.currency ?? "") < (b.currency ?? "") ? -1 : 1;
      }
      const x = val(a);
      const y = val(b);
      return (x < y ? -1 : x > y ? 1 : 0) * sort.dir;
    });
  }, [rows, search, verdict, category, sort]);

  const pages = Math.max(1, Math.ceil(shown.length / PAGE_SIZE));
  const visible = shown.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  useEffect(() => setPage(1), [search, verdict, category, sort, rows]); // nouveau filtre ou tri : première page
  useEffect(() => {
    setPage((p) => Math.min(p, pages));
  }, [pages]);

  const toggleSort = (key: SortKey) =>
    setSort((s) => (s.key === key ? { key, dir: s.dir === 1 ? -1 : 1 } : { key, dir: key === "date" ? -1 : 1 }));
  const header = (key: SortKey, label: string, className = "") => {
    const active = sort.key === key;
    const Icon = !active ? ArrowUpDown : sort.dir === 1 ? ArrowUp : ArrowDown;
    return (
      <th
        className={`th !px-3 ${className}`}
        aria-sort={active ? (sort.dir === 1 ? "ascending" : "descending") : "none"}
      >
        <button type="button" className="inline-flex items-center gap-1 uppercase" onClick={() => toggleSort(key)}>
          {label}
          <Icon size={12} className={active ? "text-blue-600" : "text-slate-400"} aria-hidden />
        </button>
      </th>
    );
  };

  const exportCsv = async () => {
    setExportError("");
    try {
      await downloadBlob("/finance/results/export", "analyse_financiere.csv", {
        ...params,
        verdict: verdict || undefined,
        category: category || undefined,
        search: search.trim() || undefined,
      });
    } catch (e) {
      setExportError(errMsg(e));
    }
  };

  return (
    <section className="card flex w-full min-w-0 flex-col p-4 fit:min-h-0 card-scroll">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="mr-auto flex items-center gap-2 font-semibold text-slate-900">
          <FileText size={18} className="text-blue-600" aria-hidden />
          Détail des documents financiers
        </h3>
        <label className="relative">
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            className="input !w-52 !py-1.5 !pl-9 text-sm"
            type="search"
            placeholder="Rechercher un document…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            aria-label="Rechercher un document financier"
          />
        </label>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={category}
          onChange={(e) => setCategory(e.target.value as Category | "")}
          aria-label="Filtrer par nature"
        >
          <option value="">Toutes natures</option>
          {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={verdict}
          onChange={(e) => setVerdict(e.target.value as Verdict | "")}
          aria-label="Filtrer par résultat"
        >
          <option value="">Tous résultats</option>
          {Object.entries(VERDICTS).map(([k, v]) => (
            <option key={k} value={k}>
              {v.label}
            </option>
          ))}
        </select>
        <button type="button" className="btn-secondary !py-1.5 text-sm" onClick={exportCsv} disabled={!shown.length}>
          <Download size={15} aria-hidden />
          Exporter
        </button>
      </div>
      {exportError && <p className="mt-2 text-sm text-red-600">{exportError}</p>}

      <div className="mt-3 rounded-xl border border-slate-200">
        <table className="w-full table-fixed text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              {header("filename", "Document", "w-[24%]")}
              <th className="th !px-3 w-[14%]">Type</th>
              {header("party", "Tiers", "w-[17%]")}
              {header("amount", "Montant", "w-[15%] text-right")}
              {header("date", "Date", "w-[11%]")}
              <th className="th !px-3 w-[11%]">Résultat</th>
              <th className="th !px-3 w-[8%]">
                <span className="sr-only">Action</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {visible.length === 0 && (
              <tr>
                <td className="td !px-3 text-slate-500" colSpan={7}>
                  Aucun document ne correspond à la recherche ou aux filtres.
                </td>
              </tr>
            )}
            {visible.map((r) => (
              <tr
                key={r.id}
                className={`cursor-pointer hover:bg-slate-50 ${selected === r.id ? "bg-blue-50/70" : ""}`}
                onClick={() => onSelect(r.id)}
              >
                <td className="td !px-3 !py-2.5">
                  <span className="block truncate font-medium text-slate-900" title={r.filename} dir="auto">
                    {r.filename}
                  </span>
                  {r.duplicate && <span className="text-xs text-violet-700">Doublon · non compté</span>}
                </td>
                <td className="td !px-3 !py-2.5">
                  <span className="block truncate text-slate-600" title={r.type_label}>
                    {r.type_label}
                  </span>
                </td>
                <td className="td !px-3 !py-2.5">
                  {r.party ? (
                    <span
                      className="block truncate"
                      title={`${r.party_role} : ${r.party}${r.party_source === "nif" ? " (retrouvé par son NIF sur un autre document)" : ""}`}
                    >
                      {r.party}
                    </span>
                  ) : (
                    <Missing what={r.party_role.toLowerCase()} />
                  )}
                </td>
                <td className="td !px-3 !py-2.5 text-right tabular-nums">
                  {r.amount !== null ? (
                    <span
                      className="block truncate"
                      title={`${r.category === "releve" ? "Solde final" : "Montant"} : ${money(r.amount, r.currency)}${
                        r.amount_source === "texte"
                          ? " — lu dans le texte du document, à confirmer à la validation"
                          : ""
                      }`}
                    >
                      {r.category === "releve" && <span className="mr-1 text-xs text-slate-400">Solde</span>}
                      {money(r.amount, r.currency)}
                      {r.amount_source === "texte" && <span className="text-amber-600"> *</span>}
                    </span>
                  ) : (
                    <Missing what="montant" />
                  )}
                </td>
                <td
                  className="td !px-3 !py-2.5 whitespace-nowrap text-slate-600"
                  title={r.date_source === "import" ? "Aucune date lue : date d'import" : "Date du document"}
                >
                  {dateOnly(r.date)}
                  {r.date_source === "import" && <span className="text-slate-400"> *</span>}
                </td>
                <td className="td !px-3 !py-2.5" title={r.reasons.join(" · ") || "Aucun point à signaler"}>
                  <VerdictBadge verdict={r.verdict} />
                </td>
                <td className="td !px-3 !py-2.5 text-right">
                  <button
                    type="button"
                    className="rounded-lg p-1.5 text-blue-700 hover:bg-blue-50"
                    onClick={(e) => {
                      e.stopPropagation();
                      onSelect(r.id);
                    }}
                    aria-label={`Voir le détail de ${r.filename}`}
                    aria-pressed={selected === r.id}
                    title="Voir le détail"
                  >
                    <Eye size={16} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {/* Pagination en bas de la carte, même si le panneau voisin est plus haut */}
      <div className="mt-auto pt-3">
        <NumberedPager
          page={page}
          pageSize={PAGE_SIZE}
          total={shown.length}
          onPage={setPage}
          noun={shown.length > 1 ? "résultats" : "résultat"}
          label="Pagination des documents financiers"
        />
      </div>
      <p className="mt-2 text-xs text-slate-500">
        * date d'import (aucune date lue sur le document) ; montant orange * : lu dans le texte, à confirmer. — :
        information non extraite (détail au survol). Montants triés par devise.
        {truncated && " Liste limitée aux 2 000 documents les plus récents ; l'export applique les mêmes filtres."}
      </p>
    </section>
  );
}
