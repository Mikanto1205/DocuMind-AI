import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  CalendarCheck,
  FileText,
  GraduationCap,
  Info,
  ShieldCheck,
  Users,
  Wallet,
  type LucideIcon,
} from "lucide-react";
import { NumberedPager } from "@/shared/components/NumberedPager";
import type { HrOverview, HrRow } from "@/features/hr/types";
import { amount, day, humanMessage, LEVEL, VERDICT } from "@/features/hr/format";

type Key = "effectif" | "contrats" | "paie" | "presence" | "conformite" | "formation";
const PILLARS: [Key, LucideIcon, string, string, string][] = [
  ["effectif", Users, "text-blue-600 bg-blue-50", "Effectif et personnel", "Composition et suivi de l'effectif"],
  ["contrats", FileText, "text-emerald-600 bg-emerald-50", "Contrats de travail", "CDI, CDD, stages, périodes d'essai"],
  ["paie", Wallet, "text-amber-600 bg-amber-50", "Rémunérations et paie", "Salaires, primes, retenues, écarts"],
  [
    "presence",
    CalendarCheck,
    "text-violet-600 bg-violet-50",
    "Présences et congés",
    "Absences, retards, heures, congés",
  ],
  [
    "conformite",
    ShieldCheck,
    "text-cyan-600 bg-cyan-50",
    "Conformité et risques",
    "Risques classés et recommandations",
  ],
  [
    "formation",
    GraduationCap,
    "text-indigo-600 bg-indigo-50",
    "Formation et évaluation",
    "Formations, attestations, évaluations",
  ],
];
const PAGE = 4;

function usePaged<T>(items: T[]) {
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [items.length]);
  const visible = items.slice((page - 1) * PAGE, page * PAGE);
  const pager =
    items.length > PAGE ? (
      <div className="mt-3">
        <NumberedPager page={page} pageSize={PAGE} total={items.length} onPage={setPage} noun="éléments" />
      </div>
    ) : null;
  return { visible, pager };
}

function Empty({ children }: { children: ReactNode }) {
  return (
    <p className="flex items-start gap-2 rounded-lg bg-slate-50 p-4 text-sm text-slate-600">
      <Info size={16} className="mt-0.5 shrink-0 text-blue-600" aria-hidden />
      <span>{children}</span>
    </p>
  );
}

function Stat({ value, label }: { value: ReactNode; label: string }) {
  return (
    <div className="rounded-lg bg-slate-50 px-3 py-2">
      <p className="text-lg font-bold tabular-nums text-slate-900">{value}</p>
      <p className="text-xs text-slate-500">{label}</p>
    </div>
  );
}

