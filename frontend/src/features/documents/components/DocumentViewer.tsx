import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, Download, Eye, EyeOff } from "lucide-react";
import { api, downloadBlob } from "@/shared/api/client";
import type { Field } from "@/features/documents/types";

interface Props {
  id: string;
  filename: string;
  analyzing: boolean;
  fields: Field[];
  activeField: string | null;
}

export default function DocumentViewer({ id, filename, analyzing, fields, activeField }: Props) {
  const [pages, setPages] = useState<string[]>([]);
  const [page, setPage] = useState(1);
  const [error, setError] = useState(false);
  const [showZones, setShowZones] = useState(true);

  useEffect(() => {
    let cancelled = false;
    const urls: string[] = [];
    setPages([]);
    setPage(1);
    setError(false);
    (async () => {
      try {
        const { data } = await api.get<{ count: number }>(`/documents/${id}/pages`);
        for (let p = 1; p <= data.count; p++) {
          const r = await api.get(`/documents/${id}/preview/${p}`, { responseType: "blob" });
          if (cancelled) return;
          urls.push(URL.createObjectURL(r.data));
          setPages([...urls]);
        }
      } catch {
        if (!cancelled) setError(true);
      }
    })();
    return () => {
      cancelled = true;
      urls.forEach((u) => URL.revokeObjectURL(u));
    };
  }, [id]);

  const current = pages[page - 1];
  const boxes = fields.filter((f) => f.bbox && f.bbox.page === page);

  return (
    <div>
      <div className="sticky top-0 z-10 -mt-1 mb-2 flex flex-wrap items-center justify-between gap-2 bg-white py-1 text-xs">
        <div className="flex items-center gap-1">
          {pages.length > 1 && (
            <>
              <button
                className="btn-secondary !px-2 !py-1"
                disabled={page <= 1}
                onClick={() => setPage(page - 1)}
                aria-label="Page précédente"
              >
                <ChevronLeft size={14} />
              </button>
              <span className="px-1 text-slate-500">
                Page {page} / {pages.length}
              </span>
              <button
                className="btn-secondary !px-2 !py-1"
                disabled={page >= pages.length}
                onClick={() => setPage(page + 1)}
                aria-label="Page suivante"
              >
                <ChevronRight size={14} />
              </button>
            </>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button className="btn-secondary !px-2.5 !py-1 text-xs" onClick={() => setShowZones(!showZones)}>
            {showZones ? <EyeOff size={14} /> : <Eye size={14} />} Zones source
          </button>
          <button
            className="btn-secondary !px-2.5 !py-1 text-xs"
            onClick={() => downloadBlob(`/documents/${id}/file`, filename)}
          >
            <Download size={14} /> Original
          </button>
        </div>
      </div>

      {error && <p className="p-6 text-sm text-red-600">Impossible de charger l'aperçu du document.</p>}
      {!error && !current && <div className="shimmer h-[60vh] rounded-lg" />}

      {current && (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-slate-100">
          <div className="relative">
            <img key={page} src={current} alt={`Page ${page}`} className="animate-fade block h-auto w-full" />
            {!analyzing &&
              boxes.map((f) => {
                const b = f.bbox!;
                const active = f.name === activeField;
                if (!showZones && !active) return null;
                return (
                  <div
                    key={f.id}
                    title={f.name}
                    className={`bbox ${active ? "bbox-active" : ""}`}
                    style={{
                      left: `${b.x0 * 100}%`,
                      top: `${b.y0 * 100}%`,
                      width: `${(b.x1 - b.x0) * 100}%`,
                      height: `${(b.y1 - b.y0) * 100}%`,
                    }}
                  />
                );
              })}
            {analyzing && (
              <div className="scan-overlay">
                <div className="scan-line" />
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
