import { Check, CheckCircle2, RefreshCw } from "lucide-react";
import type { LearningLoop } from "@/features/insights/types";

type StepState = "done" | "active" | "pending";

interface Step {
  label: string;
  detail: string;
  state: StepState;
  /** Couleur de la coche d'une étape terminée : bleu pour la collecte, vert pour les résultats. */
  tone?: "blue" | "green";
}

const RADIUS = 70;
const STROKE = 14;
const SIZE = 2 * (RADIUS + STROKE / 2);
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

/** Pastille de la timeline : coche (terminée), point bleu (étape en cours), point gris (en attente). */
function StepDot({ state, tone = "green" }: { state: StepState; tone?: Step["tone"] }) {
  if (state === "done") {
    return (
      <span
        className={`flex h-6 w-6 items-center justify-center rounded-full text-white ring-4 ring-white ${
          tone === "blue" ? "bg-blue-600" : "bg-emerald-500"
        }`}
      >
        <Check size={14} strokeWidth={3} />
      </span>
    );
  }
  if (state === "active") {
    return <span className="h-5 w-5 rounded-full bg-blue-600 ring-4 ring-blue-100" />;
  }
  return <span className="h-4 w-4 rounded-full bg-slate-200 ring-4 ring-white" />;
}

/** Boucle d'apprentissage : progression vers la prochaine évaluation et état des quatre étapes. */
export function LoopCard({ loop }: { loop: LearningLoop }) {
  const r = loop.last_run;

  // Calculs inchangés : documents corrigés en attente, déclenchement, résultat du dernier run
  const pending = Math.min(loop.corrections_pending, loop.trigger);
  const remaining = loop.trigger - pending;
  const progressPct = loop.trigger > 0 ? Math.min(100, (100 * pending) / loop.trigger) : 0;
  const isTriggered = pending >= loop.trigger;
  const hasRun = r !== null && r !== undefined;
  const isSuccess = r?.verdict === "ok" || r?.verdict === "reference";
  const capitalized = hasRun && isSuccess;
  const integrated = Boolean(loop.promoted_at);

  const offset = CIRCUMFERENCE - (progressPct / 100) * CIRCUMFERENCE;

  const steps: Step[] = [
    {
      label: "Corrections collectées",
      detail: `${pending} document${pending > 1 ? "s" : ""}`,
      state: "done",
      tone: "blue",
    },
    {
      label: "Évaluation en attente",
      detail: isTriggered ? "Prête à être lancée" : `Encore ${remaining} correction${remaining > 1 ? "s" : ""}`,
      state: "active",
    },
    {
      label: "Capitalisation des connaissances",
      detail: capitalized ? "Terminée" : "En attente",
      state: capitalized ? "done" : "pending",
    },
    {
      label: "Intégration au système",
      detail: integrated ? "Terminée" : "En attente",
      state: integrated ? "done" : "pending",
    },
  ];

  return (
    <div className="flex h-full flex-col rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      {/* En-tête : titre et état de la boucle */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <h3 className="flex items-center gap-2.5 text-lg font-semibold text-slate-900">
          <RefreshCw size={20} className="text-blue-600" />
          Boucle d'apprentissage
        </h3>

        {loop.enabled ? (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-700 ring-1 ring-emerald-200">
            <CheckCircle2 size={14} className="text-emerald-600" />
            {isTriggered
              ? "Active · Prochaine évaluation : prête"
              : `Active · Prochaine évaluation : dans ${remaining} correction${remaining > 1 ? "s" : ""}`}
          </span>
        ) : (
          <span className="rounded-full bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-600">Désactivée</span>
        )}
      </div>

      {!loop.enabled ? (
        <p className="py-4 text-center text-sm text-slate-500">
          Le système d'apprentissage est actuellement désactivé.
        </p>
      ) : (
        <div className="grid flex-1 grid-cols-1 items-center gap-6 md:grid-cols-[auto_1fr] md:gap-0">
          {/* Partie gauche : anneau de progression */}
          <div className="flex justify-center md:border-r md:border-slate-200 md:pl-2 md:pr-10">
            <div
              className="relative flex items-center justify-center"
              style={{ width: SIZE, height: SIZE }}
              role="img"
              aria-label={`${pending} document(s) sur ${loop.trigger} avant la prochaine évaluation`}
            >
              <svg width={SIZE} height={SIZE} className="-rotate-90">
                <circle
                  cx={SIZE / 2}
                  cy={SIZE / 2}
                  r={RADIUS}
                  stroke="#dbeafe"
                  strokeWidth={STROKE}
                  fill="transparent"
                />
                <circle
                  cx={SIZE / 2}
                  cy={SIZE / 2}
                  r={RADIUS}
                  stroke="#2563eb"
                  strokeWidth={STROKE}
                  fill="transparent"
                  strokeDasharray={CIRCUMFERENCE}
                  strokeDashoffset={offset}
                  strokeLinecap={pending > 0 ? "round" : "butt"}
                  className="transition-all duration-1000 ease-out"
                />
              </svg>
              <div className="absolute text-center">
                <p className="text-3xl font-bold tabular-nums text-slate-900">
                  {pending}/{loop.trigger}
                </p>
                <p className="text-sm text-slate-600">documents</p>
              </div>
            </div>
          </div>

          {/* Partie droite : timeline verticale des étapes */}
          <ol className="relative md:pl-10">
            {/* Ligne reliant les pastilles */}
            <span aria-hidden className="absolute bottom-6 left-3 top-6 w-px bg-slate-200 md:left-[3.25rem]" />
            {steps.map((s, i) => (
              <li
                key={s.label}
                className={`relative flex items-center gap-4 py-3 ${
                  i < steps.length - 1 ? "border-b border-slate-100" : ""
                }`}
              >
                <span className="flex w-6 shrink-0 justify-center">
                  <StepDot state={s.state} tone={s.tone} />
                </span>
                <span
                  className={`min-w-0 flex-1 text-sm ${
                    s.state === "active"
                      ? "font-semibold text-slate-900"
                      : s.state === "done"
                        ? "font-medium text-slate-800"
                        : "font-medium text-slate-500"
                  }`}
                >
                  {s.label}
                </span>
                <span
                  className={`shrink-0 text-right text-sm ${
                    s.state === "active"
                      ? "font-medium text-blue-600"
                      : s.state === "done" && s.tone !== "blue"
                        ? "font-medium text-emerald-600"
                        : "text-slate-500"
                  }`}
                >
                  {s.detail}
                </span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
