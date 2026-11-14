import type { Msg } from "@/features/quality/hooks/useAct";

export const Notice = ({ msg }: { msg: Msg }) =>
  msg ? (
    <p
      className={`animate-fade rounded-lg px-3 py-2 text-sm ${msg.ok ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}
    >
      {msg.text}
    </p>
  ) : null;
