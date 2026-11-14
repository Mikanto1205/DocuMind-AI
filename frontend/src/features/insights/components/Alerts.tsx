import { AlertTriangle } from "lucide-react";

export const Alerts = ({ items }: { items: string[] }) => (
  <>
    {items.map((a) => (
      <div
        key={a}
        className="animate-fade flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800"
      >
        <AlertTriangle size={18} className="mt-0.5 shrink-0" />
        {a}
      </div>
    ))}
  </>
);
