import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ExternalLink, Loader2, Pencil, Power, X } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { ConfirmDialog, Dialog } from "@/shared/components/Dialog";
import { typeLabel } from "@/shared/utils";
import type { AliasData, AliasDetail, AliasRule } from "@/features/quality/types";
import { fmtTs } from "@/features/quality/components/integrity/format";
import { AliasStatusPill } from "@/features/quality/components/harmonization/parts";
import { pct } from "@/features/quality/components/harmonization/format";

/** Refus d'une proposition : motif facultatif, conservé dans la traçabilité. */
export function RejectDialog({
  rule,
  onDone,
  onClose,
}: {
  rule: AliasRule;
  onDone: (message: string) => Promise<void>;
  onClose: () => void;
}) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post(`/quality/aliases/${rule.id}/reject`, { reason: reason.trim() || null });
      await onDone(`Proposition « ${rule.alias} → ${rule.canonical} » refusée : elle ne sera plus proposée.`);
    } catch (x) {
      setError(errMsg(x));
      setBusy(false);
    }
  };
  return (
    <Dialog title="Refuser la correspondance" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3 text-sm">
        <p className="text-slate-700">
          <code className="font-semibold">{rule.alias}</code> ne sera pas associé à{" "}
          <code className="font-semibold">{rule.canonical}</code>. La proposition ne sera plus présentée et ne sera
          jamais appliquée. Vous pourrez toujours créer une autre correspondance manuellement.
        </p>
        <label className="block">
          <span className="font-medium text-slate-700">Motif (facultatif)</span>
          <textarea
            className="input mt-1 min-h-20"
            maxLength={500}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Ex. : désigne le montant hors taxe, pas le TTC"
          />
        </label>
        {error && (
          <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-red-800">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2 border-t border-slate-100 pt-3">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Annuler
          </button>
          <button className="btn-danger" disabled={busy}>
            {busy ? <Loader2 size={16} className="animate-spin" aria-hidden /> : <X size={16} aria-hidden />}
            Refuser
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-3 border-b border-slate-100 py-1.5">
      <dt className="text-slate-600">{k}</dt>
      <dd className="text-right font-medium text-slate-900">{children}</dd>
    </div>
  );
}

/** Détails d'une correspondance : décision, portée, documents harmonisés, historique ; modification et
 * désactivation pour l'administrateur. Les documents déjà traités ne sont jamais modifiés. */
export function RuleDialog({
  id,
  admin,
  categories,
  onChanged,
  onClose,
}: {
  id: string;
  admin: boolean;
  categories: AliasData["categories"];
  onChanged: (message: string) => Promise<void>;
  onClose: () => void;
}) {
  const [d, setD] = useState<AliasDetail | null>(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [canonical, setCanonical] = useState("");
  const [confirmOff, setConfirmOff] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = () =>
    api
      .get<AliasDetail>(`/quality/aliases/${id}`)
      .then((r) => {
        setD(r.data);
        setCanonical(r.data.canonical);
      })
      .catch((x) => setError(errMsg(x)));
  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const patch = async (body: Record<string, unknown>, message: string) => {
    setBusy(true);
    setError("");
    try {
      await api.patch(`/quality/aliases/${id}`, body);
      await load();
      setEditing(false);
      await onChanged(message);
    } catch (x) {
      setError(errMsg(x));
    } finally {
      setBusy(false);
    }
  };

  if (confirmOff && d) {
    return (
      <ConfirmDialog
        title="Désactiver la règle"
        message={
          <>
            <code>{d.alias}</code> ne sera plus ramené à <code>{d.canonical}</code> lors des prochains traitements. Les{" "}
            {d.applied} champ(s) déjà harmonisés ne sont pas modifiés. La règle reste consultable et réactivable.
          </>
        }
        confirmLabel="Désactiver"
        onConfirm={async () => {
          await api.patch(`/quality/aliases/${id}`, { active: false });
          await onChanged(`Règle « ${d.alias} → ${d.canonical} » désactivée.`);
        }}
        onClose={onClose}
      />
    );
  }

  const editable = admin && d && (d.status === "validee" || d.status === "desactivee");
  return (
    <Dialog title="Détails de la correspondance" onClose={onClose} width="max-w-2xl">
      {!d && !error && <Loader2 className="mx-auto animate-spin text-slate-500" aria-label="Chargement" />}
      {error && (
        <p role="alert" className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      {d && (
        <div className="space-y-5 text-sm">
          <div className="flex flex-wrap items-center gap-3 rounded-xl bg-slate-50 p-3">
            <code className="text-base font-semibold text-slate-900">{d.alias}</code>
            <ArrowRight size={18} className="text-slate-500" aria-label="correspond à" />
            <code className="text-base font-semibold text-blue-800">{d.canonical}</code>
            <span className="ml-auto">
              <AliasStatusPill status={d.status} />
            </span>
          </div>

          {editing && (
            <form
              className="flex flex-col gap-2 rounded-xl border border-blue-200 p-3 sm:flex-row sm:items-end"
              onSubmit={(e) => {
                e.preventDefault();
                patch({ canonical }, `Règle « ${d.alias} » modifiée : désormais ramenée à « ${canonical} ».`);
              }}
            >
              <label className="flex-1">
                <span className="font-medium text-slate-700">Nouveau champ standard</span>
                <select className="input mt-1" value={canonical} onChange={(e) => setCanonical(e.target.value)}>
                  {categories.map((c) => (
                    <optgroup key={c.label} label={c.label}>
                      {c.fields.map((f) => (
                        <option key={f} value={f}>
                          {f}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </label>
              <div className="flex gap-2">
                <button type="button" className="btn-secondary" onClick={() => setEditing(false)}>
                  Annuler
                </button>
                <button className="btn-primary" disabled={busy || canonical === d.canonical}>
                  Enregistrer
                </button>
              </div>
              <p className="text-xs text-slate-600 sm:hidden">Les documents déjà traités ne sont pas modifiés.</p>
            </form>
          )}

          <dl className="grid gap-x-6 sm:grid-cols-2">
            <Row k="Origine">{d.source === "suggestion" ? "Proposition du système" : "Saisie manuelle"}</Row>
            <Row k="Créée le">{fmtTs(d.created_at)}</Row>
            {d.source === "suggestion" && <Row k="Confiance initiale">{pct(d.confidence)}</Row>}
            {d.source === "suggestion" && (
              <Row k="Détectée dans">
                {d.doc_type ? typeLabel(d.doc_type) : "—"} · {d.occurrences} occurrence{d.occurrences > 1 ? "s" : ""}
              </Row>
            )}
            <Row k={d.status === "refusee" ? "Refusée par" : "Décidée par"}>{d.decided_by ?? "—"}</Row>
            <Row k="Date de décision">{fmtTs(d.decided_at)}</Row>
            {d.updated_at && <Row k="Dernière modification">{fmtTs(d.updated_at)}</Row>}
            {d.note && <Row k="Motif / note">{d.note}</Row>}
          </dl>

          <section>
            <h4 className="font-semibold text-slate-900">Portée</h4>
            <p className="mt-1 text-slate-700">
              S'applique aux types de documents qui comportent <code>{d.canonical}</code> :{" "}
              {d.applies_to.map((t) => typeLabel(t)).join(", ") || "aucun"}. Ailleurs, le nom lu est conservé tel quel.
            </p>
            {d.samples.length > 0 && (
              <p className="mt-1 text-slate-600">
                Exemples de valeurs lues : {d.samples.map((s) => `« ${s} »`).join(", ")}
              </p>
            )}
          </section>

          <section>
            <h4 className="font-semibold text-slate-900">Utilisation</h4>
            <p className="mt-1 text-slate-700">
              {d.applied} champ(s) harmonisé(s) par cette règle. Valeur et nom d'origine sont conservés sur chaque
              document.
              {d.raw_documents > 0 &&
                ` ${d.raw_documents} document(s) traité(s) avant la règle gardent le nom « ${d.alias} » (non modifiés ; un retraitement les harmonise).`}
            </p>
            {d.documents.length > 0 && (
              <ul className="mt-2 divide-y divide-slate-100 rounded-xl border border-slate-200">
                {d.documents.map((doc) => (
                  <li key={doc.id} className="flex items-center justify-between gap-3 px-3 py-1.5">
                    <Link
                      to={`/documents/${doc.id}`}
                      className="inline-flex min-w-0 items-center gap-1 text-blue-700 hover:underline"
                    >
                      <span className="truncate">{doc.filename}</span>
                      <ExternalLink size={12} className="shrink-0" aria-hidden />
                    </Link>
                    <span className="shrink-0 text-xs text-slate-600">{typeLabel(doc.doc_type)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section>
            <h4 className="font-semibold text-slate-900">Historique</h4>
            {d.history.length === 0 ? (
              <p className="mt-1 text-slate-600">Aucune décision enregistrée (proposition en attente).</p>
            ) : (
              <ol className="mt-1 space-y-1">
                {d.history.map((h, i) => (
                  <li key={i} className="flex flex-wrap gap-x-2 text-slate-700">
                    <span className="font-medium">{h.label}</span>
                    <span className="text-slate-600">
                      par {h.user} · {fmtTs(h.at)}
                    </span>
                    {"avant" in h.details && h.details.apres != null && (
                      <span className="text-slate-600">
                        ({String(h.details.avant)} → {String(h.details.apres)})
                      </span>
                    )}
                  </li>
                ))}
              </ol>
            )}
          </section>

          {editable && !editing && (
            <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-4">
              {d.status === "validee" ? (
                <button type="button" className="btn-secondary text-red-700" onClick={() => setConfirmOff(true)}>
                  <Power size={16} aria-hidden />
                  Désactiver
                </button>
              ) : (
                <button
                  type="button"
                  className="btn-secondary"
                  disabled={busy}
                  onClick={() => patch({ active: true }, `Règle « ${d.alias} → ${d.canonical} » réactivée.`)}
                >
                  <Power size={16} aria-hidden />
                  Réactiver
                </button>
              )}
              <button type="button" className="btn-primary" onClick={() => setEditing(true)}>
                <Pencil size={16} aria-hidden />
                Modifier le champ standard
              </button>
            </div>
          )}
        </div>
      )}
    </Dialog>
  );
}
