import { useState } from "react";
import { AlertTriangle, ChevronDown, Download, FileJson, Loader2, RefreshCw, ScanSearch } from "lucide-react";
import { api, downloadBlob, errDetail, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import { typeLabel } from "@/shared/utils";
import type { FtCriteria, FtExample, FtExport, FtOverview, FtPreview } from "@/features/quality/types";
import { Pager, StatusPill } from "@/features/quality/components/integrity/ui";
import { fmtTs } from "@/features/quality/components/integrity/format";

const STATUS = {
  conforme: ["ok", "Conforme"],
  non_conforme: ["warn", "Non conforme"],
  doublon: ["neutral", "Doublon"],
} as const;
const COMPAT = {
  compatible: "bg-emerald-50 text-emerald-800",
  a_verifier: "bg-amber-50 text-amber-900",
  incompatible: "bg-red-50 text-red-800",
} as const;

function Example({ ex }: { ex: FtExample }) {
  const [open, setOpen] = useState(false);
  const [tone, label] = STATUS[ex.status];
  return (
    <li className="rounded-xl border border-slate-200">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2.5 text-left text-sm"
      >
        <StatusPill tone={tone}>{label}</StatusPill>
        <span
          className="order-first w-full min-w-0 truncate font-medium text-slate-900 sm:order-none sm:w-auto sm:flex-1"
          title={ex.document.filename}
        >
          {ex.document.filename}
        </span>
        <span className="text-xs text-slate-600">
          {typeLabel(ex.document.doc_type, ex.document.doc_type_label)} · {ex.corrections} correction
          {ex.corrections > 1 ? "s" : ""}
          {ex.included ? " · exporté" : " · écarté"}
        </span>
        <ChevronDown
          size={16}
          className={`text-slate-500 transition-transform ${open ? "rotate-180" : ""}`}
          aria-hidden
        />
      </button>
      {open && (
        <div className="space-y-2 border-t border-slate-100 px-3 py-3 text-sm">
          {ex.issues.length > 0 && (
            <ul className="list-inside list-disc text-amber-900">
              {ex.issues.map((i, n) => (
                <li key={n}>{i.message}</li>
              ))}
            </ul>
          )}
          {ex.warnings.map((w) => (
            <p key={w} className="text-xs text-slate-600">
              ⚠ {w}
            </p>
          ))}
          <p className="text-xs text-slate-600">
            Validé le {fmtTs(ex.validated_at)}
            {ex.validated_by ? ` par ${ex.validated_by}` : ""}
            {Object.keys(ex.masked).length > 0 &&
              ` · anonymisé : ${Object.entries(ex.masked)
                .map(([k, n]) => `${n} ${k}`)
                .join(", ")}`}
            {ex.bank_removed.length > 0 && ` · retiré : ${ex.bank_removed.join(", ")}`}
          </p>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[480px] text-left text-xs">
              <caption className="sr-only">Valeurs lues par l'IA et valeurs validées</caption>
              <thead className="bg-slate-50 text-slate-600">
                <tr>
                  <th scope="col" className="px-2 py-1.5 font-semibold">
                    Champ
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-semibold">
                    Lu par l'IA
                  </th>
                  <th scope="col" className="px-2 py-1.5 font-semibold">
                    Validé par l'humain (exporté)
                  </th>
                </tr>
              </thead>
              <tbody>
                {ex.fields.map((f) => (
                  <tr key={f.name} className={`border-t border-slate-100 ${f.corrected ? "bg-violet-50/60" : ""}`}>
                    <td className="px-2 py-1.5">
                      <code>{f.name}</code>
                      {f.corrected && <span className="ml-1 rounded bg-violet-100 px-1 text-violet-800">corrigé</span>}
                    </td>
                    <td
                      className={`px-2 py-1.5 ${f.corrected ? "text-red-700 line-through decoration-red-300" : "text-slate-600"}`}
                      dir="auto"
                    >
                      {f.ai ?? <em className="not-italic text-slate-500">non lu</em>}
                    </td>
                    <td
                      className={`px-2 py-1.5 ${f.corrected ? "font-medium text-emerald-800" : "text-slate-800"}`}
                      dir="auto"
                    >
                      {f.human}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </li>
  );
}

/** Aperçu de la sélection : contrôle qualité, doublons, différences IA / humain ; génération confirmée. */
export function PreviewPanel({
  overview,
  criteria,
  preview,
  stale,
  busy,
  error,
  filter,
  page,
  onRefresh,
  onFilter,
  onPage,
  onGenerated,
}: {
  overview: FtOverview;
  criteria: FtCriteria;
  preview: FtPreview | null;
  stale: boolean;
  busy: boolean;
  error: string;
  filter: "" | "conforme" | "non_conforme" | "doublon";
  page: number;
  onRefresh: () => void;
  onFilter: (f: "" | "conforme" | "non_conforme" | "doublon") => void;
  onPage: (p: number) => void;
  onGenerated: () => void;
}) {
  const [confirm, setConfirm] = useState(false);
  const [accept, setAccept] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string; exp?: FtExport } | null>(null);
  const p = preview;
  const includeNc = !criteria.exclude_invalid && !!p?.non_conforme;
  const blocked = !p || stale || busy || p.exportable === 0 || p.compatibility.level === "incompatible";
  const format = overview.formats.find((f) => f.id === criteria.format)?.label;
  const target = overview.targets.find((t) => t.id === criteria.target)?.label;

  const generate = async () => {
    setGenerating(true);
    try {
      const r = await api.post<FtExport>("/quality/finetune/exports", { ...criteria, confirm_nonconforming: accept });
      setResult({ ok: true, text: `${r.data.exported} exemple(s) exportés dans ${r.data.filename}.`, exp: r.data });
    } catch (x) {
      setResult({ ok: false, text: errDetail(x).message });
    } finally {
      setGenerating(false);
      setConfirm(false);
      setAccept(false);
      onGenerated();
    }
  };
  const download = async (exp: FtExport) => {
    try {
      await downloadBlob(`/quality/finetune/exports/${exp.id}/download`, exp.filename ?? "export.jsonl");
    } catch (x) {
      setResult({ ok: false, text: errMsg(x) });
    }
  };

  return (
    <section className="card min-w-0 space-y-4 p-5" aria-labelledby="ft-preview">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="ft-preview" className="flex items-center gap-2 font-semibold text-slate-900">
          <ScanSearch size={18} className="text-blue-600" aria-hidden />
          Prévisualisation et contrôle qualité
        </h3>
        <button type="button" className={stale ? "btn-primary" : "btn-secondary"} onClick={onRefresh} disabled={busy}>
          {busy ? <Loader2 size={16} className="animate-spin" aria-hidden /> : <RefreshCw size={16} aria-hidden />}
          {stale ? "Appliquer les critères" : "Actualiser"}
        </button>
      </div>
      {stale && p && (
        <p role="status" className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Les critères ont changé : appliquez-les pour mettre à jour l'aperçu avant de générer l'export.
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      {!p ? (
        <div className="shimmer h-40 rounded-xl" aria-label="Chargement" />
      ) : (
        <div className={`space-y-4 ${busy ? "opacity-60" : ""}`} aria-busy={busy}>
          <dl className="grid grid-cols-2 gap-2 sm:grid-cols-5">
            {(
              [
                ["Sélectionnés", p.selected, ""],
                ["Conformes", p.conforme, "conforme"],
                ["Non conformes", p.non_conforme, "non_conforme"],
                ["Doublons", p.doublon, "doublon"],
                ["À exporter", p.exportable, null],
              ] as const
            ).map(([k, v, f]) => (
              <div key={k} className={`rounded-xl p-3 ${f === null ? "bg-blue-600 text-white" : "bg-slate-50"}`}>
                <dt className={`text-xs ${f === null ? "text-blue-100" : "text-slate-600"}`}>{k}</dt>
                <dd className="text-xl font-semibold tabular-nums">{v}</dd>
              </div>
            ))}
          </dl>

          <p className={`rounded-lg px-3 py-2 text-sm ${COMPAT[p.compatibility.level]}`}>
            <span className="font-medium">
              {format} → {target} :{" "}
              {p.compatibility.level === "compatible"
                ? "compatible"
                : p.compatibility.level === "a_verifier"
                  ? "à vérifier"
                  : "incompatible"}
              .
            </span>{" "}
            {p.compatibility.message}
          </p>
          {Object.keys(p.by_issue).length > 0 && (
            <p className="text-sm text-slate-700">
              Défauts détectés :{" "}
              {Object.entries(p.by_issue)
                .map(([k, n]) => `${p.issue_labels[k] ?? k} (${n})`)
                .join(" · ")}
            </p>
          )}
          {p.warnings.map((w) => (
            <p key={w} className="flex items-start gap-2 text-sm text-amber-900">
              <AlertTriangle size={15} className="mt-0.5 shrink-0" aria-hidden />
              {w}
            </p>
          ))}

          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filtrer les exemples">
            {(
              [
                ["", "Tous"],
                ["conforme", "Conformes"],
                ["non_conforme", "Non conformes"],
                ["doublon", "Doublons"],
              ] as const
            ).map(([k, l]) => (
              <button
                key={k}
                type="button"
                className={`chip ${filter === k ? "chip-on" : ""}`}
                aria-pressed={filter === k}
                onClick={() => onFilter(k)}
              >
                {l}
              </button>
            ))}
          </div>
          {p.items.length === 0 ? (
            <p className="rounded-xl bg-slate-50 px-4 py-6 text-center text-sm text-slate-600">
              Aucun exemple ne correspond : élargissez la période, les types de document ou décochez « Documents
              corrigés uniquement ».
            </p>
          ) : (
            <ul className="space-y-2">
              {p.items.map((ex) => (
                <Example key={ex.document.id} ex={ex} />
              ))}
            </ul>
          )}
          <Pager page={page} total={p.total} size={p.size} onPage={onPage} label="exemples" />

          {/* E. Génération */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
            <p className="text-sm text-slate-600">
              {p.compatibility.level === "incompatible"
                ? "Choisissez un format compatible avec la plateforme visée."
                : p.exportable === 0
                  ? "Aucun exemple à exporter avec ces critères."
                  : `${p.exportable} exemple(s) seront exportés en JSONL.`}
            </p>
            <button type="button" className="btn-primary" disabled={blocked} onClick={() => setConfirm(true)}>
              <FileJson size={16} aria-hidden />
              Générer le fichier JSONL
            </button>
          </div>
          {result && (
            <div
              role={result.ok ? "status" : "alert"}
              className={`flex flex-wrap items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm ${result.ok ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-800"}`}
            >
              <span>{result.text}</span>
              {result.exp && (
                <button type="button" className="btn-secondary !py-1.5" onClick={() => download(result.exp!)}>
                  <Download size={15} aria-hidden />
                  Télécharger
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {confirm && p && (
        <Dialog title="Générer l'export" onClose={() => setConfirm(false)}>
          <div className="space-y-3 text-sm">
            <ul className="space-y-1 text-slate-700">
              <li>
                <strong>{p.exportable}</strong> exemple(s) · {format}
              </li>
              <li>Plateforme : {target}</li>
              <li>
                Anonymisation :{" "}
                {criteria.anonymize ? (
                  "oui"
                ) : (
                  <strong className="text-red-700">non (données personnelles incluses)</strong>
                )}
              </li>
              <li>
                Coordonnées bancaires :{" "}
                {criteria.exclude_bank ? "exclues" : <strong className="text-red-700">incluses</strong>}
              </li>
            </ul>
            {includeNc && (
              <label className="flex items-start gap-2 rounded-lg bg-amber-50 p-2 text-amber-900">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={accept}
                  onChange={(e) => setAccept(e.target.checked)}
                />
                J'inclus en connaissance de cause {p.non_conforme} exemple(s) non conforme(s) (incomplets ou invalides).
              </label>
            )}
            <p className="text-xs text-slate-600">
              L'export est enregistré dans l'historique avec vos critères et votre nom.
            </p>
            <div className="flex justify-end gap-2 border-t border-slate-100 pt-3">
              <button type="button" className="btn-secondary" onClick={() => setConfirm(false)}>
                Annuler
              </button>
              <button
                type="button"
                className="btn-primary"
                disabled={generating || (includeNc && !accept)}
                onClick={generate}
              >
                {generating && <Loader2 size={16} className="animate-spin" aria-hidden />}
                Générer
              </button>
            </div>
          </div>
        </Dialog>
      )}
    </section>
  );
}
