import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Lock } from "lucide-react";
import { useId, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, isPlanLimitError, type HistoryRange } from "../../lib/api";
import {
  HISTORY_MODE_LABELS,
  HISTORY_RANGES,
  areaPath,
  buildSeries,
  computeGeometry,
  formatChartDate,
  formatCompactMoney,
  isHistoryRangeLocked,
  linePath,
  nearestIndex,
  type ChartBox,
  type HistoryChartMode,
  type TierInfo,
} from "../../lib/portfolioChart";
import { formatMoney } from "../../lib/valuationView";

const BOX: ChartBox = { width: 640, height: 260, padLeft: 56, padRight: 12, padTop: 12, padBottom: 24 };

interface PortfolioHistoryChartProps {
  workspaceId: string;
  currency: string;
  /** USD -> display currency multiplier (history is stored in USD). */
  fxRate: number;
  billing?: TierInfo | null;
}

export function PortfolioHistoryChart({ workspaceId, currency, fxRate, billing }: PortfolioHistoryChartProps) {
  const titleId = useId();
  const svgRef = useRef<SVGSVGElement>(null);
  const [range, setRange] = useState<HistoryRange>("1M");
  const [mode, setMode] = useState<HistoryChartMode>("VALUE_VS_COST");
  const [hover, setHover] = useState<number | null>(null);

  const locked = isHistoryRangeLocked(range, billing);
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["portfolio-history", workspaceId, range],
    queryFn: () => api.getValuationHistory(range),
    enabled: !locked,
    retry: false,
    placeholderData: keepPreviousData,
  });

  const paywalled = locked || (isError && isPlanLimitError(error));
  const points = useMemo(() => (paywalled ? [] : (data?.points ?? [])), [paywalled, data]);
  const series = useMemo(() => buildSeries(points, mode, fxRate), [points, mode, fxRate]);
  const geo = useMemo(() => computeGeometry(points, series, BOX), [points, series]);
  const baselineY = BOX.height - BOX.padBottom;
  const hasMarketData = points.some((p) => p.total_market_value !== null);

  const onPointer = (clientX: number) => {
    const el = svgRef.current;
    if (!el || geo.xs.length === 0) return;
    const rect = el.getBoundingClientRect();
    const x = ((clientX - rect.left) / (rect.width || BOX.width)) * BOX.width;
    setHover(nearestIndex(geo.xs, x));
  };

  const hoverPoint = hover !== null ? points[hover] : null;
  const money = (v: number | null | undefined) =>
    v === null || v === undefined ? "—" : formatMoney(v, currency);

  return (
    <section
      aria-labelledby={titleId}
      className="p-5 rounded-2xl bg-slate-900 border border-slate-800"
      data-testid="portfolio-history"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h2 id={titleId} className="text-sm font-semibold text-slate-200">
          Portfolio History
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label="Chart view"
            className="flex rounded-xl bg-slate-950 border border-slate-800 p-0.5 text-xs font-semibold"
          >
            {(Object.keys(HISTORY_MODE_LABELS) as HistoryChartMode[]).map((m) => (
              <button
                key={m}
                type="button"
                aria-pressed={mode === m}
                onClick={() => {
                  setMode(m);
                  setHover(null);
                }}
                className={`px-2.5 py-1 rounded-[10px] transition cursor-pointer ${
                  mode === m ? "bg-amber-500 text-slate-950" : "text-slate-400 hover:text-slate-100"
                }`}
              >
                {HISTORY_MODE_LABELS[m]}
              </button>
            ))}
          </div>
          <div
            role="group"
            aria-label="Time range"
            className="flex rounded-xl bg-slate-950 border border-slate-800 p-0.5 text-xs font-semibold"
          >
            {HISTORY_RANGES.map((r) => {
              const rangeLocked = isHistoryRangeLocked(r, billing);
              return (
                <button
                  key={r}
                  type="button"
                  aria-pressed={range === r}
                  aria-label={rangeLocked ? `${r} (Plus required)` : r}
                  onClick={() => {
                    setRange(r);
                    setHover(null);
                  }}
                  className={`flex items-center gap-1 px-2.5 py-1 rounded-[10px] transition cursor-pointer ${
                    range === r ? "bg-amber-500 text-slate-950" : "text-slate-400 hover:text-slate-100"
                  }`}
                >
                  {r}
                  {rangeLocked && <Lock className="h-3 w-3" aria-hidden="true" />}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {paywalled ? (
        <div
          role="status"
          className="flex flex-col items-center gap-2 py-10 text-center text-sm text-slate-300"
          data-testid="history-paywall"
        >
          <Lock className="h-5 w-5 text-amber-400" aria-hidden="true" />
          <p>The {range} equity curve is part of the Plus plan.</p>
          <Link to="/settings?tab=billing" className="text-xs font-semibold text-amber-400 hover:text-amber-300">
            Upgrade to unlock full history
          </Link>
        </div>
      ) : isLoading && !data ? (
        <div className="h-64 rounded-xl bg-slate-950 animate-pulse" aria-label="Loading portfolio history" />
      ) : isError ? (
        <p className="py-10 text-center text-sm text-rose-300" role="alert">
          Unable to load portfolio history.
        </p>
      ) : points.length === 0 || !hasMarketData ? (
        <p className="py-10 text-center text-sm text-slate-400" data-testid="history-empty">
          History starts today. Come back tomorrow to see your equity curve take shape.
        </p>
      ) : (
        <>
          <div className="relative">
            <svg
              ref={svgRef}
              viewBox={`0 0 ${BOX.width} ${BOX.height}`}
              role="img"
              aria-label={`${HISTORY_MODE_LABELS[mode]} chart for ${range}`}
              className="w-full h-auto touch-none select-none"
              onMouseMove={(e) => onPointer(e.clientX)}
              onTouchMove={(e) => e.touches[0] && onPointer(e.touches[0].clientX)}
              onMouseLeave={() => setHover(null)}
            >
              {geo.yTicks.map((t) => (
                <g key={t}>
                  <line
                    x1={BOX.padLeft}
                    x2={BOX.width - BOX.padRight}
                    y1={geo.yFor(t)}
                    y2={geo.yFor(t)}
                    stroke="#1e293b"
                    strokeWidth="1"
                  />
                  <text x={BOX.padLeft - 6} y={geo.yFor(t) + 3} textAnchor="end" fontSize="10" fill="#64748b">
                    {formatCompactMoney(t, currency)}
                  </text>
                </g>
              ))}
              {series.map((s, i) =>
                s.area ? (
                  <path
                    key={s.key}
                    d={areaPath(geo.xs, s.values, i + 1 < series.length ? series[i + 1].values : null, geo.yFor, geo.yFor(0))}
                    fill={s.color}
                    fillOpacity={0.35}
                    stroke={s.color}
                    strokeWidth="1.5"
                  />
                ) : (
                  <path
                    key={s.key}
                    d={linePath(geo.xs, s.values, geo.yFor)}
                    fill="none"
                    stroke={s.color}
                    strokeWidth="2"
                    strokeDasharray={s.dashed ? "5 4" : undefined}
                    strokeLinejoin="round"
                  />
                )
              )}
              <text x={BOX.padLeft} y={BOX.height - 6} fontSize="10" fill="#64748b">
                {formatChartDate(points[0].date)}
              </text>
              <text x={BOX.width - BOX.padRight} y={BOX.height - 6} textAnchor="end" fontSize="10" fill="#64748b">
                {formatChartDate(points[points.length - 1].date)}
              </text>
              {hover !== null && hoverPoint && (
                <g pointerEvents="none">
                  <line
                    x1={geo.xs[hover]}
                    x2={geo.xs[hover]}
                    y1={BOX.padTop}
                    y2={baselineY}
                    stroke="#475569"
                    strokeDasharray="3 3"
                  />
                  {series.map((s) =>
                    s.values[hover] !== null ? (
                      <circle key={s.key} cx={geo.xs[hover]} cy={geo.yFor(s.values[hover] as number)} r="3.5" fill={s.color} />
                    ) : null
                  )}
                </g>
              )}
            </svg>
            {hoverPoint && hover !== null && (
              <div
                role="tooltip"
                data-testid="history-tooltip"
                className="absolute top-1 right-1 sm:right-3 rounded-xl bg-slate-950/95 border border-slate-700 px-3 py-2 text-xs shadow-lg pointer-events-none"
              >
                <div className="font-semibold text-slate-200 mb-1">
                  {formatChartDate(hoverPoint.date)}
                  {hoverPoint.is_baseline && <span className="ml-1 text-slate-500">(cost basis only)</span>}
                </div>
                {series.map((s) => (
                  <div key={s.key} className="flex items-center justify-between gap-4 font-mono">
                    <span className="flex items-center gap-1.5 text-slate-400">
                      <span className="inline-block h-2 w-2 rounded-full" style={{ background: s.color }} />
                      {s.label}
                    </span>
                    <span className="text-slate-100">{money(s.values[hover])}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
          <ul className="flex flex-wrap gap-x-4 gap-y-1 mt-3 text-xs text-slate-400" aria-label="Chart legend">
            {series.map((s) => (
              <li key={s.key} className="flex items-center gap-1.5">
                <span className="inline-block h-2 w-2 rounded-full" style={{ background: s.color }} />
                {s.label}
              </li>
            ))}
          </ul>
          {data?.has_baseline && (
            <p className="mt-2 text-[11px] text-slate-500" data-testid="baseline-note">
              Earlier cost-basis points are reconstructed from purchase dates, before vault tracking began
              {data.tracking_started ? ` on ${formatChartDate(data.tracking_started)}` : ""}.
            </p>
          )}
        </>
      )}
    </section>
  );
}
