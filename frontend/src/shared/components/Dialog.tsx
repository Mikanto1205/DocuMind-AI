import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { AlertTriangle, X } from "lucide-react";

/** Fenêtre modale : Échap, clic extérieur ou bouton pour fermer ; rendue dans <body> (portail). */
export function Dialog({
  title,
  onClose,
  children,
  width = "max-w-md",
}: {
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
  width?: string;
}) {
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Fenêtres superposées : Échap ne ferme que celle du dessus (la dernière ouverte)
    const onKey = (e: KeyboardEvent) => {
      const all = document.querySelectorAll("[role=dialog]");
      if (e.key === "Escape" && all[all.length - 1] === panel.current) onClose();
    };
    document.addEventListener("keydown", onKey);
    panel.current?.focus();
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/40 p-4 pt-[12vh]"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        tabIndex={-1}
        style={{ outline: "none" }}
        className={`w-full ${width} animate-fade rounded-2xl bg-white shadow-xl`}
      >
        <div className="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5">
          <h3 className="font-semibold text-slate-900">{title}</h3>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            aria-label="Fermer"
          >
            <X size={18} />
          </button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>,
    document.body,
  );
}

/** Confirmation d'une action destructive : le bouton rouge n'agit qu'après un clic explicite. */
export function ConfirmDialog({
  title,
  message,
  confirmLabel,
  onConfirm,
  onClose,
}: {
  title: string;
  message: ReactNode;
  confirmLabel: string;
  onConfirm: () => Promise<void>;
  onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      await onConfirm();
      onClose();
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog title={title} onClose={onClose}>
      <div className="flex gap-3">
        <span className="h-fit rounded-full bg-red-50 p-2 text-red-600">
          <AlertTriangle size={18} />
        </span>
        <div className="text-sm text-slate-600">{message}</div>
      </div>
      <div className="mt-5 flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>
          Annuler
        </button>
        <button
          type="button"
          className="btn-primary !bg-red-600 hover:!bg-red-700"
          onClick={run}
          disabled={busy}
          autoFocus
        >
          {confirmLabel}
        </button>
      </div>
    </Dialog>
  );
}

/** Renommage : champ prérempli, validé par Entrée. */
export function RenameDialog({
  initial,
  onSave,
  onClose,
}: {
  initial: string;
  onSave: (title: string) => Promise<void>;
  onClose: () => void;
}) {
  const [value, setValue] = useState(initial);
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!value.trim()) return;
    setBusy(true);
    try {
      await onSave(value.trim());
      onClose();
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog title="Renommer la conversation" onClose={onClose}>
      <form onSubmit={submit}>
        <label htmlFor="conv-title" className="text-sm font-medium text-slate-700">
          Titre
        </label>
        <input
          id="conv-title"
          className="input mt-1"
          value={value}
          maxLength={120}
          autoFocus
          onFocus={(e) => e.target.select()}
          onChange={(e) => setValue(e.target.value)}
        />
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Annuler
          </button>
          <button className="btn-primary" disabled={busy || !value.trim() || value.trim() === initial}>
            Enregistrer
          </button>
        </div>
      </form>
    </Dialog>
  );
}
