import { useState } from "react";
import { errMsg } from "@/shared/api/client";

export type Msg = { ok: boolean; text: string } | null;

export function useAct() {
  const [msg, setMsg] = useState<Msg>(null);
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    setMsg(null);
    try {
      await fn();
      setMsg({ ok: true, text: ok });
    } catch (e) {
      setMsg({ ok: false, text: errMsg(e) });
    }
  };
  return [msg, act] as const;
}
