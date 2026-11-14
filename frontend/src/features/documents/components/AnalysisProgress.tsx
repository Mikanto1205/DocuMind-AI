import { useEffect, useRef, useState } from "react";
import { BrainCircuit, CheckCircle2, Clock, Hourglass, ScanText, ShieldCheck, type LucideIcon } from "lucide-react";

interface Step {
  key: string;
  label: string;
  hint: string;
  icon: LucideIcon;
  from: number;
  to: number;
  tau: number;
}

// from/to : plage de la barre globale ; tau : durée (s) typique de l'étape, pour l'estimation.
const STEPS: Step[] = [
  { key: "queue", label: "File d'attente", hint: "Un document à la fois", icon: Hourglass, from: 0, to: 5, tau: 8 },
  { key: "ocr", label: "Lecture OCR", hint: "PDF natif ou Tesseract", icon: ScanText, from: 5, to: 30, tau: 8 },
  {
    key: "ia",
    label: "Analyse IA",
    hint: "Groq structure les champs",
    icon: BrainCircuit,
    from: 30,
    to: 85,
    tau: 8,
  },
  {
    key: "regles",
    label: "Contrôles métier",
    hint: "Règles, doublons, rapprochement",
    icon: ShieldCheck,
    from: 85,
    to: 98,
    tau: 4,
  },
  { key: "done", label: "Prêt à valider", hint: "Relecture humaine", icon: CheckCircle2, from: 100, to: 100, tau: 1 },
];

const fmt = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

export default function AnalysisProgress({ status, stage }: { status: string; stage: string | null }) {
  const [total, setTotal] = useState(0);
  const [inStage, setInStage] = useState(0);
  const last = useRef<string>("");

  const current =
    status === "uploaded"
      ? 0
      : Math.max(
          1,
          STEPS.findIndex((s) => s.key === stage),
        );
  const id = `${status}:${stage}`;

  useEffect(() => {
    const t = setInterval(() => {
      setTotal((s) => s + 1);
      setInStage((s) => s + 1);
    }, 1000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    if (last.current !== id) {
      last.current = id;
      setInStage(0);
    }
  }, [id]);

  const step = STEPS[current];
  // approche exponentielle de la fin de la plage : jamais 100 % tant que l'étape n'est pas réellement finie
  const percent =
    step.key === "done"
      ? 100
      : Math.min(step.to - 0.5, step.from + (step.to - step.from) * (1 - Math.exp(-inStage / step.tau)));
  const slow = step.key === "ia" && inStage > 90;

  return (
    <section className="card dm-enter overflow-hidden" aria-live="polite" aria-label="Progression de l'analyse">
      <div className="bg-gradient-to-r from-blue-600 via-indigo-600 to-violet-600 px-5 py-4 text-white">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-blue-100">
              {status === "uploaded" ? "En attente de traitement" : "Analyse en cours"}
            </p>
            <p className="mt-0.5 text-lg font-semibold">{step.label}</p>
          </div>
          <div className="text-right">
            <p className="text-3xl font-bold tabular-nums leading-none">
              {Math.round(percent)}
              <span className="text-lg">%</span>
            </p>
            <p className="mt-1 flex items-center justify-end gap-1 text-xs text-blue-100 tabular-nums">
              <Clock size={12} />
              {fmt(total)} · estimation
            </p>
          </div>
        </div>
        <div
          className="dm-track mt-4 h-3"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(percent)}
          aria-label="Progression globale (estimation)"
        >
          <div className="dm-fill dm-stripes bg-white/90" style={{ width: `${percent}%` }} />
        </div>
      </div>

      <ol className="grid gap-4 p-5 sm:grid-cols-5">
        {STEPS.map((s, i) => {
          const state = i < current ? "done" : i === current ? "active" : "todo";
          const Icon = s.icon;
          return (
            <li key={s.key} className="min-w-0" aria-current={state === "active" ? "step" : undefined}>
              <div className="dm-track dm-track-light h-1.5">
                <div
                  className={`dm-fill ${state === "done" ? "dm-fill-done bg-emerald-500" : state === "active" ? "bg-gradient-to-r from-blue-500 to-violet-500" : ""}`}
                  style={{
                    width:
                      state === "done"
                        ? "100%"
                        : state === "active"
                          ? `${Math.max(8, ((percent - s.from) / Math.max(1, s.to - s.from)) * 100)}%`
                          : "0%",
                  }}
                />
              </div>
              <div className="mt-3 flex items-start gap-3">
                <div
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition-colors duration-500 ${
                    state === "done"
                      ? "bg-emerald-100 text-emerald-600"
                      : state === "active"
                        ? "dm-pulse bg-blue-600 text-white"
                        : "bg-slate-100 text-slate-400"
                  }`}
                >
                  {state === "done" ? <CheckCircle2 size={18} /> : <Icon size={18} />}
                </div>
                <div className="min-w-0">
                  <p className={`text-sm font-medium ${state === "todo" ? "text-slate-400" : "text-slate-900"}`}>
                    {s.label}
                  </p>
                  <p className="text-xs text-slate-400">{s.hint}</p>
                </div>
              </div>
            </li>
          );
        })}
      </ol>

      {step.key === "ia" && (
        <p className="dm-enter border-t border-slate-100 bg-slate-50 px-5 py-2 text-xs text-slate-500">
          {slow
            ? "L'analyse est plus longue que d'habitude : le quota de Groq est peut-être atteint. Vous pouvez quitter la page, le traitement continue."
            : "Le texte du document est analysé par Groq : comptez de quelques secondes à une minute selon le document."}
        </p>
      )}
    </section>
  );
}
