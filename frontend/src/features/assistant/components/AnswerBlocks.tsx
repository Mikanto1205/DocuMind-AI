import { Link } from "react-router-dom";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  CircleDashed,
  FileText,
  Info,
  Quote,
  Route,
  Table2,
} from "lucide-react";
import { STATUS_LABELS, typeLabel } from "@/shared/utils";
import type { AnswerBlock, ChatData, ChatSource, DocItem } from "@/features/assistant/types";

const money = (n: number) => n.toLocaleString("fr-FR", { maximumFractionDigits: 2 });
const date = (iso?: string | null) => (iso ? new Date(iso).toLocaleDateString("fr-FR") : "—");
const METHOD_TAGS: Record<string, string> = { lexicale: "mots-clés", vectorielle: "sens", document: "document" };

/** Validé par un humain ou simplement extrait : toujours visible (icône + texte, jamais la couleur seule). */
function Validation({ ok }: { ok?: boolean }) {
  return ok ? (
    <span className="inline-flex items-center gap-1 text-xs text-emerald-700">
      <CheckCircle2 size={12} aria-hidden /> validé
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 text-xs text-amber-800">
      <CircleDashed size={12} aria-hidden /> non validé
    </span>
  );
}

function DocLink({ id, children }: { id: string; children: React.ReactNode }) {
  return (
    <Link to={`/documents/${id}`} className="font-medium text-blue-700 hover:underline">
      {children}
    </Link>
  );
}

function Stats({ b }: { b: Extract<AnswerBlock, { type: "stats" }> }) {
  const scope = [
    b.supplier && `fournisseur ${b.supplier}`,
    b.payment,
    b.period && `${b.period} (${b.basis_label ?? "date du document"})`,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <section className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-3" aria-label="Résultat du calcul">
      <p className="flex items-center gap-1.5 text-xs font-medium text-emerald-800">
        <BarChart3 size={14} aria-hidden />
        Calcul exact sur vos données — {b.doc_label}
        {scope && <span className="font-normal text-emerald-900/80">· {scope}</span>}
      </p>
      <div className="mt-2 flex flex-wrap gap-2">
        {b.metric === "count" || b.by_currency.length === 0 ? (
          <div className="rounded-lg bg-white px-3 py-2">
            <p className="text-xs text-slate-600">Nombre de documents</p>
            <p className="text-xl font-semibold tabular-nums text-slate-900">{b.count}</p>
          </div>
        ) : (
          b.by_currency.map((c) => (
            <div key={c.currency} className="rounded-lg bg-white px-3 py-2">
              <p className="text-xs text-slate-600">
                {b.metric_label} · {b.field_label}
              </p>
              <p className="text-xl font-semibold tabular-nums text-slate-900">
                {money(c[b.metric as "sum" | "avg" | "min" | "max"])}{" "}
                <span className="text-sm font-medium">{c.currency}</span>
              </p>
              <p className="text-xs text-slate-600">
                {c.count} document{c.count > 1 ? "s" : ""}
                {b.metric !== "sum" && ` · total ${money(c.sum)}`}
              </p>
            </div>
          ))
        )}
      </div>
      <p className="mt-2 text-xs text-slate-700">
        {b.count} document{b.count > 1 ? "s" : ""} pris en compte : {b.validated} validé{b.validated > 1 ? "s" : ""}
        {b.unvalidated > 0 && `, ${b.unvalidated} non validé${b.unvalidated > 1 ? "s" : ""}`}.
      </p>
    </section>
  );
}

