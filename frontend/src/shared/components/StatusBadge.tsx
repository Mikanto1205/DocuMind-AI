import { STATUS_LABELS } from "@/shared/utils";

const STYLES: Record<string, string> = {
  uploaded: "bg-slate-100 text-slate-700",
  processing: "bg-amber-100 text-amber-700",
  a_valider: "bg-blue-100 text-blue-700",
  valide: "bg-emerald-100 text-emerald-700",
  integre: "bg-teal-100 text-teal-700",
  rejete: "bg-red-100 text-red-700",
  erreur: "bg-red-100 text-red-700",
};
const LIVE = new Set(["uploaded", "processing"]);

export default function StatusBadge({ status }: { status: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium transition-colors ${STYLES[status] ?? STYLES.uploaded}`}
    >
      {LIVE.has(status) && (
        <span className="relative flex h-2 w-2">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-current opacity-60" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-current" />
        </span>
      )}
      {STATUS_LABELS[status] ?? status}
    </span>
  );
}
