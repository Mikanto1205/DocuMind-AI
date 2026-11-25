import type { ReactNode } from "react";
import type { AliasStatus } from "@/features/quality/types";
import { StatusPill } from "@/features/quality/components/integrity/ui";

/** En-tête numéroté d'une partie de la page (repère visuel de l'ordre de lecture). */
export function Step({
  n,
  id,
  title,
  count,
  children,
}: {
  n: number;
  id: string;
  title: string;
  count?: number;
  children: ReactNode;
}) {
  return (
    <div className="flex gap-3">
      <span
        className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-blue-600 text-sm font-semibold text-white"
        aria-hidden
      >
        {n}
      </span>
      <div>
        <h3 id={id} className="flex items-center gap-2 font-semibold text-slate-900">
          {title}
          {count != null && (
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">{count}</span>
          )}
        </h3>
        <p className="text-sm text-slate-600">{children}</p>
      </div>
    </div>
  );
}

const STATUS: Record<AliasStatus, [Parameters<typeof StatusPill>[0]["tone"], string]> = {
  validee: ["ok", "Validé"],
  desactivee: ["neutral", "Désactivé"],
  proposee: ["warn", "À vérifier"],
  refusee: ["error", "Refusé"],
};

export function AliasStatusPill({ status }: { status: AliasStatus }) {
  const [tone, label] = STATUS[status];
  return <StatusPill tone={tone}>{label}</StatusPill>;
}
