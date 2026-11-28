import { ChevronLeft, ChevronRight } from "lucide-react";

/** Numéros de page compacts : 1 … 4 5 6 … 20 */
function pageNumbers(current: number, count: number): (number | "…")[] {
  const pages = [...new Set([1, count, current - 1, current, current + 1])]
    .filter((p) => p >= 1 && p <= count)
    .sort((a, b) => a - b);
  const out: (number | "…")[] = [];
  pages.forEach((p, i) => {
    if (i && p - pages[i - 1] > 1) out.push("…");
    out.push(p);
  });
  return out;
}

/** Pagination sous un tableau : plage affichée, total, Précédent / numéros / Suivant. */
export function NumberedPager({
  page,
  pageSize,
  total,
  onPage,
  noun = "documents",
  label = "Pagination",
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
  /** Nom des éléments au pluriel, pour « Affichage de 1 à 4 sur 24 documents ». */
  noun?: string;
  label?: string;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const first = total ? (page - 1) * pageSize + 1 : 0;
  const last = Math.min(page * pageSize, total);
  return (
    <nav
      className="flex flex-col items-center justify-between gap-3 border-t border-slate-100 pt-3 text-sm text-slate-600 sm:flex-row"
      aria-label={label}
    >
      <span aria-live="polite">
        {total ? (
          <>
            Affichage de <b className="tabular-nums text-slate-900">{first}</b> à{" "}
            <b className="tabular-nums text-slate-900">{last}</b> sur{" "}
            <b className="tabular-nums text-slate-900">{total.toLocaleString("fr-FR")}</b> {noun}
          </>
        ) : (
          `Aucun élément`
        )}
      </span>
      <div className="flex items-center gap-1">
        <button
          type="button"
          className="btn-secondary !px-2.5 !py-1.5"
          disabled={page <= 1}
          onClick={() => onPage(page - 1)}
        >
          <ChevronLeft size={16} aria-hidden />
          Précédent
        </button>
        {pageNumbers(page, pages).map((p, i) =>
          p === "…" ? (
            <span key={`e${i}`} className="px-1.5 text-slate-500" aria-hidden>
              …
            </span>
          ) : (
            <button
              key={p}
              type="button"
              onClick={() => onPage(p)}
              aria-current={p === page ? "page" : undefined}
              aria-label={`Page ${p}`}
              className={`min-w-9 rounded-lg px-2 py-1.5 tabular-nums ${p === page ? "bg-blue-600 font-semibold text-white" : "text-slate-700 hover:bg-slate-100"}`}
            >
              {p}
            </button>
          ),
        )}
        <button
          type="button"
          className="btn-secondary !px-2.5 !py-1.5"
          disabled={page >= pages}
          onClick={() => onPage(page + 1)}
        >
          Suivant
          <ChevronRight size={16} aria-hidden />
        </button>
      </div>
    </nav>
  );
}
