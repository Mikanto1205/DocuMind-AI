import { useEffect, useMemo, useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, Download, Eye, List, Search } from "lucide-react";
import { downloadBlob, errMsg } from "@/shared/api/client";
import { NumberedPager } from "@/shared/components/NumberedPager";
import type { ContractRow, RiskLevel } from "@/features/contracts/types";
import { day, LIFECYCLE, RISK } from "@/features/contracts/format";

const PAGE_SIZE = 4; // règle d'affichage des tableaux de DocuMind
const RANK: Record<RiskLevel, number> = { faible: 1, modere: 2, eleve: 3 };
type SortKey = "reference" | "date" | "end_date" | "risk";

export function RiskBadge({ level }: { level: RiskLevel }) {
  return (
    <span
      className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ${RISK[level].tone}`}
    >
      {RISK[level].label}
    </span>
  );
}

/** Liste des contrats : recherche (référence, parties), filtres, tri, 4 lignes par page, export CSV. */
export function ContractTable({
  rows,
  selected,
  onSelect,
  params,
}: {
  rows: ContractRow[];
  selected: string | null;
  onSelect: (id: string) => void;
  params: Record<string, string | undefined>;
}) {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [risk, setRisk] = useState<RiskLevel | "">("");
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "date", dir: -1 });
  const [page, setPage] = useState(1);
  const [exportError, setExportError] = useState("");
  const categories = useMemo(() => [...new Set(rows.map((r) => r.category_label))].sort(), [rows]);

  const shown = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const list = rows.filter(
      (r) =>
        (!category || r.category_label === category) &&
        (!risk || r.risk_level === risk) &&
        (!status || r.lifecycle === status || r.status === status) &&
        (!needle || [r.reference, r.filename, ...r.parties].some((x) => x?.toLowerCase().includes(needle))),
    );
    const val = (r: ContractRow): string | number =>
      sort.key === "risk"
        ? RANK[r.risk_level]
        : sort.key === "reference"
          ? (r.reference ?? "").toLowerCase()
          : (r[sort.key] ?? "");
    return [...list].sort((a, b) => {
      const x = val(a);
      const y = val(b);
      if (x === "" && y !== "") return 1; // valeurs inconnues toujours en fin de liste
      if (y === "" && x !== "") return -1;
      return (x < y ? -1 : x > y ? 1 : 0) * sort.dir;
    });
  }, [rows, search, category, status, risk, sort]);

  const pages = Math.max(1, Math.ceil(shown.length / PAGE_SIZE));
  const visible = shown.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  useEffect(() => setPage(1), [search, category, status, risk, sort, rows]);
  useEffect(() => {
    setPage((p) => Math.min(p, pages));
  }, [pages]);

  const header = (key: SortKey, label: string, className = "") => {
    const active = sort.key === key;
    const Icon = !active ? ArrowUpDown : sort.dir === 1 ? ArrowUp : ArrowDown;
    return (
      <th
        className={`th !px-3 ${className}`}
        aria-sort={active ? (sort.dir === 1 ? "ascending" : "descending") : "none"}
      >
        <button
          type="button"
          className="inline-flex items-center gap-1 uppercase"
          onClick={() =>
            setSort((s) => (s.key === key ? { key, dir: s.dir === 1 ? -1 : 1 } : { key, dir: key === "risk" ? -1 : 1 }))
          }
        >
          {label}
          <Icon size={12} className={active ? "text-blue-600" : "text-slate-400"} aria-hidden />
        </button>
      </th>
    );
  };

  const exportCsv = async () => {
    setExportError("");
    try {
      await downloadBlob("/contracts/export", "contrats.csv", params);
    } catch (e) {
      setExportError(errMsg(e));
    }
  };

  return (
    <section className="card flex w-full min-w-0 flex-col p-4 fit:min-h-0 card-scroll">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="mr-auto flex items-center gap-2 font-semibold text-slate-900">
          <List size={18} className="text-blue-600" aria-hidden />
          Liste des contrats
        </h3>
        <label className="relative">
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            className="input !w-48 !py-1.5 !pl-9 text-sm"
            type="search"
            placeholder="Référence ou partie…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            aria-label="Rechercher un contrat"
          />
        </label>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          aria-label="Filtrer par catégorie"
        >
          <option value="">Toutes catégories</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          aria-label="Filtrer par statut"
        >
          <option value="">Tous statuts</option>
          <option value="actif">Actif</option>
          <option value="a_venir">À venir</option>
          <option value="expire">Expiré</option>
          <option value="a_verifier">Analyse à vérifier</option>
          <option value="verifie">Analyse vérifiée</option>
        </select>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={risk}
          onChange={(e) => setRisk(e.target.value as RiskLevel | "")}
          aria-label="Filtrer par niveau de risque"
        >
          <option value="">Tous risques</option>
          {(Object.keys(RISK) as RiskLevel[]).map((k) => (
            <option key={k} value={k}>
              {RISK[k].label}
            </option>
          ))}
        </select>
        <button type="button" className="btn-secondary !py-1.5 text-sm" onClick={exportCsv} disabled={!rows.length}>
          <Download size={15} aria-hidden />
          Exporter
        </button>
      </div>
      {exportError && <p className="mt-2 text-sm text-red-600">{exportError}</p>}

      <div className="mt-3 rounded-xl border border-slate-200">
        <table className="w-full table-fixed text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              {header("reference", "Référence", "w-[17%]")}
              <th className="th !px-3 w-[16%]">Type</th>
              <th className="th !px-3 w-[21%]">Parties</th>
              {header("date", "Date", "w-[11%]")}
              {header("end_date", "Échéance", "w-[11%]")}
              {header("risk", "Risque", "w-[10%]")}
              <th className="th !px-3 w-[9%]">Statut</th>
              <th className="th !px-3 w-[5%]">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {visible.length === 0 && (
              <tr>
                <td className="td !px-3 text-slate-500" colSpan={8}>
                  Aucun contrat ne correspond à la recherche ou aux filtres.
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
                  <span className="block truncate font-medium text-slate-900" title={r.filename}>
                    {r.reference ?? (
                      <span className="font-normal text-slate-400" title="Aucune référence lue sur le document">
                        —
                      </span>
                    )}
                  </span>
                  {r.duplicate && <span className="text-xs text-violet-700">Doublon · non compté</span>}
                  {r.kind === "complementaire" && (
                    <span className="block text-xs text-slate-500">
                      {r.parent ? "Rattaché à un contrat" : "Contrat principal à rattacher"}
                    </span>
                  )}
                </td>
                <td className="td !px-3 !py-2.5">
                  <span className="block truncate text-slate-700" title={`${r.type_label} · ${r.category_label}`}>
                    {r.type_label}
                  </span>
                </td>
                <td className="td !px-3 !py-2.5">
                  <span className="block truncate" title={r.parties.join(" ↔ ")}>
                    {r.parties.length ? r.parties.join(" ↔ ") : <span className="text-slate-400">—</span>}
                  </span>
                </td>
                <td className="td !px-3 !py-2.5 whitespace-nowrap text-slate-600">{day(r.date)}</td>
                <td className="td !px-3 !py-2.5 whitespace-nowrap text-slate-600">
                  {r.indefinite ? "Indéterminée" : day(r.end_date)}
                  {r.alerts > 0 && (
                    <span
                      className="block truncate text-xs font-medium text-amber-700"
                      title={`${r.alerts} échéance(s) dans les 60 jours`}
                    >
                      {r.alerts} alerte(s)
                    </span>
                  )}
                </td>
                <td className="td !px-3 !py-2.5">
                  <RiskBadge level={r.risk_level} />
                </td>
                <td className="td !px-3 !py-2.5">
                  <span
                    className={`inline-flex whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${LIFECYCLE[r.lifecycle].tone}`}
                  >
                    {LIFECYCLE[r.lifecycle].label}
                  </span>
                  <span className="block text-[11px] text-slate-500">
                    {r.status === "verifie" ? "Vérifiée" : "À vérifier"}
                  </span>
                </td>
                <td className="td !px-3 !py-2.5 text-right">
                  <button
                    type="button"
                    className="rounded-lg p-1.5 text-blue-700 hover:bg-blue-50"
                    onClick={(e) => {
                      e.stopPropagation();
                      onSelect(r.id);
                    }}
                    aria-label={`Détails de ${r.reference ?? r.filename}`}
                    aria-pressed={selected === r.id}
                    title="Détails"
                  >
                    <Eye size={16} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-auto pt-3">
        <NumberedPager
          page={page}
          pageSize={PAGE_SIZE}
          total={shown.length}
          onPage={setPage}
          noun={shown.length > 1 ? "contrats" : "contrat"}
          label="Pagination des contrats"
        />
      </div>
    </section>
  );
}
