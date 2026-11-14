import type { ReactNode } from "react";
import { humanize } from "@/shared/utils";

type Value = string | number | boolean | null | Value[] | { [key: string]: Value };

// Clés techniques : utiles aux autres modules, pas à la lecture
const HIDDEN = new Set(["type", "texte_source", "sections_lues"]);

const isEmpty = (v: Value): boolean =>
  v === null ||
  v === "" ||
  (Array.isArray(v) && v.length === 0) ||
  (typeof v === "object" && !Array.isArray(v) && Object.values(v).every(isEmpty));

function Scalar({ value }: { value: Value }) {
  if (value === null || value === "") return <span className="text-slate-400">—</span>;
  if (typeof value === "boolean") return <>{value ? "Oui" : "Non"}</>;
  return (
    <span className="whitespace-pre-line" dir="auto">
      {String(value)}
    </span>
  );
}

function Node({ value }: { value: Value }): ReactNode {
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="text-slate-400">Aucun</span>;
    if (value.every((v) => typeof v !== "object" || v === null)) {
      return (
        <ul className="flex flex-wrap gap-1.5">
          {value.map((v, i) => (
            <li key={i} className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-700">
              <Scalar value={v} />
            </li>
          ))}
        </ul>
      );
    }
    return (
      <ol className="space-y-2">
        {value.map((v, i) => (
          <li key={i} className="rounded-lg border border-slate-200 p-3">
            <Node value={v} />
          </li>
        ))}
      </ol>
    );
  }
  if (value && typeof value === "object") {
    const entries = Object.entries(value).filter(([k]) => !HIDDEN.has(k));
    return (
      <dl className="grid gap-x-4 gap-y-1.5 text-sm sm:grid-cols-[minmax(8rem,auto)_1fr]">
        {entries.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-slate-500">{humanize(k)}</dt>
            <dd className="min-w-0 break-words text-slate-800">
              <Node value={v} />
            </dd>
          </div>
        ))}
      </dl>
    );
  }
  return <Scalar value={value} />;
}

/** Données détaillées extraites (expériences, formations…), en lecture. Les corrections se font sur les champs. */
export function StructuredView({ data }: { data: Record<string, unknown> }) {
  const sections = Object.entries(data as Record<string, Value>).filter(([k]) => !HIDDEN.has(k));
  return (
    <div className="space-y-4">
      <p className="text-xs text-slate-500">
        Données telles qu'extraites du document, en lecture seule. Corrigez les informations dans l'onglet « Extraction
        ».
      </p>
      {sections.map(([k, v]) => (
        <section key={k}>
          <h3 className="mb-2 text-sm font-semibold text-slate-900">
            {humanize(k)}
            {Array.isArray(v) && <span className="ml-1 font-normal text-slate-400">({v.length})</span>}
          </h3>
          {isEmpty(v) ? <p className="text-sm text-slate-400">Absent du document</p> : <Node value={v} />}
        </section>
      ))}
    </div>
  );
}
