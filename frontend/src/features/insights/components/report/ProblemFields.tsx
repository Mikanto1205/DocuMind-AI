import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, ArrowDown, ArrowRight, ArrowUp, ChevronLeft, ChevronRight, Search } from "lucide-react";
import type { FieldQuality } from "@/features/insights/types";
import { pct, precisionTone, pts, STATUS } from "@/features/insights/components/report/reportUtils";
import { humanize, typeLabel } from "@/shared/utils";

const PER_PAGE = 10;

type SortKey = "priorite" | "erreurs" | "precision" | "evolution";
const SORTS: { key: SortKey; label: string }[] = [
  { key: "priorite", label: "Priorité" },
  { key: "erreurs", label: "Erreurs" },
  { key: "precision", label: "Précision" },
  { key: "evolution", label: "Évolution" },
];

/** Un champ est problématique s'il a au moins une erreur ou un statut critique / à surveiller. */
const isProblem = (f: FieldQuality) => f.erreurs > 0 || f.statut === "critique" || f.statut === "surveiller";

function compare(key: SortKey, a: FieldQuality, b: FieldQuality) {
  switch (key) {
    case "erreurs":
      return b.erreurs - a.erreurs;
    case "precision":
      return (a.precision ?? 101) - (b.precision ?? 101);
    case "evolution":
      // Les reculs d'abord ; un champ sans période précédente passe en dernier
      return (a.evolution ?? Infinity) - (b.evolution ?? Infinity);
    default:
      return STATUS[a.statut].rank - STATUS[b.statut].rank || b.erreurs - a.erreurs;
  }
}

export function Evolution({ value }: { value: number | null }) {
  if (value === null)
    return (
      <span className="text-xs text-slate-400" title="Champ absent de la période précédente de même durée">
        n/d
      </span>
    );
  const tone =
    value > 0 ? "bg-emerald-50 text-emerald-700" : value < 0 ? "bg-red-50 text-red-700" : "bg-slate-100 text-slate-600";
  return <span className={`rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums ${tone}`}>{pts(value)}</span>;
}