function DocList({ rows, empty }: { rows: HrRow[]; empty: string }) {
  const { visible, pager } = usePaged(rows);
  if (!rows.length) return <Empty>{empty}</Empty>;
  return (
    <>
      <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
        {visible.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
            <span className="min-w-0">
              <span className="font-medium text-slate-800">{r.type}</span>
              <span className="text-slate-500">
                {" "}
                · {r.employee ?? "personne non identifiée"} · {day(r.date)}
              </span>
            </span>
            <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${VERDICT[r.verdict].tone}`}>
              {VERDICT[r.verdict].label}
            </span>
          </li>
        ))}
      </ul>
      {pager}
    </>
  );
}

function Staff({ data, search }: { data: HrOverview; search: string }) {
  const s = search.trim().toLowerCase();
  const staff = data.pillars.staff.filter(
    (p) => !s || [p.name, p.function, p.matricule].some((x) => x?.toLowerCase().includes(s)),
  );
  const { visible, pager } = usePaged(staff);
  return (
    <div className="space-y-3">
      <div className="grid gap-2 sm:grid-cols-4">
        <Stat value={data.pillars.staff.length} label="Employés identifiés" />
        <Stat value={data.pillars.staff.filter((p) => p.in_trial).length} label="En période d'essai" />
        <Stat value={data.pillars.candidates} label="Candidatures (CV, lettres)" />
        <Stat value={data.pillars.staff.filter((p) => !p.department).length} label="Sans service renseigné" />
      </div>
      {staff.length === 0 ? (
        <Empty>Aucun employé identifié{s ? " pour cette recherche" : ""}.</Empty>
      ) : (
        <table className="w-full table-fixed text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <th className="th !px-3 w-[26%]">Employé</th>
              <th className="th !px-3 w-[26%]">Fonction</th>
              <th className="th !px-3 w-[14%]">Service</th>
              <th className="th !px-3 w-[10%]">Contrat</th>
              <th className="th !px-3 w-[12%]">Entrée</th>
              <th className="th !px-3 w-[12%]">Essai</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {visible.map((p) => (
              <tr key={p.name}>
                <td className="td !px-3 !py-2">
                  <span className="block truncate font-medium text-slate-800">{p.name}</span>
                  {p.matricule && <span className="text-xs text-slate-500">Matricule {p.matricule}</span>}
                </td>
                <td className="td !px-3 !py-2">
                  <span className="block truncate">{p.function ?? "—"}</span>
                </td>
                <td className="td !px-3 !py-2 text-slate-500">{p.department ?? "Non renseigné"}</td>
                <td className="td !px-3 !py-2">{p.contract_type ?? "—"}</td>
                <td className="td !px-3 !py-2 whitespace-nowrap">{day(p.entry)}</td>
                <td className="td !px-3 !py-2">
                  {p.in_trial ? <span className="text-amber-700">En cours</span> : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {pager}
      <p className="text-xs text-slate-500">
        Les départs apparaîtront avec les documents de fin de contrat (démission, licenciement, certificat de travail).
      </p>
    </div>
  );
}

function Contracts({ data }: { data: HrOverview }) {
  const { visible, pager } = usePaged(data.pillars.contracts);
  if (!data.pillars.contracts.length) return <Empty>Aucun contrat de travail analysé.</Empty>;
  return (
    <div className="space-y-3">
      {visible.map((c) => (
        <div key={c.id} className="rounded-lg border border-slate-200 p-3 text-sm">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <p className="font-semibold text-slate-900">
              {c.type} {c.reference && <span className="font-normal text-slate-500">· {c.reference}</span>}
            </p>
            <span className={`rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${LEVEL[c.risk_level].tone}`}>
              Risque {LEVEL[c.risk_level].label.toLowerCase()}
            </span>
          </div>
          <dl className="mt-2 grid gap-x-4 gap-y-1 text-xs sm:grid-cols-3">
            <div>
              <dt className="text-slate-500">Employé</dt>
              <dd className="font-medium">{c.employee ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Employeur</dt>
              <dd className="font-medium">{c.employer ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Durée</dt>
              <dd className="font-medium">{c.duration ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Début</dt>
              <dd className="font-medium">{day(c.start)}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Fin</dt>
              <dd className="font-medium">{c.indefinite ? "Indéterminée" : day(c.end)}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Fin de période d'essai</dt>
              <dd className="font-medium">
                {day(c.trial_end)}
                {c.in_trial && " (en cours)"}
              </dd>
            </div>
          </dl>
          {c.essentials && (
            <p className="mt-2 text-xs text-slate-600">Informations essentielles : {c.essentials.detail}</p>
          )}
          <Link
            to="/analyses?pilier=contrats"
            className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
          >
            Voir l'analyse complète du contrat (clauses, risques, conformité)
            <ArrowRight size={12} aria-hidden />
          </Link>
        </div>
      ))}
      {pager}
    </div>
  );
}

function Payroll({ data }: { data: HrOverview }) {
  const slips = data.pillars.payslips;
  const checks = data.comparisons.filter((c) => c.kind === "salaire");
  if (!slips.length) return <Empty>Aucun bulletin de paie traité sur la période.</Empty>;
  return (
    <div className="space-y-3">
      {slips.map((p) => (
        <div key={p.id} className="rounded-lg border border-slate-200 p-3 text-sm">
          <p className="font-semibold text-slate-900">
            Bulletin {p.period ?? ""}{" "}
            <span className="font-normal text-slate-500">· {p.employee ?? "salarié non identifié"}</span>
          </p>
          {data.can_see_people ? (
            <dl className="mt-2 grid gap-2 text-xs sm:grid-cols-4">
              <div>
                <dt className="text-slate-500">Salaire de base</dt>
                <dd className="font-semibold">
                  {amount(p.base, p.currency)}
                  {p.prorata_days ? ` (${p.prorata_days} j)` : ""}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Brut</dt>
                <dd className="font-semibold">{amount(p.gross, p.currency)}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Retenues</dt>
                <dd className="font-semibold">{amount(p.deductions, p.currency)}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Net à payer</dt>
                <dd className="font-semibold">{amount(p.net, p.currency)}</dd>
              </div>
            </dl>
          ) : (
            <p className="mt-1 text-xs text-slate-500">Montants individuels masqués pour votre rôle.</p>
          )}
          {p.bonuses.length > 0 && (
            <p className="mt-1 text-xs text-slate-600">
              Primes et indemnités : {p.bonuses.map((b) => `${b.label} ${amount(b.amount, p.currency)}`).join(" · ")}
            </p>
          )}
        </div>
      ))}
      <p className="text-sm font-semibold text-slate-800">Comparaison contrat ↔ bulletin</p>
      {checks.length ? (
        checks.map((c, i) => (
          <p
            key={i}
            className={`rounded-lg px-3 py-2 text-xs ${c.status === "ecart" ? "bg-amber-50 text-amber-900" : "bg-emerald-50 text-emerald-900"}`}
          >
            <b>
              {c.status === "concorde" ? "Concordant" : c.status === "explique" ? "Écart expliqué" : "Écart à vérifier"}{" "}
              :
            </b>{" "}
            {c.explanation}
          </p>
        ))
      ) : (
        <Empty>Pas de contrat et de bulletin rapprochables pour un même employé.</Empty>
      )}
    </div>
  );
}

function Compliance({ data }: { data: HrOverview }) {
  const counts = { eleve: 0, modere: 0, faible: 0 };
  data.alerts.forEach((a) => (counts[a.level] += 1));
  const top = data.alerts.filter((a) => a.level !== "faible");
  const { visible, pager } = usePaged(top);
  return (
    <div className="space-y-3">
      <div className="grid gap-2 sm:grid-cols-3">
        {(["eleve", "modere", "faible"] as const).map((l) => (
          <Stat key={l} value={counts[l]} label={`Risque ${LEVEL[l].label.toLowerCase()}`} />
        ))}
      </div>
      {visible.map((a, i) => (
        <div key={i} className="rounded-lg border border-slate-200 p-3 text-sm">
          <div className="flex items-start justify-between gap-2">
            <p className="font-medium text-slate-800">{humanMessage(a.title)}</p>
            <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${LEVEL[a.level].tone}`}>
              {LEVEL[a.level].label}
            </span>
          </div>
          <p className="mt-1 text-xs text-blue-800">Recommandation : {a.recommendation}</p>
        </div>
      ))}
      {pager}
      {!top.length && <Empty>Aucun risque modéré ou élevé sur les documents RH.</Empty>}
      <p className="text-xs text-slate-500">
        Aucun document n'est déclaré obligatoire sans règle configurée : les pièces manquantes sont celles signalées par
        les contrôles.
      </p>
    </div>
  );
}

