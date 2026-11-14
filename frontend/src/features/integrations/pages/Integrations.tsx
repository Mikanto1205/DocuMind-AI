import { useMemo, useState } from "react";
import { Download } from "lucide-react";
import { useAuth } from "@/features/auth/useAuth";
import { useFetch } from "@/shared/hooks/useFetch";
import { downloadBlob, errMsg } from "@/shared/api/client";
import type { DocumentItem } from "@/features/documents/types";
import type { Integration } from "@/features/integrations/types";
import { STATUS_LABELS } from "@/shared/utils";
import { DeliveryHistory } from "@/features/integrations/components/DeliveryHistory";
import { IntegrationCard } from "@/features/integrations/components/IntegrationCard";

export default function Integrations() {
  const { user } = useAuth();
  // Seuls les documents validés ou déjà intégrés peuvent partir vers un système cible
  const { data: validated, reload: reloadValidated } = useFetch<DocumentItem[]>("/documents", {
    status: "valide",
    limit: 500,
  });
  const { data: integrated, reload: reloadIntegrated } = useFetch<DocumentItem[]>("/documents", {
    status: "integre",
    limit: 500,
  });
  // Un même fichier importé plusieurs fois (même nom, même taille) n'apparaît qu'une fois : on garde la version
  // la plus récente, qui porte les dernières corrections. Deux fichiers différents de même nom restent tous les
  // deux, distingués par leur date d'import.
  const docs = useMemo(() => {
    if (!validated || !integrated) return null;
    const seen = new Set<string>();
    const unique = [...validated, ...integrated]
      .sort((a, b) => b.created_at.localeCompare(a.created_at))
      .filter((d) => {
        const key = `${d.filename}|${d.size_bytes}`;
        if (seen.has(key)) return false;
        seen.add(key);
        return true;
      });
    const names = new Map<string, number>();
    unique.forEach((d) => names.set(d.filename, (names.get(d.filename) ?? 0) + 1));
    return unique.map((d) => ({ ...d, homonym: (names.get(d.filename) ?? 0) > 1 }));
  }, [validated, integrated]);
  const { data: integs, reload: reloadIntegs } = useFetch<Integration[]>("/integrations");
  const [sel, setSel] = useState<string | null>(null);
  const [err, setErr] = useState("");
  const [sent, setSent] = useState(0); // incrémenté après un envoi ou une configuration : rafraîchit l'historique
  const canExport = user?.role === "superviseur" || user?.role === "admin" || user?.role === "auditeur";
  const onIntegrationChange = () => {
    reloadIntegs();
    reloadValidated(); // un document envoyé passe de « Validé » à « Intégré »
    reloadIntegrated();
    setSent((n) => n + 1);
  };

  const payload = useFetch<Record<string, unknown>>(sel ? `/documents/${sel}/json` : null);
  const current = docs?.find((d) => d.id === sel);
  const sendable = !!current;

  const exportAll = async (format: "csv" | "xlsx" | "json") => {
    try {
      await downloadBlob("/export", `documind_export.${format}`, { format });
    } catch (e) {
      setErr(errMsg(e));
    }
  };

  return (
    <div className="space-y-5">
      <div className="page-hero">
        <h1 className="relative z-10 text-2xl font-bold">Données structurées & intégrations</h1>
        <p className="relative z-10 mt-1 text-sm text-blue-100">
          Données prêtes à être intégrées à vos systèmes (ERP, comptabilité, CRM).
        </p>
      </div>
      {err && <p className="text-sm text-red-600">{err}</p>}

      {/* Deux colonnes : consultation à gauche, cartes fonctionnelles à droite. L'aperçu JSON prend la hauteur
          de la colonne de droite (minimum lisible) et défile à l'intérieur : les deux colonnes finissent alignées */}
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="card flex min-w-0 flex-col p-4 lg:col-span-3">
          <label htmlFor="doc-select" className="text-sm font-medium text-slate-700">
            Document à envoyer (validés et déjà intégrés)
          </label>
          <select
            id="doc-select"
            className="input mt-1"
            value={sel ?? ""}
            onChange={(e) => setSel(e.target.value || null)}
          >
            <option value="">Choisissez un document…</option>
            {docs?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.filename}
                {d.homonym &&
                  ` · importé le ${new Date(d.created_at).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" })}`}{" "}
                ({STATUS_LABELS[d.status]})
              </option>
            ))}
          </select>
          <h3 className="mb-2 mt-4 text-sm font-medium text-slate-700">Données intégrées</h3>
          <pre className="max-h-[28rem] overflow-auto rounded-lg bg-slate-900 p-4 text-xs text-emerald-300 lg:max-h-none lg:min-h-[18rem] lg:grow lg:basis-0">
            {sel
              ? payload.data
                ? JSON.stringify(payload.data, null, 2)
                : "Chargement…"
              : docs?.length === 0
                ? "Aucun document validé."
                : "Choisissez un document pour voir ses données."}
          </pre>
          <p className="mt-2 text-xs text-slate-400">
            Aperçu au format standard. L'envoi vers un système applique son mapping enregistré.
          </p>
        </div>

        <div className="space-y-4 lg:col-span-2">
          {/* 1. État du document */}
          <div className="card p-4">
            <h3 className="mb-2 font-semibold text-slate-900">État du document</h3>
            {current ? (
              <p className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
                ✔ <bdi>{current.filename}</bdi> est prêt pour l'intégration
              </p>
            ) : docs?.length === 0 ? (
              <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-700">
                Aucun document à envoyer : validez d'abord un document dans la page « Validation ».
              </p>
            ) : (
              <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-500">
                Aucun document sélectionné : choisissez-en un dans la liste.
              </p>
            )}
          </div>

          {/* 2. Systèmes cibles */}
          <div className="card space-y-3 p-4">
            <h3 className="font-semibold text-slate-900">Systèmes cibles</h3>
            {integs?.map((i) => (
              <IntegrationCard
                key={i.id}
                integ={i}
                docId={sel}
                sendable={sendable}
                canSend={user?.role === "superviseur" || user?.role === "admin"}
                canConfig={user?.role === "admin"}
                onChange={onIntegrationChange}
              />
            ))}
            <p className="text-xs text-slate-400">
              L'envoi externe nécessite une intégration réellement configurée (URL de l'ERP/CRM ou webhook).
            </p>
          </div>

          {/* 3. Export */}
          {canExport && (
            <div className="card p-4">
              <h3 className="mb-3 font-semibold text-slate-900">Exporter les documents validés</h3>
              <div className="grid grid-cols-3 gap-2">
                {(["csv", "xlsx", "json"] as const).map((f) => (
                  <button key={f} className="btn-secondary" onClick={() => exportAll(f)}>
                    <Download size={15} />
                    {f.toUpperCase()}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {canExport && <DeliveryHistory refreshKey={sent} />}
    </div>
  );
}
