import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Archive,
  ArchiveRestore,
  ExternalLink,
  FileDown,
  FileText,
  Info,
  Link2,
  Paperclip,
  Share2,
  Trash2,
  X,
  Zap,
} from "lucide-react";
import type { ConversationDetail } from "@/features/assistant/types";
import { fullDate, MIME_LABELS } from "@/features/assistant/utils";
import { fmtSize, typeLabel } from "@/shared/utils";

const COLLAPSED = 4;

function Section({ title, icon: Icon, children }: { title: string; icon: typeof Info; children: React.ReactNode }) {
  return (
    <section className="border-b border-slate-100 p-4 last:border-b-0">
      <h4 className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        <Icon size={14} />
        {title}
      </h4>
      {children}
    </section>
  );
}

/** Panneau « Contexte de la conversation » : documents associés, informations, actions rapides. */
export function ContextPanel({
  conv,
  onAttach,
  onDetach,
  onExport,
  onShare,
  onCopyLink,
  onArchive,
  onDelete,
  onClose,
  exporting,
}: {
  conv: ConversationDetail | null;
  onAttach: () => void;
  onDetach: (docId: string) => void;
  onExport: () => void;
  onShare: () => void;
  onCopyLink: () => void;
  onArchive: () => void;
  onDelete: () => void;
  onClose?: () => void;
  exporting: boolean;
}) {
  const [all, setAll] = useState(false);
  const docs = conv?.documents ?? [];
  const shown = all ? docs : docs.slice(0, COLLAPSED);
  const status = !conv
    ? null
    : conv.archived
      ? ["Archivée", "bg-slate-100 text-slate-600"]
      : ["Active", "bg-emerald-50 text-emerald-700"];

  return (
    <aside className="card flex h-full min-h-0 flex-col overflow-hidden" aria-label="Contexte de la conversation">
      <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
        <h3 className="font-semibold text-slate-900">Contexte de la conversation</h3>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="rounded p-1 text-slate-400 hover:bg-slate-100"
            aria-label="Fermer le panneau"
          >
            <X size={16} />
          </button>
        )}
      </div>

      {!conv ? (
        <p className="p-4 text-sm text-slate-500">
          Ouvrez une conversation, ou posez une question pour en démarrer une : ses documents et ses informations
          s'afficheront ici.
        </p>
      ) : (
        <div className="min-h-0 flex-1 overflow-y-auto">
          <Section title={`Documents associés (${docs.length})`} icon={FileText}>
            {docs.length === 0 ? (
              <p className="text-xs text-slate-500">
                Aucun document pour l'instant. Joignez-en un, ou les documents cités par les réponses s'ajouteront ici.
              </p>
            ) : (
              <ul className="space-y-2">
                {shown.map((d) => (
                  <li key={d.id} className="group flex items-start gap-2.5 rounded-lg border border-slate-100 p-2">
                    <span className="mt-0.5 rounded-md bg-blue-50 p-1.5 text-blue-600">
                      <FileText size={14} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <Link
                        to={`/documents/${d.id}`}
                        className="flex items-center gap-1 text-sm font-medium text-slate-800 hover:text-blue-700"
                        title={`Consulter ${d.filename}`}
                      >
                        <span className="truncate">{d.filename}</span>
                        <ExternalLink size={11} className="shrink-0 opacity-50" />
                      </Link>
                      <span className="block text-[11px] text-slate-500">
                        {MIME_LABELS[d.mime_type] ?? d.mime_type.split("/").pop()?.toUpperCase()} ·{" "}
                        {fmtSize(d.size_bytes)} · {typeLabel(d.doc_type, d.doc_type_label)}
                      </span>
                      <span className="block text-[11px] text-slate-400">
                        {d.origin === "joint" ? "Joint" : "Cité"} le {fullDate(d.added_at)}
                      </span>
                    </span>
                    {conv.owner && (
                      <button
                        type="button"
                        onClick={() => onDetach(d.id)}
                        className="rounded p-1 text-slate-300 transition hover:bg-slate-100 hover:text-slate-600"
                        aria-label={`Retirer ${d.filename} de la conversation`}
                        title="Retirer de la conversation (le document n'est pas supprimé)"
                      >
                        <X size={13} />
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
            <div className="mt-3 flex items-center justify-between gap-2">
              {conv.owner && (
                <button
                  type="button"
                  onClick={onAttach}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:underline"
                >
                  <Paperclip size={13} />
                  Joindre un document
                </button>
              )}
              {docs.length > COLLAPSED && (
                <button
                  type="button"
                  onClick={() => setAll(!all)}
                  className="text-xs font-medium text-blue-600 hover:underline"
                >
                  {all ? "Réduire" : `Tout voir (${docs.length})`}
                </button>
              )}
            </div>
          </Section>

          <Section title="Informations" icon={Info}>
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-2 text-sm">
              <dt className="text-slate-500">Dernière activité</dt>
              <dd className="text-right text-slate-800">{fullDate(conv.updated_at)}</dd>
              <dt className="text-slate-500">Créée le</dt>
              <dd className="text-right text-slate-800">{fullDate(conv.created_at)}</dd>
              <dt className="text-slate-500">Messages</dt>
              <dd className="text-right tabular-nums text-slate-800">{conv.messages.length}</dd>
              <dt className="text-slate-500">Statut</dt>
              <dd className="flex flex-wrap justify-end gap-1">
                {status && (
                  <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${status[1]}`}>{status[0]}</span>
                )}
                {conv.pinned && (
                  <span className="rounded-full bg-blue-50 px-2 py-0.5 text-xs font-medium text-blue-700">
                    Épinglée
                  </span>
                )}
                {conv.shared && (
                  <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
                    Partagée
                  </span>
                )}
              </dd>
            </dl>
          </Section>

          <Section title="Actions rapides" icon={Zap}>
            <div className="space-y-1">
              <QuickAction
                icon={FileDown}
                label={exporting ? "Export en cours…" : "Exporter en PDF"}
                onClick={onExport}
                disabled={exporting || !conv.messages.length}
              />
              {conv.owner && (
                <QuickAction
                  icon={Share2}
                  label={conv.shared ? "Arrêter le partage" : "Partager avec mon équipe"}
                  hint={conv.shared ? undefined : "Lecture seule, membres de votre organisation"}
                  onClick={onShare}
                />
              )}
              {conv.shared && <QuickAction icon={Link2} label="Copier le lien" onClick={onCopyLink} />}
              {conv.owner && (
                <QuickAction
                  icon={conv.archived ? ArchiveRestore : Archive}
                  label={conv.archived ? "Désarchiver" : "Archiver cette conversation"}
                  onClick={onArchive}
                />
              )}
              {conv.owner && (
                <QuickAction icon={Trash2} label="Supprimer cette conversation" onClick={onDelete} danger />
              )}
            </div>
          </Section>
        </div>
      )}
    </aside>
  );
}

function QuickAction({
  icon: Icon,
  label,
  hint,
  onClick,
  danger,
  disabled,
}: {
  icon: typeof Info;
  label: string;
  hint?: string;
  onClick: () => void;
  danger?: boolean;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm transition disabled:cursor-not-allowed disabled:opacity-50 ${
        danger ? "text-red-600 hover:bg-red-50" : "text-slate-700 hover:bg-slate-50"
      }`}
    >
      <Icon size={15} className="shrink-0" />
      <span className="min-w-0">
        <span className="block">{label}</span>
        {hint && <span className="block text-[11px] text-slate-400">{hint}</span>}
      </span>
    </button>
  );
}
