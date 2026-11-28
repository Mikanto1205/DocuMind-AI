import { Archive, ArchiveRestore, Circle, CircleCheck, ExternalLink } from "lucide-react";
import type { AppNotification } from "@/features/notifications/types";
import { categoryStyle, PRIORITY, when } from "@/features/notifications/format";

/** Une notification : catégorie (icône), titre, résumé, priorité, nature (alerte / événement), date et actions. */
export function NotificationItem({
  n,
  onOpen,
  onRead,
  onArchive,
}: {
  n: AppNotification;
  onOpen: (n: AppNotification) => void;
  onRead: (n: AppNotification, read: boolean) => void;
  onArchive: (n: AppNotification, archived: boolean) => void;
}) {
  const cat = categoryStyle(n.category);
  const p = PRIORITY[n.priority] ?? PRIORITY.info;
  return (
    <li className={`group relative flex gap-3 py-3 pl-3 pr-2 ${n.read ? "" : "bg-blue-50/40"}`}>
      <span className={`absolute inset-y-2 left-0 w-1 rounded-full ${p.bar}`} aria-hidden />
      <span className={`mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${cat.tone}`}>
        <cat.icon size={17} aria-hidden />
      </span>
      <div className="min-w-0 flex-1">
        <button
          type="button"
          className="block w-full text-left"
          onClick={() => onOpen(n)}
          title={n.link ? "Ouvrir la page concernée" : undefined}
        >
          <span className="flex items-start gap-1.5">
            {!n.read && <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-blue-600" aria-label="Non lue" />}
            <span className={`text-sm ${n.read ? "font-medium text-slate-700" : "font-semibold text-slate-900"}`}>
              {n.title}
            </span>
            {n.link && <ExternalLink size={12} className="mt-1 shrink-0 text-slate-400" aria-hidden />}
          </span>
          <span className="mt-0.5 line-clamp-2 text-xs text-slate-600">{n.message}</span>
        </button>
        <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
          <span className={`rounded-full px-1.5 py-px font-medium ring-1 ${p.badge}`}>{p.label}</span>
          <span className="rounded-full bg-slate-100 px-1.5 py-px text-slate-600">
            {n.type === "evenement" ? "Événement" : "Alerte"} · {n.category_label ?? cat.label}
          </span>
          <time dateTime={n.created_at ?? undefined}>{when(n.created_at)}</time>
        </div>
      </div>
      <div className="flex shrink-0 flex-col gap-1 opacity-70 transition group-hover:opacity-100 focus-within:opacity-100">
        <button
          type="button"
          className="rounded-md p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          onClick={() => onRead(n, !n.read)}
          aria-label={n.read ? `Marquer « ${n.title} » comme non lue` : `Marquer « ${n.title} » comme lue`}
          title={n.read ? "Marquer comme non lue" : "Marquer comme lue"}
        >
          {n.read ? <Circle size={15} /> : <CircleCheck size={15} />}
        </button>
        <button
          type="button"
          className="rounded-md p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          onClick={() => onArchive(n, !n.archived)}
          aria-label={n.archived ? `Désarchiver « ${n.title} »` : `Archiver « ${n.title} »`}
          title={n.archived ? "Désarchiver" : "Archiver"}
        >
          {n.archived ? <ArchiveRestore size={15} /> : <Archive size={15} />}
        </button>
      </div>
    </li>
  );
}
