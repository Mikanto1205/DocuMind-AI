import { useEffect, useState } from "react";
import { ArrowRight, Loader2 } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import type { AuditEvent } from "@/features/settings/types";
import { exactDate, roleLabel } from "@/features/settings/components/auditFormat";
import { ResultBadge } from "@/features/settings/components/ResultBadge";

const ROLE_SOURCES = {
  historique: "rôle détenu à cette date (tracé dans le journal)",
  actuel: "rôle actuel, jamais modifié depuis",
  actuel_non_trace: "rôle actuel : celui de l'époque n'a pas été tracé",
};

function show(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "oui" : "non";
  return typeof v === "object" ? JSON.stringify(v) : String(v);
}

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[9.5rem_1fr] gap-3 border-b border-slate-100 py-1.5 last:border-0">
      <dt className="text-slate-600">{k}</dt>
      <dd className="min-w-0 break-words text-slate-900">{children}</dd>
    </div>
  );
}

/** Détail complet d'un événement du journal d'audit (lecture seule). */
export function AuditEventDialog({ id, onClose }: { id: number; onClose: () => void }) {
  const [e, setE] = useState<AuditEvent | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api
      .get<AuditEvent>(`/audit/events/${id}`)
      .then((r) => setE(r.data))
      .catch((x) => setError(errMsg(x)));
  }, [id]);

  return (
    <Dialog title={`Événement n°${id}`} onClose={onClose} width="max-w-2xl">
      {!e && !error && <Loader2 className="mx-auto animate-spin text-slate-500" aria-label="Chargement" />}
      {error && (
        <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      {e && (
        <div className="space-y-4 text-sm">
          <dl>
            <Row k="Date et heure">
              <time dateTime={e.ts}>{exactDate(e.ts)}</time>
            </Row>
            <Row k="Utilisateur">
              {e.user.kind === "compte_vise" ? `Compte visé : ${e.user.name} (auteur non identifié)` : e.user.name}
            </Row>
            <Row k="Rôle">
              {roleLabel(e.user)}
              {e.user.role_source && (
                <span className="block text-xs text-slate-600">{ROLE_SOURCES[e.user.role_source]}</span>
              )}
            </Row>
            <Row k="Action">
              <span className="font-medium">{e.action_label}</span>
              <span className="block text-xs text-slate-600">
                {e.category_label} · code <code>{e.action}</code>
              </span>
            </Row>
            <Row k="Description">{e.description}</Row>
            <Row k="Élément concerné">
              {e.entity.id ? (
                <>
                  {e.entity.label} {e.entity.name ? `« ${e.entity.name} »` : "(supprimé depuis)"}
                  <span className="block text-xs text-slate-600">identifiant n°{e.entity.id}</span>
                </>
              ) : (
                e.entity.label || "—"
              )}
            </Row>
            <Row k="Résultat">
              <ResultBadge row={e} />
            </Row>
            <Row k="Adresse IP">
              {e.ip ? (
                <>
                  <code className="text-xs">{e.ip}</code>
                  <span className="block text-xs text-slate-600">
                    Pseudonyme de l'adresse : l'adresse réelle n'est jamais conservée (RGPD). Il permet de rapprocher
                    les événements venant d'une même adresse.
                  </span>
                </>
              ) : (
                "Non enregistrée pour ce type d'événement"
              )}
            </Row>
          </dl>

          {e.changes.length > 0 && (
            <section>
              <h4 className="mb-1 font-semibold text-slate-900">Valeurs modifiées</h4>
              <div className="overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600">
                    <tr>
                      <th scope="col" className="px-3 py-1.5 font-semibold">
                        Champ
                      </th>
                      <th scope="col" className="px-3 py-1.5 font-semibold">
                        Avant
                      </th>
                      <th scope="col" className="w-px px-1 py-1.5">
                        <span className="sr-only">devient</span>
                      </th>
                      <th scope="col" className="px-3 py-1.5 font-semibold">
                        Après
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {e.changes.map((c, i) => (
                      <tr key={i} className="border-t border-slate-100">
                        <td className="px-3 py-1.5 font-medium text-slate-800">{c.field}</td>
                        <td className="px-3 py-1.5 text-slate-600" dir="auto">
                          {show(c.before)}
                        </td>
                        <td className="px-1 py-1.5 text-slate-400" aria-hidden>
                          <ArrowRight size={13} />
                        </td>
                        <td className="px-3 py-1.5 text-slate-900" dir="auto">
                          {show(c.after)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-1 text-xs text-slate-600">« — » : valeur antérieure non conservée dans le journal.</p>
            </section>
          )}

          <details className="text-xs text-slate-600">
            <summary className="cursor-pointer">Intégrité de l'entrée</summary>
            <p className="mt-1 break-all font-mono">Empreinte : {e.integrity.hash}</p>
            <p className="break-all font-mono">Précédente : {e.integrity.prev_hash}</p>
          </details>
        </div>
      )}
    </Dialog>
  );
}