/** Les six piliers RH : chaque carte ouvre sa vue détaillée, sans quitter la page. */
export function HrPillars({ data, search }: { data: HrOverview; search: string }) {
  const [key, setKey] = useState<Key>("effectif");
  return (
    <section aria-label="Piliers d'analyse RH" className="fit:col-span-5 fit:flex fit:min-h-0 fit:flex-col">
      <h3 className="mb-2 text-lg font-semibold text-slate-900 fit:sr-only">Les 6 piliers d'analyse RH</h3>
      <div
        className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 fit:shrink-0 fit:gap-2 fit:2xl:grid-cols-3"
        role="tablist"
        aria-label="Piliers RH"
      >
        {PILLARS.map(([k, Icon, tone, title, sub]) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={key === k}
            aria-controls="rh-pilier-detail"
            onClick={() => setKey(k)}
            className={`card flex items-start gap-3 p-3 text-left transition fit:items-center fit:gap-2 fit:p-2 ${key === k ? "ring-2 ring-blue-600" : "hover:-translate-y-0.5"}`}
          >
            <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg fit:h-7 fit:w-7 ${tone}`}>
              <Icon size={18} aria-hidden />
            </span>
            <span className="min-w-0">
              <span className="block text-sm font-semibold text-slate-900">{title}</span>
              <span className="block text-xs text-slate-500 fit:sr-only">{sub}</span>
            </span>
          </button>
        ))}
      </div>
      <div
        id="rh-pilier-detail"
        role="tabpanel"
        tabIndex={0}
        className="card mt-3 p-4 fit:mt-2 fit:min-h-0 fit:flex-1 card-scroll"
      >
        {key === "effectif" && <Staff data={data} search={search} />}
        {key === "contrats" && <Contracts data={data} />}
        {key === "paie" && <Payroll data={data} />}
        {key === "presence" && (
          <div className="space-y-3">
            <DocList
              rows={data.pillars.attendance}
              empty="Aucun relevé de présence, de pointage, d'absence ni de congé traité. Les soldes de congés ne sont calculés que si le registre et les demandes sont disponibles."
            />
            {data.pillars.attendance.length > 0 && (
              <p className="text-xs text-slate-500">
                Soldes de congés non calculés : les registres complets sont nécessaires.
              </p>
            )}
          </div>
        )}
        {key === "conformite" && <Compliance data={data} />}
        {key === "formation" && (
          <DocList
            rows={data.pillars.training}
            empty="Aucun document de formation ou d'évaluation traité (plan, attestation, certificat, fiche d'évaluation). Les formations à renouveler apparaîtront ici dès qu'une date de validité sera lue."
          />
        )}
      </div>
    </section>
  );
}
