import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { MoreHorizontal, type LucideIcon } from "lucide-react";

export interface MenuAction {
  label: string;
  icon: LucideIcon;
  onSelect: () => void;
  danger?: boolean;
}

/** Menu contextuel « ⋯ » : positionné sous le bouton (ou au-dessus s'il manque de place), fermé par Échap,
 * un clic extérieur ou le défilement. Rendu en portail pour ne pas être coupé par une liste qui défile. */
export function ActionMenu({ actions, label }: { actions: MenuAction[]; label: string }) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (!open || !button.current) return;
    const b = button.current.getBoundingClientRect();
    const height = menu.current?.offsetHeight ?? 220;
    const width = 208;
    const below = b.bottom + 4 + height < window.innerHeight;
    setPos({
      top: below ? b.bottom + 4 : Math.max(8, b.top - 4 - height),
      left: Math.min(window.innerWidth - width - 8, Math.max(8, b.right - width)),
    });
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const close = (e: Event) => {
      if (e.type === "keydown" && (e as KeyboardEvent).key !== "Escape") return;
      if (e.type === "scroll" && !(e.target instanceof Node && e.target.contains(button.current))) return;
      if (
        e.type === "mousedown" &&
        (menu.current?.contains(e.target as Node) || button.current?.contains(e.target as Node))
      )
        return;
      setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    window.addEventListener("scroll", close, true);
    window.addEventListener("resize", close);
    menu.current?.querySelector("button")?.focus();
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
      window.removeEventListener("scroll", close, true);
      window.removeEventListener("resize", close);
    };
  }, [open, pos]);

  return (
    <>
      <button
        ref={button}
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          setOpen(!open);
        }}
        className="rounded-md p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <MoreHorizontal size={16} />
      </button>
      {open &&
        createPortal(
          <div
            ref={menu}
            role="menu"
            className="fixed z-50 w-52 animate-fade rounded-xl border border-slate-200 bg-white p-1 shadow-lg"
            style={pos ? { top: pos.top, left: pos.left } : { visibility: "hidden" }}
          >
            {actions.map((a) => (
              <button
                key={a.label}
                type="button"
                role="menuitem"
                onClick={(e) => {
                  e.stopPropagation();
                  setOpen(false);
                  a.onSelect();
                }}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm transition ${
                  a.danger ? "text-red-600 hover:bg-red-50" : "text-slate-700 hover:bg-slate-50"
                } focus:bg-slate-100 focus:outline-none`}
              >
                <a.icon size={15} />
                {a.label}
              </button>
            ))}
          </div>,
          document.body,
        )}
    </>
  );
}
