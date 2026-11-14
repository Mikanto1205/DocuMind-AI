import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Check, FileText, Search, UploadCloud } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import type { DocumentItem } from "@/features/documents/types";
import { Dialog } from "@/features/assistant/components/Dialog";
import { STATUS_LABELS, typeLabel } from "@/shared/utils";

const MAX = 10;

/** Choix de documents existants à joindre : recherche dans les documents de l'organisation (droits vérifiés
 * par le serveur), sélection multiple. L'assistant les privilégie ensuite dans ses recherches. */
export function AttachDialog({
  already,
  onAttach,
  onClose,
}: {
  already: string[];
  onAttach: (ids: string[]) => Promise<void>;
  onClose: () => void;
}) {
  const [search, setSearch] = useState("");
  const [docs, setDocs] = useState<DocumentItem[] | null>(null);
  const [error, setError] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const t = setTimeout(async () => {
      try {
        const r = await api.get<DocumentItem[]>("/documents", {
          params: { search: search.trim() || undefined, limit: 30 },
        });
        setDocs(r.data.filter((d) => d.status !== "erreur"));
        setError("");
      } catch (e) {
        setError(errMsg(e));
      }
    }, 250);
    return () => clearTimeout(t);
  }, [search]);

  const toggle = (id: string) =>
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length >= MAX ? p : [...p, id]));

  const submit = async () => {
    setBusy(true);
    try {
      await onAttach(picked);
      onClose();
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog title="Joindre des documents à la conversation" onClose={onClose} width="max-w-lg">
      <label className="relative block">
        <Search size={15} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
        <input
          type="search"
          autoFocus
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Rechercher un document (nom, contenu)…"
          className="input !pl-8"
          aria-label="Rechercher un document"
        />
      </label>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      <ul className="mt-3 max-h-72 space-y-1 overflow-y-auto">
        {docs === null && <li className="shimmer h-24 rounded-lg" />}
        {docs?.length === 0 && <li className="py-6 text-center text-sm text-slate-500">Aucun document trouvé.</li>}
        {docs?.map((d) => {
          const isAlready = already.includes(d.id);
          const on = picked.includes(d.id);
          return (
            <li key={d.id}>
              <button
                type="button"
                disabled={isAlready}
                onClick={() => toggle(d.id)}
                aria-pressed={on}
                className={`flex w-full items-center gap-3 rounded-lg border px-3 py-2 text-left text-sm transition disabled:cursor-default disabled:opacity-50 ${
                  on ? "border-blue-300 bg-blue-50" : "border-slate-100 hover:bg-slate-50"
                }`}
              >
                <span
                  className={`flex h-5 w-5 shrink-0 items-center justify-center rounded border ${on ? "border-blue-600 bg-blue-600 text-white" : "border-slate-300"}`}
                >
                  {(on || isAlready) && <Check size={13} />}
                </span>
                <FileText size={15} className="shrink-0 text-slate-400" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium text-slate-800">{d.filename}</span>
                  <span className="block text-xs text-slate-500">
                    {typeLabel(d.doc_type, d.doc_type_label)} · {STATUS_LABELS[d.status] ?? d.status}
                    {isAlready && " · déjà associé"}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
        <Link
          to="/upload"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:underline"
        >
          <UploadCloud size={14} />
          Importer un nouveau document
        </Link>
        <div className="flex gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Annuler
          </button>
          <button type="button" className="btn-primary" disabled={!picked.length || busy} onClick={submit}>
            Joindre {picked.length > 0 && `(${picked.length})`}
          </button>
        </div>
      </div>
    </Dialog>
  );
}
