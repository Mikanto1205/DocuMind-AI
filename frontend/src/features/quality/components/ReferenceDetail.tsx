import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  CalendarCheck,
  CheckCircle2,
  ExternalLink,
  Eye,
  FileText,
  FileWarning,
  ListChecks,
  Loader2,
  Pencil,
  Trash2,
  UserRound,
  X,
} from "lucide-react";
import { api } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import DocumentViewer from "@/features/documents/components/DocumentViewer";
import { fmtDate, humanize, STATUS_LABELS, typeLabel } from "@/shared/utils";
import type { RefCase } from "@/features/quality/types";
import { displayName, MAIN_FIELDS, refTypeStyle } from "@/features/quality/refTypes";

const UNKNOWN = "Historique indisponible";

/** Miniature de la première page (même rendu que la visionneuse) : chargement, puis image ou message explicite. */
function Thumbnail({ item, onOpen }: { item: RefCase; onOpen: () => void }) {
  const [src, setSrc] = useState<string | null>(null);
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const [Icon] = refTypeStyle(item.doc_type);

  useEffect(() => {
    let url: string | null = null;
    let cancelled = false;
    setSrc(null);
    setState("loading");
    api
      .get(`/documents/${item.document_id}/preview/1`, { responseType: "blob" })
      .then((r) => {
        if (cancelled) return;
        url = URL.createObjectURL(r.data);
        setSrc(url);
        setState("ok");
      })
      .catch(() => !cancelled && setState("error"));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [item.document_id]);

  return (
    <button
      type="button"
      onClick={onOpen}
      disabled={state === "error"}
      title={state === "error" ? undefined : "Agrandir le document"}
      className="group relative mx-auto block h-52 w-40 shrink-0 overflow-hidden rounded-xl border border-slate-200 bg-slate-50 shadow-sm transition enabled:hover:shadow-md lg:mx-0"
    >
      {state === "ok" && src && (
        <img src={src} alt={`Aperçu de ${item.name}`} className="h-full w-full object-cover object-top" />
      )}
      {state === "loading" && (
        <span className="flex h-full flex-col items-center justify-center gap-2 text-xs text-slate-500">
          <Loader2 size={22} className="animate-spin text-blue-500" />
          Chargement de l'aperçu…
        </span>
      )}
      {state === "error" && (
        <span className="flex h-full flex-col items-center justify-center gap-2 px-3 text-center text-xs text-slate-500">
          <FileWarning size={26} className="text-amber-500" />
          Aperçu indisponible : fichier original introuvable ou illisible.
        </span>
      )}
      {state === "ok" && (
        <span className="absolute inset-0 hidden items-center justify-center bg-slate-900/40 text-xs font-medium text-white group-hover:flex">
          <Eye size={16} className="mr-1" /> Agrandir
        </span>
      )}
      <span className="absolute bottom-2 left-1/2 inline-flex max-w-[90%] -translate-x-1/2 items-center gap-1 truncate rounded-md bg-blue-600 px-2 py-0.5 text-xs font-semibold text-white shadow-sm">
        <Icon size={12} className="shrink-0" />
        <span className="truncate">{typeLabel(item.doc_type, item.doc_type_label)}</span>
      </span>
    </button>
  );
}

export function ReferenceDetail({
  item,
  manage,
  onEdit,
  onRemove,
  onClose,
}: {
  item: RefCase;
  manage: boolean;
  onEdit: () => void;
  onRemove: () => void;
  onClose: () => void;
}) {
  const [viewing, setViewing] = useState(false);
  const expected = item.expected ?? {};
  const keys = Object.keys(expected);
  // Champs usuels (n° de facture, date, fournisseur, montants…) d'abord, puis les autres dans l'ordre enregistré
  const ordered = [...MAIN_FIELDS.filter((k) => k in expected), ...keys.filter((k) => !MAIN_FIELDS.includes(k))];
  const status = item.doc_status ?? "valide";

  return (
    <section
      aria-label={`Détail de ${item.name}`}
      className="animate-fade relative grid gap-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:grid-cols-[auto_1fr_auto]"
    >
      <button
        type="button"
        onClick={onClose}
        className="absolute right-3 top-3 rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
        aria-label="Fermer le détail"
      >
        <X size={18} />
      </button>

      <Thumbnail item={item} onOpen={() => setViewing(true)} />

      <div className="min-w-0 space-y-4">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2 pr-8 lg:pr-0">
            <h4 className="min-w-0 truncate text-lg font-semibold text-slate-900" title={item.name}>
              {displayName(item.name)}
            </h4>
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700 ring-1 ring-emerald-100">
              <CheckCircle2 size={13} />
              {STATUS_LABELS[status] ?? status}
            </span>
          </div>
          <ul className="flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-slate-600">
            <li className="inline-flex items-center gap-1.5">
              <CalendarCheck size={15} className="text-slate-400" />
              Validé le : {item.validated_at ? fmtDate(item.validated_at) : <i className="text-slate-400">{UNKNOWN}</i>}
            </li>
            <li className="inline-flex items-center gap-1.5">
              <UserRound size={15} className="text-slate-400" />
              Par : {item.validated_by ?? <i className="text-slate-400">{UNKNOWN}</i>}
            </li>
            <li className="inline-flex items-center gap-1.5">
              <FileText size={15} className="text-slate-400" />
              Type : {typeLabel(item.doc_type, item.doc_type_label)}
            </li>
            <li className="inline-flex items-center gap-1.5">
              <ListChecks size={15} className="text-slate-400" />
              {keys.length} champ{keys.length > 1 ? "s" : ""} de référence
            </li>
          </ul>
        </div>

        <div>
          <p className="mb-2 text-sm font-semibold text-slate-800">Champs de référence (validés par un humain)</p>
          {keys.length === 0 ? (
            <p className="text-sm text-slate-500">Aucun champ de référence enregistré pour ce document.</p>
          ) : (
            <dl className="grid max-h-72 gap-x-4 gap-y-2 overflow-y-auto pr-1 sm:grid-cols-2 xl:grid-cols-3">
              {ordered.map((k) => (
                <div key={k} className="min-w-0 rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
                  <dt className="truncate text-xs text-slate-500" title={k}>
                    {humanize(k)}
                  </dt>
                  <dd dir="auto" className="break-words text-sm font-medium text-slate-800">
                    {expected[k]}
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      </div>

      <div className="space-y-2 border-slate-100 lg:w-56 lg:border-l lg:pl-5">
        <p className="font-semibold text-slate-900">Actions rapides</p>
        <button type="button" className="btn-secondary w-full !justify-start" onClick={() => setViewing(true)}>
          <Eye size={16} />
          Voir le document
        </button>
        {manage && (
          <>
            <button type="button" className="btn-secondary w-full !justify-start" onClick={onEdit}>
              <Pencil size={16} />
              Modifier les valeurs
            </button>
            <button
              type="button"
              className="btn-secondary w-full !justify-start !border-red-200 !bg-red-50 !text-red-600 hover:!bg-red-100"
              onClick={onRemove}
            >
              <Trash2 size={16} />
              Retirer du jeu
            </button>
          </>
        )}
        <Link
          to={`/documents/${item.document_id}`}
          className="inline-flex items-center gap-1 pt-1 text-xs text-blue-600 hover:underline"
        >
          <ExternalLink size={12} />
          Ouvrir la fiche du document
        </Link>
      </div>

      {viewing && (
        <Dialog title={displayName(item.name)} onClose={() => setViewing(false)} width="max-w-4xl">
          <div className="max-h-[75vh] overflow-y-auto">
            <DocumentViewer
              id={item.document_id}
              filename={item.name}
              analyzing={false}
              fields={[]}
              activeField={null}
            />
          </div>
        </Dialog>
      )}
    </section>
  );
}
