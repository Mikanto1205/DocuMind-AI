import { useId, useState, type ReactNode } from "react";
import { AlertTriangle, Check, CheckCircle2, ChevronLeft, ChevronRight, Copy, HelpCircle, XCircle } from "lucide-react";

/** Infobulle accessible : ouverte au survol ET au focus clavier, lue par les lecteurs d'écran. */
export function InfoTip({ label, children }: { label: string; children: ReactNode }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  return (
    <span className="relative inline-flex align-middle">
      <button
        type="button"
        aria-label={`Aide : ${label}`}
        aria-describedby={open ? id : undefined}
        aria-expanded={open}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
        className="rounded-full p-0.5 text-slate-500 hover:text-blue-600"
      >
        <HelpCircle size={15} />
      </button>
      {open && (
        <span
          id={id}
          role="tooltip"
          className="absolute left-1/2 top-full z-30 mt-1.5 w-64 -translate-x-1/2 rounded-lg bg-slate-900 px-3 py-2 text-xs font-normal leading-relaxed text-white shadow-lg"
        >
          {children}
        </span>
      )}
    </span>
  );
}

const TONES = {
  ok: ["bg-emerald-50 text-emerald-800 ring-emerald-200", CheckCircle2],
  warn: ["bg-amber-50 text-amber-800 ring-amber-200", AlertTriangle],
  error: ["bg-red-50 text-red-800 ring-red-200", XCircle],
  neutral: ["bg-slate-100 text-slate-700 ring-slate-200", HelpCircle],
} as const;

/** Statut : icône + texte + couleur (jamais la couleur seule). */
export function StatusPill({ tone, children }: { tone: keyof typeof TONES; children: ReactNode }) {
  const [cls, Icon] = TONES[tone];
  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ${cls}`}
    >
      <Icon size={13} aria-hidden />
      {children}
    </span>
  );
}

/** Empreinte en police à chasse fixe, abrégée, avec copie de la valeur complète. */
export function Hash({ value, short = 16, label = "l'empreinte" }: { value: string; short?: number; label?: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* presse-papiers refusé : la valeur reste sélectionnable */
    }
  };
  return (
    <span className="inline-flex max-w-full items-center gap-1">
      <code className="truncate font-mono text-xs text-slate-700" title={value}>
        {value.length > short ? `${value.slice(0, short)}…${value.slice(-6)}` : value}
      </code>
      <button
        type="button"
        onClick={copy}
        className="shrink-0 rounded p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
        aria-label={copied ? "Copié" : `Copier ${label}`}
        title={copied ? "Copié" : `Copier ${label}`}
      >
        {copied ? <Check size={13} className="text-emerald-600" /> : <Copy size={13} />}
      </button>
    </span>
  );
}

export function Pager({
  page,
  total,
  size,
  onPage,
  label,
}: {
  page: number;
  total: number;
  size: number;
  onPage: (p: number) => void;
  label: string;
}) {
  const pages = Math.max(1, Math.ceil(total / size));
  if (total === 0) return null;
  return (
    <nav
      className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 px-4 py-3 text-sm text-slate-600"
      aria-label={`Pagination : ${label}`}
    >
      <span>
        {(page - 1) * size + 1}–{Math.min(page * size, total)} sur {total.toLocaleString("fr-FR")}
      </span>
      <span className="flex items-center gap-1">
        <button
          type="button"
          className="btn-secondary !px-2.5 !py-1.5"
          disabled={page <= 1}
          onClick={() => onPage(page - 1)}
          aria-label="Page précédente"
        >
          <ChevronLeft size={15} />
        </button>
        <span className="px-2" aria-live="polite">
          Page {page} sur {pages}
        </span>
        <button
          type="button"
          className="btn-secondary !px-2.5 !py-1.5"
          disabled={page >= pages}
          onClick={() => onPage(page + 1)}
          aria-label="Page suivante"
        >
          <ChevronRight size={15} />
        </button>
      </span>
    </nav>
  );
}
