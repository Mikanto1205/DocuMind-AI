import type { ReactNode } from "react";

/** Rendu des réponses de l'assistant : paragraphes, titres, listes, tableaux, gras, code et renvois [#n].
 * Construit des éléments React (jamais de HTML injecté) : un texte reçu ne peut pas exécuter de script. */

const LIST = /^\s*([-*•]|\d+[.)])\s+/;
const TABLE_SEP = /^\|?[\s:|-]+\|?$/;

function inline(text: string, key: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /\*\*(.+?)\*\*|`([^`]+)`|\[#(\d+)\]/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let n = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const k = `${key}-${n++}`;
    if (m[1] !== undefined) out.push(<strong key={k}>{m[1]}</strong>);
    else if (m[2] !== undefined)
      out.push(
        <code key={k} className="rounded bg-slate-100 px-1 py-0.5 text-[0.85em]">
          {m[2]}
        </code>,
      );
    else
      out.push(
        <sup key={k} className="mx-0.5 rounded bg-blue-50 px-1 text-[10px] font-semibold text-blue-700">
          #{m[3]}
        </sup>,
      );
    last = re.lastIndex;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const cells = (row: string) =>
  row
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((c) => c.trim());

export function Markdown({ text }: { text: string }) {
  const lines = text.split(/\r?\n/);
  const blocks: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i].trim();
    const key = `b${i}`;
    if (!line) {
      i++;
      continue;
    }
    // Tableau : ligne d'en-tête « | a | b | » suivie d'un séparateur « |---|---| »
    if (line.startsWith("|") && i + 1 < lines.length && TABLE_SEP.test(lines[i + 1].trim())) {
      const head = cells(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].trim().startsWith("|")) rows.push(cells(lines[i++]));
      blocks.push(
        <div key={key} className="my-2 overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-left text-slate-600">
              <tr>
                {head.map((c, j) => (
                  <th key={j} className="px-3 py-1.5 font-semibold">
                    {inline(c, `${key}h${j}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r, ri) => (
                <tr key={ri}>
                  {r.map((c, j) => (
                    <td key={j} className="px-3 py-1.5 tabular-nums">
                      {inline(c, `${key}r${ri}c${j}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }
    if (LIST.test(line)) {
      const ordered = /^\s*\d/.test(line);
      const items: string[] = [];
      while (i < lines.length && LIST.test(lines[i])) items.push(lines[i++].replace(LIST, ""));
      const Tag = ordered ? "ol" : "ul";
      blocks.push(
        <Tag key={key} className={`my-1.5 space-y-0.5 pl-5 ${ordered ? "list-decimal" : "list-disc"}`}>
          {items.map((it, j) => (
            <li key={j}>{inline(it, `${key}-${j}`)}</li>
          ))}
        </Tag>,
      );
      continue;
    }
    const heading = /^(#{1,4})\s+(.*)$/.exec(line);
    if (heading) {
      blocks.push(
        <p key={key} className="mb-1 mt-2 font-semibold text-slate-900">
          {inline(heading[2], key)}
        </p>,
      );
      i++;
      continue;
    }
    blocks.push(
      <p key={key} className="my-1 first:mt-0 last:mb-0">
        {inline(line, key)}
      </p>,
    );
    i++;
  }
  return <div className="break-words leading-relaxed">{blocks}</div>;
}
