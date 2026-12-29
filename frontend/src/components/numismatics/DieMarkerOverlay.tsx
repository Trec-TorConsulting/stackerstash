import { useMemo, useState } from "react";
import { Compass, ZoomIn } from "lucide-react";
import { findDieMarkerOverlay, type DieMarkerOverlayDef, type DieMarkerZone } from "../../lib/attribution";

interface DieMarkerOverlayProps {
  series?: string;
  title?: string;
  year?: string | number | null;
  mintMark?: string;
  catalogCode?: string;
  obverseImageUrl?: string | null;
  reverseImageUrl?: string | null;
  overlay?: DieMarkerOverlayDef;
}

function arcPath(cx: number, cy: number, r: number, startDeg: number, endDeg: number): string {
  const rad = (d: number) => (d * Math.PI) / 180;
  const x1 = cx + r * Math.cos(rad(startDeg));
  const y1 = cy + r * Math.sin(rad(startDeg));
  const x2 = cx + r * Math.cos(rad(endDeg));
  const y2 = cy + r * Math.sin(rad(endDeg));
  const largeArc = endDeg - startDeg > 180 ? 1 : 0;
  return `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r} ${r} 0 ${largeArc} 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
}

function renderZoneShape(zone: DieMarkerZone, idx: number) {
  if (zone.shape === "circle") {
    return (
      <circle
        key={idx}
        cx={zone.cx ?? 50}
        cy={zone.cy ?? 50}
        r={zone.r ?? 10}
        fill="rgba(245, 158, 11, 0.18)"
        stroke="#f59e0b"
        strokeWidth="2"
        strokeDasharray="3 2"
      />
    );
  }
  if (zone.shape === "rect") {
    return (
      <rect
        key={idx}
        x={zone.x ?? 30}
        y={zone.y ?? 30}
        width={zone.w ?? 20}
        height={zone.h ?? 15}
        rx="2"
        fill="rgba(245, 158, 11, 0.18)"
        stroke="#f59e0b"
        strokeWidth="2"
        strokeDasharray="3 2"
      />
    );
  }
  if (zone.shape === "arc") {
    return (
      <path
        key={idx}
        d={arcPath(zone.cx ?? 50, zone.cy ?? 50, zone.r ?? 36, zone.start_deg ?? 200, zone.end_deg ?? 340)}
        fill="none"
        stroke="#f59e0b"
        strokeWidth="5"
        strokeLinecap="round"
        strokeOpacity="0.85"
      />
    );
  }
  return (
    <polygon
      key={idx}
      points={zone.points || "40,40 60,40 50,60"}
      fill="rgba(245, 158, 11, 0.18)"
      stroke="#f59e0b"
      strokeWidth="2"
    />
  );
}

/**
 * Clean-room schematic SVG die-marker overlay with clock-face cues and zoom loupe
 * over the collector's own captured obverse/reverse photo (zero copyrighted photos).
 */
export function DieMarkerOverlay({
  series,
  title,
  year,
  mintMark,
  catalogCode,
  obverseImageUrl,
  reverseImageUrl,
  overlay: explicitOverlay,
}: DieMarkerOverlayProps) {
  const overlay = useMemo(
    () => explicitOverlay || findDieMarkerOverlay({ series, title, year, mintMark, catalogCode }),
    [explicitOverlay, series, title, year, mintMark, catalogCode]
  );

  const zones = overlay ? overlay.zones : [];
  const hasObverse = zones.some((z) => z.side === "OBVERSE");
  const hasReverse = zones.some((z) => z.side === "REVERSE");
  const [side, setSide] = useState<"OBVERSE" | "REVERSE">(hasObverse ? "OBVERSE" : "REVERSE");
  const [zoom, setZoom] = useState(2);

  if (!overlay) return null;

  const activeZones = zones.filter((z) => z.side === side);
  const photoUrl = side === "OBVERSE" ? obverseImageUrl : reverseImageUrl;

  return (
    <div
      className="rounded-xl border border-amber-500/30 bg-slate-950/80 p-3.5 space-y-3"
      data-testid="die-marker-overlay"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <Compass className="h-4 w-4 text-amber-400" />
          <span className="text-xs font-semibold text-amber-200">{overlay.title}</span>
          {overlay.catalog_code && (
            <span className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] font-mono text-slate-200">
              {overlay.catalog_code}
            </span>
          )}
        </div>
        {hasObverse && hasReverse && (
          <div className="flex rounded-lg bg-slate-900 p-0.5 border border-slate-800 text-[11px]">
            {(["OBVERSE", "REVERSE"] as const).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setSide(s)}
                className={`px-2 py-0.5 rounded-md font-medium transition ${
                  side === s ? "bg-amber-500 text-slate-950" : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {s === "OBVERSE" ? "Obverse" : "Reverse"}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className={`grid gap-3 ${photoUrl ? "grid-cols-1 sm:grid-cols-2" : "grid-cols-1 sm:grid-cols-[140px_1fr]"}`}>
        {/* Clean-room SVG schematic */}
        <div className="flex flex-col items-center justify-center rounded-lg bg-slate-900 border border-slate-800 p-2">
          <svg
            viewBox="0 0 100 100"
            className="w-28 h-28"
            role="img"
            aria-label={`${overlay.title} ${side.toLowerCase()} schematic diagram`}
          >
            <circle cx="50" cy="50" r="46" fill="#0f172a" stroke="#475569" strokeWidth="2" />
            <circle cx="50" cy="50" r="42" fill="none" stroke="#334155" strokeWidth="0.75" strokeDasharray="1.5 1.5" />
            <text x="50" y="12" textAnchor="middle" fill="#64748b" fontSize="5">
              12
            </text>
            <text x="90" y="52" textAnchor="middle" fill="#64748b" fontSize="5">
              3
            </text>
            <text x="50" y="93" textAnchor="middle" fill="#64748b" fontSize="5">
              6
            </text>
            <text x="10" y="52" textAnchor="middle" fill="#64748b" fontSize="5">
              9
            </text>
            {activeZones.map((zone, idx) => renderZoneShape(zone, idx))}
          </svg>
          <span className="text-[10px] text-slate-400 mt-1 uppercase tracking-wide">
            Schematic · {side}
          </span>
        </div>

        {/* Optional zoom loupe for user's own photo */}
        {photoUrl ? (
          <div className="rounded-lg bg-slate-900 border border-slate-800 p-2 space-y-2">
            <div className="flex items-center justify-between text-[11px] text-slate-300">
              <span className="inline-flex items-center gap-1">
                <ZoomIn className="h-3.5 w-3.5 text-amber-400" /> Loupe ({zoom.toFixed(1)}x)
              </span>
              <input
                type="range"
                min={1}
                max={4}
                step={0.5}
                value={zoom}
                aria-label="Loupe zoom level"
                onChange={(e) => setZoom(Number(e.target.value))}
                className="w-24 accent-amber-500"
              />
            </div>
            <div className="h-32 overflow-hidden rounded-md bg-slate-950 border border-slate-800 flex items-center justify-center">
              <img
                src={photoUrl}
                alt={`Captured ${side.toLowerCase()} loupe view`}
                className="h-full w-full object-contain transition-transform duration-150"
                style={{ transform: `scale(${zoom})` }}
              />
            </div>
          </div>
        ) : null}

        <ul className={`space-y-1.5 text-xs ${photoUrl ? "sm:col-span-2" : ""}`}>
          {activeZones.map((zone, idx) => (
            <li key={idx} className="rounded-md bg-slate-900/70 border border-slate-800/80 px-2.5 py-1.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-100">{zone.label}</span>
                <span className="text-[10px] font-mono text-amber-300">{zone.clock_face}</span>
              </div>
              <p className="text-[11px] text-slate-300 mt-0.5">{zone.cue}</p>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
