import { useState, type FormEvent, type ReactNode } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Clock3,
  Download,
  FileCheck2,
  KeyRound,
  Layers,
  ListChecks,
  Loader2,
  RefreshCw,
  ShieldCheck,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { api, downloadBlob, errMsg } from "@/shared/api/client";
import { ConfirmDialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import { useAuth } from "@/features/auth/useAuth";
import type { InclusionProof, IntegrityOverview } from "@/features/quality/types";
import { EventJournal } from "@/features/quality/components/integrity/EventJournal";
import { SealHistory } from "@/features/quality/components/integrity/SealHistory";
import { fmtTs } from "@/features/quality/components/integrity/format";
import { Hash, InfoTip, StatusPill } from "@/features/quality/components/integrity/ui";

const HEALTH = {
  sain: { label: "Système sain", tone: "ok" as const, box: "border-emerald-200 bg-emerald-50", Icon: CheckCircle2 },
  avertissement: {
    label: "Avertissement",
    tone: "warn" as const,
    box: "border-amber-200 bg-amber-50",
    Icon: AlertTriangle,
  },
  erreur: { label: "Anomalie d'intégrité", tone: "error" as const, box: "border-red-300 bg-red-50", Icon: XCircle },
};

function Kpi({
  icon: Icon,
  tone,
  value,
  label,
  help,
}: {
  icon: LucideIcon;
  tone: string;
  value: number;
  label: string;
  help: ReactNode;
}) {
  return (
    <div className="card flex items-center gap-4 p-4">
      <span className={`rounded-xl p-3 ${tone}`} aria-hidden>
        <Icon size={22} />
      </span>
      <div className="min-w-0">
        <p className="text-2xl font-bold tabular-nums text-slate-900">{value.toLocaleString("fr-FR")}</p>
        <p className="flex items-center gap-1 text-sm text-slate-600">
          {label}
          <InfoTip label={label}>{help}</InfoTip>
        </p>
      </div>
    </div>
  );
}

type Feedback = { tone: "ok" | "error"; text: string } | null;

/** Tableau de bord d'audit et d'intégrité cryptographique : vérification réelle (scellés Ed25519 + Merkle +
 * chaîne de hachages), clés, actions de sécurité, preuve d'inclusion, lots et journal. */
export function IntegrityTab({ admin }: { admin: boolean }) {
  const { user } = useAuth();
  const journalAccess = user?.role === "admin" || user?.role === "auditeur";
  const [version, setVersion] = useState(0);
  const ov = useFetch<IntegrityOverview>("/integrity/overview", { v: version });
  const [busy, setBusy] = useState<"verify" | "seal" | "export" | null>(null);
  const [feedback, setFeedback] = useState<Feedback>(null);
  const [confirmSeal, setConfirmSeal] = useState(false);
  const [showKeys, setShowKeys] = useState(false);
  const [entry, setEntry] = useState("");
  const [proof, setProof] = useState<InclusionProof | null>(null);
  const [proofError, setProofError] = useState("");
  const [proofBusy, setProofBusy] = useState(false);
  const refresh = () => setVersion((v) => v + 1);

  const reverify = async () => {
    setBusy("verify");
    setFeedback(null);
    await ov.reload();
    setBusy(null);
    setFeedback({ tone: "ok", text: "Vérification terminée : résultat affiché en haut de page." });
  };
  const seal = async () => {
    setBusy("seal");
    try {
      const r = await api.post<{ id: number }>("/integrity/seal");
      setFeedback({ tone: "ok", text: `Journal scellé : lot n°${r.data.id}.` });
      refresh();
    } catch (e) {
      setFeedback({ tone: "error", text: errMsg(e) });
    } finally {
      setBusy(null);
    }
  };
  const exportSigned = async () => {
    setBusy("export");
    setFeedback(null);
    try {
      await downloadBlob("/integrity/export", "documind_audit_export.json");
      setFeedback({
        tone: "ok",
        text: "Export signé téléchargé. Vérification hors ligne : python tools/verify_audit_export.py documind_audit_export.json",
      });
      refresh();
    } catch (e) {
      setFeedback({ tone: "error", text: `Export impossible : ${errMsg(e)}` });
    } finally {
      setBusy(null);
    }
  };
  const generateProof = async (e: FormEvent) => {
    e.preventDefault();
    setProof(null);
    setProofError("");
    const n = Number(entry.trim());
    if (!/^\d+$/.test(entry.trim()) || n < 1) {
      setProofError("Numéro d'entrée invalide : saisissez un nombre entier positif (colonne « n° » du journal).");
      return;
    }
    setProofBusy(true);
    try {
      setProof((await api.get<InclusionProof>(`/integrity/proof/${n}`, { params: { auto_seal: false } })).data);
    } catch (x) {
      setProofError(errMsg(x));
    } finally {
      setProofBusy(false);
    }
  };

  if (ov.error && !ov.data)
    return (
      <p className="rounded-xl bg-red-50 p-4 text-sm text-red-700" role="alert">
        {ov.error}
      </p>
    );
  if (!ov.data) return <div className="shimmer h-96 rounded-xl" aria-label="Chargement" />;
  const d = ov.data;
  const h = HEALTH[d.health];
  const keys = d.keys;

  return (
    <div className="space-y-5">
      {/* ─── En-tête : santé du système ─── */}
      <header className={`flex flex-wrap items-center gap-4 rounded-xl border p-5 ${h.box}`} aria-live="polite">
        <span className="rounded-xl bg-white p-3 shadow-sm" aria-hidden>
          <h.Icon
            size={30}
            className={
              d.health === "sain" ? "text-emerald-600" : d.health === "erreur" ? "text-red-600" : "text-amber-600"
            }
          />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="flex flex-wrap items-center gap-2 text-xl font-bold text-slate-900">
            Audit & intégrité
            <StatusPill tone={h.tone}>{h.label}</StatusPill>
          </h2>
          <p className="text-sm text-slate-700">Journal d'audit et intégrité cryptographique de DocuMind AI</p>
          {[...d.problems, ...d.warnings].map((p) => (
            <p key={p} className={`mt-1 text-sm ${d.problems.includes(p) ? "text-red-800" : "text-amber-800"}`}>
              • {p}
            </p>
          ))}
        </div>
        <div className="flex items-center gap-2 rounded-lg bg-white/80 px-3 py-2 text-sm">
          <Clock3 size={16} className="text-blue-600" aria-hidden />
          <span>
            <span className="block text-xs text-slate-600">Dernière vérification</span>
            <span className="font-medium text-slate-900">{fmtTs(d.checked_at)}</span>
          </span>
        </div>
      </header>

      {/* ─── Indicateurs ─── */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-label="Indicateurs du journal">
        <Kpi
          icon={ListChecks}
          tone="bg-blue-50 text-blue-600"
          value={d.kpis.entries}
          label="Entrées au journal"
          help="Nombre d'événements enregistrés pour votre organisation (journal en ajout seul, chaîné par hachage)."
        />
        <Kpi
          icon={ShieldCheck}
          tone="bg-emerald-50 text-emerald-600"
          value={d.kpis.sealed}
          label="Événements scellés"
          help="Entrées couvertes par un lot signé : leur modification serait détectée par la racine de Merkle."
        />
        <Kpi
          icon={Clock3}
          tone={d.kpis.unsealed ? "bg-amber-50 text-amber-600" : "bg-slate-100 text-slate-600"}
          value={d.kpis.unsealed}
          label="En attente de scellement"
          help={`Entrées postérieures au dernier lot, protégées par la chaîne de hachages en attendant le scellement automatique (toutes les ${d.seal_interval_minutes} min).`}
        />
        <Kpi
          icon={Layers}
          tone="bg-indigo-50 text-indigo-600"
          value={d.kpis.seals}
          label="Lots de scellement"
          help="Nombre total de lots signés (communs à toutes les organisations de la plateforme)."
        />
      </section>

      <div className="grid gap-5 xl:grid-cols-2">
        {/* ─── Clé publique ─── */}
        <section className="card p-5" aria-labelledby="key-title">
          <h3 id="key-title" className="flex items-center gap-2 font-semibold text-slate-900">
            <KeyRound size={18} className="text-blue-600" aria-hidden />
            Clé publique de signature
            <InfoTip label="Clé publique">
              Clé Ed25519 qui vérifie la signature des lots. À transmettre à l'auditeur par un autre canal : elle seule
              permet de prouver qu'un export n'a pas été modifié. La clé privée n'est jamais affichée.
            </InfoTip>
          </h3>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <StatusPill tone="ok">Active</StatusPill>
            <span className="min-w-0 flex-1">
              <Hash value={keys.current.public_key} short={32} label="la clé publique" />
            </span>
          </div>
          <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
            <dt className="text-slate-600">En service depuis</dt>
            <dd>
              {keys.current.first_used
                ? `${fmtTs(keys.current.first_used)} (premier lot signé)`
                : "Aucun lot signé avec cette clé"}
            </dd>
            <dt className="text-slate-600">Dernière rotation</dt>
            <dd>{keys.rotated_at ? fmtTs(keys.rotated_at) : "Aucune rotation enregistrée"}</dd>
            <dt className="text-slate-600">Lots signés</dt>
            <dd>{keys.current.seals.toLocaleString("fr-FR")}</dd>
          </dl>
          {(keys.retired.length > 0 || keys.unknown.length > 0) && (
            <div className="mt-3 border-t border-slate-100 pt-3">
              <button
                type="button"
                onClick={() => setShowKeys(!showKeys)}
                aria-expanded={showKeys}
                className="inline-flex items-center gap-1 text-sm font-medium text-blue-700 hover:underline"
              >
                <ChevronDown size={15} className={`transition ${showKeys ? "rotate-180" : ""}`} aria-hidden />
                Historique des clés ({keys.retired.length + keys.unknown.length})
              </button>
              {showKeys && (
                <ul className="mt-2 space-y-2 text-sm">
                  {[...keys.retired, ...keys.unknown].map((k) => (
                    <li key={k.public_key} className="rounded-lg bg-slate-50 p-2.5">
                      <div className="flex flex-wrap items-center gap-2">
                        {keys.retired.includes(k) ? (
                          <StatusPill tone="neutral">Ancienne clé reconnue</StatusPill>
                        ) : (
                          <StatusPill tone="error">Clé non déclarée</StatusPill>
                        )}
                        <Hash value={k.public_key} short={24} label="l'ancienne clé" />
                      </div>
                      <p className="mt-1 text-xs text-slate-600">
                        {k.seals
                          ? `${k.seals} lot(s) signé(s), du ${fmtTs(k.first_used)} au ${fmtTs(k.last_used)}`
                          : "Aucun lot signé dans ce journal"}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </section>

        {/* ─── Actions de sécurité ─── */}
        <section className="card p-5" aria-labelledby="actions-title">
          <h3 id="actions-title" className="flex items-center gap-2 font-semibold text-slate-900">
            <ShieldCheck size={18} className="text-blue-600" aria-hidden />
            Actions de sécurité
          </h3>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" className="btn-secondary" onClick={reverify} disabled={!!busy}>
              {busy === "verify" ? (
                <Loader2 size={16} className="animate-spin" aria-hidden />
              ) : (
                <RefreshCw size={16} aria-hidden />
              )}
              Revérifier l'intégrité
            </button>
            {admin && (
              <button type="button" className="btn-secondary" onClick={() => setConfirmSeal(true)} disabled={!!busy}>
                {busy === "seal" ? (
                  <Loader2 size={16} className="animate-spin" aria-hidden />
                ) : (
                  <ShieldCheck size={16} aria-hidden />
                )}
                Sceller maintenant
              </button>
            )}
            <button type="button" className="btn-primary" onClick={exportSigned} disabled={!!busy}>
              {busy === "export" ? (
                <Loader2 size={16} className="animate-spin" aria-hidden />
              ) : (
                <Download size={16} aria-hidden />
              )}
              Exporter le journal signé
            </button>
          </div>
          {feedback && (
            <p
              role={feedback.tone === "error" ? "alert" : "status"}
              className={`mt-3 rounded-lg px-3 py-2 text-sm ${feedback.tone === "ok" ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-800"}`}
            >
              {feedback.text}
            </p>
          )}
          <div className="mt-4 border-t border-slate-100 pt-3">
            <p className="mb-2 text-sm font-medium text-slate-800">Dernier scellement</p>
            {d.last_seal ? (
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
                <dt className="text-slate-600">Date et heure</dt>
                <dd>{fmtTs(d.last_seal.created_at)}</dd>
                <dt className="text-slate-600">Lot</dt>
                <dd>
                  n°{d.last_seal.id} · jusqu'à l'entrée n°{d.last_seal.last_entry_id}
                </dd>
                <dt className="flex items-center gap-1 text-slate-600">
                  Racine de Merkle
                  <InfoTip label="Racine de Merkle">
                    Empreinte unique calculée à partir de toutes les entrées du journal : changer une seule entrée
                    change la racine. C'est elle que le lot signe.
                  </InfoTip>
                </dt>
                <dd className="min-w-0">
                  <Hash value={d.last_seal.merkle_root} short={24} label="la racine de Merkle" />
                </dd>
              </dl>
            ) : (
              <p className="text-sm text-slate-600">Aucun lot pour l'instant.</p>
            )}
          </div>
        </section>
      </div>

      {/* ─── Preuve d'inclusion ─── */}
      <section className="card p-5" aria-labelledby="proof-title">
        <h3 id="proof-title" className="flex items-center gap-2 font-semibold text-slate-900">
          <FileCheck2 size={18} className="text-blue-600" aria-hidden />
          Preuve d'inclusion d'une entrée
          <InfoTip label="Preuve d'inclusion">
            Chemin de hachages qui relie une entrée à la racine de Merkle signée d'un lot : il prouve que l'entrée fait
            partie du journal scellé, sans révéler les autres entrées.
          </InfoTip>
        </h3>
        <form onSubmit={generateProof} className="mt-3 flex flex-col gap-2 sm:flex-row" noValidate>
          <label className="flex-1">
            <span className="sr-only">Numéro d'entrée d'audit</span>
            <input
              className="input"
              inputMode="numeric"
              placeholder="N° d'entrée d'audit (ex. 1015)"
              value={entry}
              onChange={(e) => setEntry(e.target.value)}
              aria-describedby="proof-help"
            />
          </label>
          <button className="btn-primary shrink-0" disabled={!entry.trim() || proofBusy}>
            {proofBusy ? (
              <Loader2 size={16} className="animate-spin" aria-hidden />
            ) : (
              <FileCheck2 size={16} aria-hidden />
            )}
            Générer une preuve
          </button>
        </form>
        <p id="proof-help" className="mt-1 text-xs text-slate-600">
          Le numéro figure dans la colonne « Date et heure » du journal des événements.
        </p>
        {proofError && (
          <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900" role="alert">
            {proofError}
          </p>
        )}
        {proof && (
          <div
            className={`mt-3 rounded-xl border p-4 text-sm ${proof.verified && proof.signature_valid ? "border-emerald-200 bg-emerald-50/60" : "border-red-200 bg-red-50"}`}
            aria-live="polite"
          >
            <p className="flex flex-wrap items-center gap-2 font-semibold text-slate-900">
              {proof.verified && proof.signature_valid ? (
                <StatusPill tone="ok">Preuve valide</StatusPill>
              ) : (
                <StatusPill tone="error">Preuve invalide</StatusPill>
              )}
              Entrée n°{proof.entry.id} · {proof.entry.action}
            </p>
            <p className="mt-1 text-slate-700">
              {proof.verified && proof.signature_valid
                ? `L'entrée est incluse dans le lot n°${proof.seal.id} (${fmtTs(proof.seal.created_at)}) : son chemin de ${proof.path.length} hachage(s) aboutit à la racine signée.`
                : !proof.verified
                  ? "Le chemin de hachages n'aboutit pas à la racine du lot : l'entrée a été modifiée après scellement."
                  : "La signature du lot n'est pas vérifiable avec une clé reconnue."}
            </p>
            <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
              <dt className="text-slate-600">Feuille (position {proof.index})</dt>
              <dd className="min-w-0">
                <Hash value={proof.leaf} short={24} label="la feuille" />
              </dd>
              <dt className="text-slate-600">Racine du lot</dt>
              <dd className="min-w-0">
                <Hash value={proof.seal.merkle_root} short={24} label="la racine" />
              </dd>
              <dt className="text-slate-600">Signature valide</dt>
              <dd>{proof.signature_valid ? "Oui" : "Non"}</dd>
            </dl>
            <details className="mt-2">
              <summary className="cursor-pointer text-xs font-medium text-blue-700">
                Voir la preuve complète (JSON)
              </summary>
              <pre className="mt-2 max-h-64 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-emerald-300">
                {JSON.stringify(proof, null, 2)}
              </pre>
            </details>
          </div>
        )}
      </section>

      <SealHistory version={version} />
      <EventJournal canRead={journalAccess} version={version} />

      {confirmSeal && (
        <ConfirmDialog
          title="Sceller le journal maintenant ?"
          message={
            <p>
              Un nouveau lot signé couvrira toutes les entrées actuelles ({d.kpis.unsealed} en attente pour votre
              organisation). L'opération est enregistrée dans le journal d'audit.
            </p>
          }
          confirmLabel="Sceller"
          onConfirm={seal}
          onClose={() => setConfirmSeal(false)}
        />
      )}
    </div>
  );
}
