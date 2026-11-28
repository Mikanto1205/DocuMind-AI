import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import {
  ToastContext,
  type ToastApi,
  type ToastKind,
  type ToastOptions,
  type ToastPrefs,
} from "@/shared/components/toast/toastContext";

interface Toast {
  id: number;
  kind: ToastKind;
  message: string;
  detail?: string;
}

const STYLE: Record<ToastKind, { icon: typeof Info; box: string; iconTone: string; label: string }> = {
  success: { icon: CheckCircle2, box: "border-emerald-200", iconTone: "text-emerald-600", label: "Succès" },
  error: { icon: XCircle, box: "border-red-200", iconTone: "text-red-600", label: "Erreur" },
  warning: { icon: AlertTriangle, box: "border-amber-200", iconTone: "text-amber-600", label: "Attention" },
  info: { icon: Info, box: "border-blue-200", iconTone: "text-blue-600", label: "Information" },
};

function ToastItem({ t, duration, onClose }: { t: Toast; duration: number; onClose: () => void }) {
  const s = STYLE[t.kind];
  const [paused, setPaused] = useState(false);
  // Erreurs affichées plus longtemps (le temps de lire l'explication) ; pause au survol ou au focus
  const ms = (t.kind === "error" ? duration + 3 : duration) * 1000;
  const left = useRef(ms);
  useEffect(() => {
    if (paused) return;
    const start = Date.now();
    const timer = setTimeout(onClose, left.current);
    return () => {
      clearTimeout(timer);
      left.current -= Date.now() - start;
    };
  }, [paused, onClose]);
  return (
    <div
      role={t.kind === "error" ? "alert" : "status"}
      className={`pointer-events-auto flex w-full items-start gap-3 rounded-xl border bg-white px-4 py-3 text-sm shadow-lg ring-1 ring-black/5 animate-pop ${s.box}`}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
    >
      <s.icon size={20} className={`mt-0.5 shrink-0 ${s.iconTone}`} aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="font-medium text-slate-900">
          <span className="sr-only">{s.label} : </span>
          {t.message}
        </p>
        {t.detail && <p className="mt-0.5 break-words text-xs text-slate-600">{t.detail}</p>}
      </div>
      <button
        type="button"
        className="-mr-1 rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
        onClick={onClose}
        aria-label="Fermer le message"
      >
        <X size={16} />
      </button>
    </div>
  );
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const prefs = useRef<ToastPrefs>({ events: {}, duration: 5 });
  const [duration, setDuration] = useState(5);
  const seq = useRef(0);

  const close = useCallback((id: number) => setToasts((all) => all.filter((t) => t.id !== id)), []);
  const push = useCallback((kind: ToastKind, message: string, options?: ToastOptions) => {
    const event = options?.event ?? (kind === "error" ? "echec" : undefined);
    // Un échec est toujours signalé ; les autres familles suivent les préférences de l'utilisateur
    if (event && event !== "echec" && prefs.current.events[event] === false) return;
    const id = ++seq.current;
    setToasts((all) => [...all.slice(-3), { id, kind, message, detail: options?.detail }]);
  }, []);

  const api = useMemo<ToastApi>(
    () => ({
      success: (m, o) => push("success", m, o),
      error: (m, o) => push("error", m, o),
      warning: (m, o) => push("warning", m, o),
      info: (m, o) => push("info", m, o),
      setPrefs: (p) => {
        prefs.current = p;
        setDuration(p.duration);
      },
    }),
    [push],
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        className="pointer-events-none fixed bottom-4 right-4 z-[100] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2"
        aria-live="polite"
      >
        {toasts.map((t) => (
          <ToastItem key={t.id} t={t} duration={duration} onClose={() => close(t.id)} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}
