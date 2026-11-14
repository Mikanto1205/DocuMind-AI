import { useRef } from "react";
import {
  CheckCircle2,
  Clock,
  FileX,
  KeyRound,
  type LucideIcon,
  MapPinOff,
  ServerCrash,
  ShieldAlert,
  WifiOff,
  X,
  XCircle,
} from "lucide-react";
import type { DeliveryError } from "@/features/integrations/types";

const ICONS: Record<string, LucideIcon> = {
  connexion_refusee: WifiOff,
  injoignable: WifiOff,
  introuvable: MapPinOff,
  delai_depasse: Clock,
  authentification: KeyRound,
  acces_refuse: KeyRound,
  adresse_refusee: ShieldAlert,
  certificat: ShieldAlert,
  erreur_destinataire: ServerCrash,
  transmission_rejetee: FileX,
  donnees_refusees: FileX,
};

/** Résultat d'un envoi : statut court et explication simple ; détail technique pour les administrateurs. */
export function TransmissionResult({
  ok,
  erreur,
  technical,
}: {
  ok: boolean;
  erreur: DeliveryError | null;
  technical: string | null;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  if (ok) {
    return (
      <span className="inline-flex items-center gap-1.5 text-emerald-700">
        <CheckCircle2 size={15} className="shrink-0" /> Envoyé avec succès
      </span>
    );
  }
  const Icon = (erreur && ICONS[erreur.code]) || XCircle;
  return (
    <div className="flex items-start gap-1.5 text-red-700">
      <Icon size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
      <div className="min-w-0">
        <p className="text-sm font-medium">{erreur?.statut ?? "Échec de transmission"}</p>
        {erreur && (
          <p className="line-clamp-2 text-xs text-slate-600" title={erreur.message}>
            {erreur.message}
          </p>
        )}
        {technical && (
          <>
            <button
              type="button"
              className="mt-0.5 text-xs text-blue-600 hover:underline"
              onClick={() => dialog.current?.showModal()}
            >
              Détails de l'erreur
            </button>
            <dialog
              ref={dialog}
              className="m-auto w-[min(32rem,calc(100vw-2rem))] rounded-xl p-0 text-slate-800 shadow-xl backdrop:bg-slate-900/40"
              onClick={(e) => e.target === dialog.current && dialog.current?.close()}
            >
              <div className="space-y-3 p-5">
                <div className="flex items-start justify-between gap-3">
                  <h3 className="font-semibold">Détails de l'erreur</h3>
                  <button
                    type="button"
                    className="text-slate-400 hover:text-slate-600"
                    aria-label="Fermer"
                    onClick={() => dialog.current?.close()}
                  >
                    <X size={18} />
                  </button>
                </div>
                <p className="text-sm">
                  <span className="font-medium">{erreur?.statut}</span> — {erreur?.message}
                </p>
                <div>
                  <p className="mb-1 text-xs font-medium text-slate-500">Détail technique (administrateurs)</p>
                  <pre className="whitespace-pre-wrap break-all rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
                    {technical}
                  </pre>
                </div>
                <p className="text-xs text-slate-500">
                  Identifiants, mots de passe et jetons d'accès sont retirés de ce détail.
                </p>
              </div>
            </dialog>
          </>
        )}
      </div>
    </div>
  );
}
