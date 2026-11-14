import { useEffect, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";

export interface TabItem {
  key: string;
  label: string;
  count?: number;
}

const tabClass = (on: boolean) =>
  `whitespace-nowrap border-b-2 px-3 py-3 text-sm font-medium transition-colors ${
    on ? "border-blue-600 text-blue-600" : "border-transparent text-slate-500 hover:text-slate-800"
  }`;

const withCount = (t: TabItem) => (t.count ? `${t.label} (${t.count})` : t.label);

/** Onglets sans défilement horizontal : les principaux restent visibles, les secondaires sont dans « Plus ». */
export function DocumentTabs({
  primary,
  secondary,
  active,
  onChange,
}: {
  primary: TabItem[];
  secondary: TabItem[];
  active: string;
  onChange: (key: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const menu = useRef<HTMLDivElement>(null);
  const current = secondary.find((t) => t.key === active);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !menu.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  return (
    <div className="flex shrink-0 flex-wrap items-end gap-x-1 border-b border-slate-200 px-3" role="tablist">
      {primary.map((t) => (
        <button
          key={t.key}
          role="tab"
          aria-selected={active === t.key}
          onClick={() => onChange(t.key)}
          className={tabClass(active === t.key)}
        >
          {withCount(t)}
        </button>
      ))}
      <div ref={menu} className="relative">
        <button
          type="button"
          aria-haspopup="menu"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className={`${tabClass(!!current)} inline-flex items-center gap-1`}
        >
          {current ? withCount(current) : "Plus"}
          <ChevronDown size={14} className={`transition-transform ${open ? "rotate-180" : ""}`} />
        </button>
        {open && (
          <div
            role="menu"
            className="absolute right-0 z-30 mt-1 min-w-44 rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
          >
            {secondary.map((t) => (
              <button
                key={t.key}
                role="menuitem"
                onClick={() => {
                  onChange(t.key);
                  setOpen(false);
                }}
                className={`block w-full px-4 py-2 text-left text-sm hover:bg-slate-50 ${
                  active === t.key ? "font-medium text-blue-600" : "text-slate-700"
                }`}
              >
                {withCount(t)}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
