import { CheckCircle2 } from "lucide-react";

const LINES = ["w-11/12", "w-3/4", "w-5/6", "w-2/3"];
const CHIPS = [
  { label: "Fournisseur", position: "-left-10 top-16", delay: "0.2s" },
  { label: "N° de facture", position: "-right-14 top-32", delay: "0.5s" },
  { label: "Montant TTC", position: "-left-8 bottom-12", delay: "0.8s" },
];

/** Illustration décorative : un document balayé dont les informations sont extraites. */
export function DocumentScanArt() {
  return (
    <div className="relative mx-auto h-72 w-52" aria-hidden="true">
      <div className="absolute inset-0 -rotate-6 rounded-xl bg-white/15" />
      <div className="relative h-full overflow-hidden rounded-xl bg-white p-4 shadow-2xl">
        <div className="flex items-start justify-between">
          <span className="text-[11px] font-bold tracking-wider text-navy-800">FACTURE</span>
          <span className="h-5 w-5 rounded bg-blue-100" />
        </div>
        <div className="mt-4 space-y-2">
          {LINES.map((width) => (
            <div key={width} className={`h-1.5 rounded-full bg-slate-200 ${width}`} />
          ))}
        </div>
        <div className="mt-4 h-7 rounded border border-dashed border-blue-500 bg-blue-50" />
        <div className="mt-3 space-y-2">
          {LINES.slice(0, 2).map((width) => (
            <div key={width} className={`h-1.5 rounded-full bg-slate-200 ${width}`} />
          ))}
        </div>
        <div className="mt-4 flex items-center justify-between rounded border border-dashed border-blue-500 bg-blue-50 px-2 py-1.5">
          <span className="h-1.5 w-12 rounded-full bg-blue-300" />
          <span className="h-2 w-10 rounded-full bg-blue-600" />
        </div>
        <div className="scan-overlay">
          <div className="scan-line" />
        </div>
      </div>
      {CHIPS.map((chip) => (
        <div
          key={chip.label}
          className={`dm-enter absolute ${chip.position} flex items-center gap-1.5 whitespace-nowrap rounded-full bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-lg`}
          style={{ animationDelay: chip.delay }}
        >
          <CheckCircle2 size={14} className="text-emerald-500" />
          {chip.label}
        </div>
      ))}
    </div>
  );
}
