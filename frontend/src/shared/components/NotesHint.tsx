import { useEffect, useRef, useState } from "react";
import { Info } from "lucide-react";

/** Remarques de calcul repliées en un bouton « À savoir (n) » : la page reste compacte, l'information reste
 * accessible (bouton annoncé replié / déplié, fermeture par Échap ou clic à l'extérieur). */
export function NotesHint({ notes, label = "À savoir" }: { notes: string[]; label?: string }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);
  if (!notes.length) return null;
  return (
    <div ref={box} className="relative">
      <button
        type="button"
        className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-800 hover:bg-blue-100"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <Info size={14} aria-hidden />
        {label} ({notes.length})
      </button>
      {open && (
        <div
          role="note"
          className="absolute right-0 z-30 mt-2 w-[min(28rem,80vw)] rounded-xl border border-blue-100 bg-white p-3 text-sm text-slate-700 shadow-lg"
        >
          <ul className="space-y-1.5">
            {notes.map((n) => (
              <li key={n} className="flex gap-2">
                <Info size={14} className="mt-0.5 shrink-0 text-blue-600" aria-hidden />
                <span>{n}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