function Documents({ b }: { b: Extract<AnswerBlock, { type: "documents" }> }) {
  const amounts = b.items.some((d) => d.amount != null);
  return (
    <section aria-label={b.title}>
      <p className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-700">
        <FileText size={14} aria-hidden />
        {b.title} ({b.items.length}
        {b.truncated ? "+" : ""})
      </p>
      <div className="overflow-x-auto rounded-xl border border-slate-200">
        <table className="w-full min-w-[520px] text-left text-xs">
          <thead className="bg-slate-50 text-slate-600">
            <tr>
              <th scope="col" className="px-2.5 py-1.5 font-semibold">
                Document
              </th>
              <th scope="col" className="px-2.5 py-1.5 font-semibold">
                Fournisseur · réf.
              </th>
              <th scope="col" className="px-2.5 py-1.5 font-semibold">
                Date
              </th>
              {amounts && (
                <th scope="col" className="px-2.5 py-1.5 text-right font-semibold">
                  Montant
                </th>
              )}
              <th scope="col" className="px-2.5 py-1.5 font-semibold">
                Données
              </th>
            </tr>
          </thead>
          <tbody>
            {b.items.slice(0, 12).map((d: DocItem) => (
              <tr key={d.id} className="border-t border-slate-100 align-top">
                <td className="max-w-[16rem] px-2.5 py-1.5">
                  <DocLink id={d.id}>
                    <span className="line-clamp-2 break-words">{d.filename}</span>
                  </DocLink>
                  <span className="block text-slate-600">
                    {typeLabel(d.doc_type, d.doc_type_label)}
                    {d.payment ? ` · ${d.payment}` : ""}
                    {d.page ? ` · page ${d.page}` : ""}
                  </span>
                  {d.excerpt && d.matched?.length ? (
                    <span className="mt-0.5 line-clamp-2 block text-slate-600" dir="auto">
                      « {d.excerpt} »
                    </span>
                  ) : null}
                </td>
                <td className="px-2.5 py-1.5 text-slate-700">
                  {d.supplier ?? "—"}
                  {d.reference && <span className="block text-slate-600">{d.reference}</span>}
                </td>
                <td className="whitespace-nowrap px-2.5 py-1.5 text-slate-700">{date(d.date)}</td>
                {amounts && (
                  <td className="whitespace-nowrap px-2.5 py-1.5 text-right tabular-nums text-slate-800">
                    {typeof d.amount === "number" ? money(d.amount) : (d.amount ?? "—")} {d.currency ?? ""}
                  </td>
                )}
                <td className="px-2.5 py-1.5">
                  <Validation ok={d.validated} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {b.items.length > 12 && <p className="mt-1 text-xs text-slate-600">… et {b.items.length - 12} autre(s).</p>}
    </section>
  );
}

function Values({ b }: { b: Extract<AnswerBlock, { type: "values" }> }) {
  return (
    <section className="grid gap-2 sm:grid-cols-2" aria-label="Valeurs extraites">
      {b.items.map((v, i) => (
        <div
          key={i}
          className={`rounded-xl border p-3 ${v.state === "absent" ? "border-dashed border-slate-300" : "border-slate-200"}`}
        >
          <p className="text-xs text-slate-600">{v.label}</p>
          <p className="text-lg font-semibold text-slate-900" dir="auto">
            {v.value ?? <span className="text-sm font-normal text-slate-600">non extrait</span>}
          </p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-slate-600">
            <DocLink id={v.document.id}>
              #{v.document.ref} {v.document.filename}
            </DocLink>
            {v.state !== "absent" && <Validation ok={v.state === "valide"} />}
            {v.corrected && <span>corrigé par un humain</span>}
          </p>
          {v.excerpt && (
            <p className="mt-1 text-xs text-slate-600" dir="auto">
              Passage du document{v.page ? ` (page ${v.page})` : ""} : « {v.excerpt} »
            </p>
          )}
        </div>
      ))}
    </section>
  );
}

function TableBlock({ b }: { b: Extract<AnswerBlock, { type: "table" }> }) {
  return (
    <section aria-label={b.title}>
      <p className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-700">
        <Table2 size={14} aria-hidden />
        {b.title}
      </p>
      <div className="overflow-x-auto rounded-xl border border-slate-200">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-600">
            <tr>
              {b.columns.map((c, i) => (
                <th key={i} scope="col" className="px-2.5 py-1.5 font-semibold">
                  <span className="line-clamp-2 break-words">{c}</span>
                  {b.validated && i > 0 && (
                    <span className="block font-normal">
                      <Validation ok={b.validated[i - 1]} />
                    </span>
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {b.rows.map((r, i) => (
              <tr key={i} className="border-t border-slate-100">
                {r.map((c, j) => (
                  <td
                    key={j}
                    className={`px-2.5 py-1.5 ${j === 0 ? "font-medium text-slate-700" : "text-slate-800"}`}
                    dir="auto"
                  >
                    {c}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Passages({ b }: { b: Extract<AnswerBlock, { type: "passages" }> }) {
  return (
    <details className="group rounded-xl border border-slate-200" open={b.items.length <= 2}>
      <summary className="flex cursor-pointer items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-700">
        <Quote size={14} aria-hidden />
        Passages utilisés ({b.items.length})
      </summary>
      <ol className="space-y-2 border-t border-slate-100 px-3 py-2">
        {b.items.map((p, i) => (
          <li key={i} className="text-xs">
            <p className="flex flex-wrap items-center gap-x-2 text-slate-600">
              <DocLink id={p.document.id}>
                [#{p.ref}] {p.document.filename}
              </DocLink>
              <span>{p.page ? `page ${p.page}` : "page non repérée"}</span>
              <span>· trouvé par {p.methods.map((m) => METHOD_TAGS[m] ?? m).join(" + ")}</span>
              <Validation ok={p.document.validated} />
            </p>
            <p className="mt-0.5 line-clamp-4 text-slate-800" dir="auto">
              {p.excerpt}
            </p>
          </li>
        ))}
      </ol>
    </details>
  );
}

/** Sources d'une réponse : lien vers le document, pages, état de validation. */
export function Sources({ sources }: { sources: ChatSource[] }) {
  if (!sources.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {sources.map((s) => (
        <Link
          key={`${s.id}-${s.ref}`}
          to={`/documents/${s.id}`}
          className="inline-flex max-w-full items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-700 transition hover:bg-blue-50 hover:text-blue-700"
          title={`${STATUS_LABELS[s.status] ?? s.status}${s.validated === false ? " — données non validées" : ""}`}
        >
          <FileText size={12} className="shrink-0" aria-hidden />
          <span className="truncate">
            #{s.ref} {typeLabel(s.doc_type, s.doc_type_label)} · {s.filename}
            {s.pages?.length ? ` · p. ${s.pages.join(", ")}` : ""}
          </span>
          {s.validated === false && (
            <CircleDashed size={11} className="shrink-0 text-amber-700" aria-label="non validé" />
          )}
        </Link>
      ))}
    </div>
  );
}

/** Contenu structuré d'une réponse : blocs (calcul, documents, valeurs, tableau, passages), remarques, chemin. */
export function AnswerBlocks({ data }: { data: ChatData }) {
  return (
    <div className="mt-2 space-y-2">
      {data.blocks?.map((b, i) =>
        b.type === "stats" ? (
          <Stats key={i} b={b} />
        ) : b.type === "documents" ? (
          <Documents key={i} b={b} />
        ) : b.type === "values" ? (
          <Values key={i} b={b} />
        ) : b.type === "table" ? (
          <TableBlock key={i} b={b} />
        ) : (
          <Passages key={i} b={b} />
        ),
      )}
      {!!data.notices?.length && (
        <ul className="space-y-1">
          {data.notices.map((n) => (
            <li
              key={n}
              className="flex items-start gap-1.5 rounded-lg bg-amber-50 px-2.5 py-1.5 text-xs text-amber-900"
            >
              <AlertTriangle size={13} className="mt-0.5 shrink-0" aria-hidden />
              {n}
            </li>
          ))}
        </ul>
      )}
      <Sources sources={data.sources} />
      {!!data.explain?.length && (
        <details className="text-xs text-slate-600">
          <summary className="inline-flex cursor-pointer items-center gap-1 rounded hover:text-slate-900">
            <Route size={12} aria-hidden />
            Comment j'ai trouvé cette réponse
          </summary>
          <ul className="mt-1 space-y-0.5 pl-4">
            {data.explain.map((e) => (
              <li key={e} className="flex items-start gap-1.5">
                <Info size={11} className="mt-0.5 shrink-0" aria-hidden />
                {e}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
