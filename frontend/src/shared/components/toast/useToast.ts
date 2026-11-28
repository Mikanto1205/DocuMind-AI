import { useContext } from "react";
import { ToastContext, type ToastApi } from "@/shared/components/toast/toastContext";

/** Toasts de confirmation : toast.success("Mapping enregistré avec succès.", { event: "enregistrement" }). */
export function useToast(): ToastApi {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast doit être utilisé sous <ToastProvider>");
  return ctx;
}