export function StatusBadge({ status }: { status: FieldQuality["statut"] }) {
  const s = STATUS[status];
  return (
    <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${s.tone}`} title={s.help}>
      {s.label}
    </span>
  );
}

/** Tableau des champs : recherche, filtre par type, tri, pagination ; clic sur une ligne = détail du champ. */
export function ProblemFields({ rows, onOpen }: { rows: FieldQuality[]; onOpen: (field: string) => void }) {
  const [showAll, setShowAll] = useState(false);
  const [search, setSearch] = useState("");
  const [docType, setDocType] = useState("");
  const [sort, setSort] = useState<SortKey>("priorite");
  const [page, setPage] = useState(1);

  const types = useMemo(() => {
    const seen = new Map<string, string | null>();
    rows.forEach((r) => seen.set(r.doc_type, seen.get(r.doc_type) ?? r.type_label));
    return [...seen].map(([t, label]) => ({ t, label: typeLabel(t, label) }));
  }, [rows]);

  const problems = rows.filter(isProblem).length;
  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return rows
      .filter((r) => showAll || isProblem(r))
      .filter((r) => !docType || r.doc_type === docType)
      .filter((r) => !q || humanize(r.champ).toLowerCase().includes(q) || r.champ.toLowerCase().includes(q))
      .sort((a, b) => compare(sort, a, b));
  }, [rows, showAll, docType, search, sort]);

  // Nouvelles données ou nouveaux critères : retour à la première page
  useEffect(() => {
    setPage(1);
  }, [rows, showAll, docType, search, sort]);

  const pages = Math.max(1, Math.ceil(filtered.length / PER_PAGE));
  const current = Math.min(page, pages);
  const visible = filtered.slice((current - 1) * PER_PAGE, current * PER_PAGE);

  return (
    <section className="flex h-full flex-col rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3 px-5 pt-5">
        <div className="flex items-start gap-3">
          <span className="rounded-full bg-orange-50 p-2 text-orange-500">
            <AlertTriangle size={20} />
          </span>
          <div>
            <h3 className="text-lg font-semibold text-slate-900">Champs les plus problématiques</h3>
            <p className="text-sm text-slate-500">
              Identifier les champs nécessitant une amélioration · {problems} problématique(s) sur {rows.length}{" "}
              champ(s) évalué(s).
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setShowAll(!showAll)}
          className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
          aria-pressed={showAll}
        >
          {showAll ? "Champs problématiques seulement" : "Voir tous les champs"}
          <ArrowRight size={14} />
        </button>
      </div>

      {/* Recherche, filtre et tri */}
      <div className="no-print flex flex-wrap items-center gap-2 px-5 pt-4">
        <label className="relative min-w-[12rem] flex-1 sm:max-w-xs">
          <Search size={15} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Rechercher un champ…"
            className="w-full rounded-lg border border-slate-200 py-1.5 pl-8 pr-2 text-sm outline-none focus:border-blue-500"
            aria-label="Rechercher un champ"
          />
        </label>
        <select
          value={docType}
          onChange={(e) => setDocType(e.target.value)}
          className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm outline-none focus:border-blue-500"
          aria-label="Filtrer par type de document"
        >
          <option value="">Tous les types</option>
          {types.map(({ t, label }) => (
            <option key={t} value={t}>
              {label}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-sm text-slate-500">
          Trier par
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value as SortKey)}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm text-slate-800 outline-none focus:border-blue-500"
          >
            {SORTS.map((s) => (
              <option key={s.key} value={s.key}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full min-w-[720px] text-sm">
          <thead className="bg-slate-50 text-left text-slate-700">
            <tr>
              <th className="px-5 py-2.5 font-semibold">Champ</th>
              <th className="px-3 py-2.5 font-semibold">Type</th>
              <SortHeader label="Erreurs" k="erreurs" sort={sort} onSort={setSort} />
              <SortHeader label="Précision" k="precision" sort={sort} onSort={setSort} />
              <SortHeader label="Évolution" k="evolution" sort={sort} onSort={setSort} />
              <SortHeader label="Statut" k="priorite" sort={sort} onSort={setSort} />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {visible.length === 0 && (
              <tr>
                <td colSpan={6} className="px-5 py-8 text-center text-slate-500">
                  {rows.length === 0
                    ? "Aucun champ évalué sur ces filtres."
                    : !showAll && problems === 0
                      ? "Aucun champ problématique : tous les champs évalués sont justes et stables."
                      : "Aucun champ ne correspond à la recherche."}
                </td>
              </tr>
            )}
            {visible.map((f) => (
              <tr
                key={`${f.doc_type}-${f.champ}`}
                onClick={() => onOpen(f.champ)}
                onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onOpen(f.champ)}
                tabIndex={0}
                className="cursor-pointer transition hover:bg-blue-50/40 focus:bg-blue-50/60 focus:outline-none"
                title="Voir le détail du champ"
              >
                <td className="px-5 py-2.5 font-medium text-slate-900">{humanize(f.champ)}</td>
                <td className="px-3 py-2.5 text-slate-600">{typeLabel(f.doc_type, f.type_label)}</td>
                <td className="px-3 py-2.5 tabular-nums text-slate-800" title={`${f.valeurs} valeur(s) évaluée(s)`}>
                  {f.erreurs}
                  <span className="text-xs text-slate-400"> / {f.valeurs}</span>
                </td>
                <td className="px-3 py-2.5">
                  <span className="flex items-center gap-2">
                    <span className="w-12 tabular-nums text-slate-800">{pct(f.precision)}</span>
                    <span className="h-1.5 w-12 overflow-hidden rounded-full bg-slate-100">
                      <span
                        className={`block h-full ${precisionTone(f.precision)}`}
                        style={{ width: `${f.precision ?? 0}%` }}
                      />
                    </span>
                  </span>
                </td>
                <td className="px-3 py-2.5">
                  <Evolution value={f.evolution} />
                </td>
                <td className="px-3 py-2.5">
                  <StatusBadge status={f.statut} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mt-auto flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-5 py-3 text-sm text-slate-500">
        <span>
          {filtered.length} champ(s){filtered.length > PER_PAGE ? ` · ${PER_PAGE} par page` : ""}
        </span>
        {pages > 1 && (
          <nav className="flex items-center gap-2" aria-label="Pagination des champs">
            <button
              type="button"
              className="btn-secondary !px-2.5 !py-1 text-xs"
              disabled={current === 1}
              onClick={() => setPage(current - 1)}
            >
              <ChevronLeft size={14} /> Précédent
            </button>
            <span aria-live="polite">
              Page {current} sur {pages}
            </span>
            <button
              type="button"
              className="btn-secondary !px-2.5 !py-1 text-xs"
              disabled={current === pages}
              onClick={() => setPage(current + 1)}
            >
              Suivant <ChevronRight size={14} />
            </button>
          </nav>
        )}
      </div>
    </section>
  );
}

function SortHeader({
  label,
  k,
  sort,
  onSort,
}: {
  label: string;
  k: SortKey;
  sort: SortKey;
  onSort: (k: SortKey) => void;
}) {
  const active = sort === k;
  const Icon = k === "erreurs" ? ArrowDown : ArrowUp;
  return (
    <th className="px-3 py-2.5 font-semibold" aria-sort={active ? "ascending" : "none"}>
      <button
        type="button"
        onClick={() => onSort(k)}
        className={`inline-flex items-center gap-1 ${active ? "text-blue-700" : "hover:text-slate-900"}`}
        title={`Trier par ${label.toLowerCase()}`}
      >
        {label}
        {active && <Icon size={13} />}
      </button>
    </th>
  );
}
