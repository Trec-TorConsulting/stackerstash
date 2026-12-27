import { useMemo, useState } from "react";
import { Check, Eye, EyeOff, Layers, X } from "lucide-react";
import {
  PHOTOGRADE_LICENSE,
  PHOTOGRADE_MILESTONES,
  PHOTOGRADE_SERIES,
  findPhotogradeSeries,
  type PhotogradeHighPoint,
  type PhotogradeSeriesPlate,
} from "../../data/photogradePlates";
import { Modal } from "../Modal";

interface PhotogradeComparisonModalProps {
  open: boolean;
  onClose: () => void;
  title: string;
  series?: string;
  obversePhotoUrl?: string | null;
  reversePhotoUrl?: string | null;
  initialGrade?: string;
  onSavePhotograde?: (gradeCode: string) => Promise<void>;
  isSaving?: boolean;
}

function WearProgressionPlate({
  plate,
  side,
  wearLevel,
  showOverlays,
  milestoneCode,
}: {
  plate: PhotogradeSeriesPlate;
  side: "obverse" | "reverse";
  wearLevel: number;
  showOverlays: boolean;
  milestoneCode: string;
}) {
  const highPoints: PhotogradeHighPoint[] =
    side === "obverse" ? plate.obverse_high_points : plate.reverse_high_points;
  const detailOpacity = Math.max(0.12, 1 - wearLevel * 0.9);
  const rimWidth = 3.5 - wearLevel * 1.4;
  const wearTintOpacity = Math.min(0.55, wearLevel * 0.58);

  return (
    <svg
      viewBox="0 0 100 100"
      className="w-full max-w-[220px] aspect-square mx-auto select-none"
      role="img"
      aria-label={`${plate.name} ${side} ${milestoneCode} wear plate`}
    >
      <defs>
        <radialGradient id={`coin-bg-${plate.series_id}-${side}`} cx="38%" cy="32%" r="68%">
          <stop offset="0%" stopColor="#f8fafc" stopOpacity={Math.max(0.1, 0.35 - wearLevel * 0.25)} />
          <stop offset="65%" stopColor={plate.metal_tone} stopOpacity="0.92" />
          <stop offset="100%" stopColor="#334155" stopOpacity="0.95" />
        </radialGradient>
      </defs>
      <circle
        cx="50"
        cy="50"
        r="46"
        fill={`url(#coin-bg-${plate.series_id}-${side})`}
        stroke="#e2e8f0"
        strokeWidth={rimWidth}
      />
      <circle
        cx="50"
        cy="50"
        r="40"
        fill="none"
        stroke="#1e293b"
        strokeWidth="0.8"
        strokeDasharray="2 2"
        opacity={detailOpacity}
      />
      {/* Clean-room schematic relief silhouette */}
      <g opacity={detailOpacity} stroke="#0f172a" fill="none">
        {side === "obverse" ? (
          <>
            <ellipse cx="50" cy="44" rx="16" ry="20" fill="#cbd5e1" fillOpacity="0.28" strokeWidth="1.2" />
            <path d="M36 68 C40 58, 60 58, 64 68" strokeWidth="1.3" />
            <path d="M40 34 Q50 25 60 36" strokeWidth="1.1" />
            <path d="M42 42 Q50 38 58 43" strokeWidth="0.9" />
            <path d="M44 50 Q50 47 56 50" strokeWidth="0.9" />
          </>
        ) : (
          <>
            <path d="M26 52 L50 28 L74 52 L50 72 Z" fill="#cbd5e1" fillOpacity="0.24" strokeWidth="1.2" />
            <line x1="34" y1="50" x2="66" y2="50" strokeWidth="1.1" />
            <line x1="38" y1="56" x2="62" y2="56" strokeWidth="1.0" />
            <line x1="42" y1="44" x2="58" y2="44" strokeWidth="1.0" />
          </>
        )}
      </g>
      {showOverlays &&
        highPoints.map((hp, idx) => (
          <g key={hp.id}>
            <circle
              cx={hp.cx}
              cy={hp.cy}
              r={hp.r}
              fill="#f59e0b"
              fillOpacity={Math.max(0.14, wearTintOpacity)}
              stroke="#fbbf24"
              strokeWidth="1"
              strokeDasharray="2.5 1.5"
            />
            <circle cx={hp.cx} cy={hp.cy} r="4.2" fill="#0f172a" stroke="#fbbf24" strokeWidth="0.8" />
            <text
              x={hp.cx}
              y={hp.cy + 1.6}
              textAnchor="middle"
              fontSize="4.6"
              fontWeight="700"
              fill="#fbbf24"
            >
              {idx + 1}
            </text>
          </g>
        ))}
      <text x="50" y="92" textAnchor="middle" fontSize="6" fontWeight="700" fill="#e2e8f0">
        {milestoneCode}
      </text>
    </svg>
  );
}

export function PhotogradeComparisonModal({
  open,
  onClose,
  title,
  series,
  obversePhotoUrl,
  reversePhotoUrl,
  initialGrade,
  onSavePhotograde,
  isSaving = false,
}: PhotogradeComparisonModalProps) {
  const matched = useMemo(() => findPhotogradeSeries(series, title), [series, title]);
  const [selectedSeriesId, setSelectedSeriesId] = useState<string>(
    matched?.series_id || PHOTOGRADE_SERIES[0].series_id,
  );
  const [side, setSide] = useState<"obverse" | "reverse">("obverse");
  const [showOverlays, setShowOverlays] = useState(true);
  const [milestoneCode, setMilestoneCode] = useState<string>(() => {
    const normalized = (initialGrade || "").toUpperCase().replace(/[^A-Z0-9-]/g, "");
    return PHOTOGRADE_MILESTONES.find((m) => m.code.replace("-", "") === normalized.replace("-", ""))?.code || "VF-20";
  });

  const activePlate =
    PHOTOGRADE_SERIES.find((s) => s.series_id === selectedSeriesId) || matched || PHOTOGRADE_SERIES[0];
  const milestoneMeta =
    PHOTOGRADE_MILESTONES.find((m) => m.code === milestoneCode) || PHOTOGRADE_MILESTONES[4];
  const detail = activePlate.milestones[milestoneMeta.code];
  const highPoints = side === "obverse" ? activePlate.obverse_high_points : activePlate.reverse_high_points;
  const userPhoto = side === "obverse" ? obversePhotoUrl : reversePhotoUrl || obversePhotoUrl;

  return (
    <Modal
      open={open}
      onClose={onClose}
      ariaLabel="Photograde Comparison"
      backdropClassName="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/85 p-4 backdrop-blur-sm"
      panelClassName="w-full max-w-4xl rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl overflow-hidden"
    >
      <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3.5">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-slate-100">
            Photograde Comparison — {activePlate.name}
          </h2>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close Photograde comparison"
          className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white transition"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="p-5 space-y-4 max-h-[82vh] overflow-y-auto">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Photograde series"
              value={activePlate.series_id}
              onChange={(e) => setSelectedSeriesId(e.target.value)}
              className="rounded-xl bg-slate-950 border border-slate-800 px-3 py-1.5 text-xs text-slate-100"
            >
              {PHOTOGRADE_SERIES.map((s) => (
                <option key={s.series_id} value={s.series_id}>
                  {s.name}
                </option>
              ))}
            </select>
            <div className="inline-flex rounded-xl border border-slate-800 bg-slate-950 p-0.5">
              {(["obverse", "reverse"] as const).map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => setSide(s)}
                  className={`px-3 py-1 rounded-lg text-xs font-medium capitalize transition ${
                    side === s ? "bg-amber-500 text-slate-950" : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
          <button
            type="button"
            onClick={() => setShowOverlays((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 bg-slate-950 px-3 py-1.5 text-xs text-slate-300 hover:border-amber-500/50 transition"
          >
            {showOverlays ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
            {showOverlays ? "Hide Wear Zones" : "Show Wear Zones"}
          </button>
        </div>

        {/* Milestone Selector */}
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Grade milestones">
          {PHOTOGRADE_MILESTONES.map((m) => (
            <button
              key={m.code}
              type="button"
              onClick={() => setMilestoneCode(m.code)}
              aria-pressed={milestoneMeta.code === m.code}
              className={`px-3 py-1.5 rounded-xl text-xs font-mono font-semibold border transition ${
                milestoneMeta.code === m.code
                  ? "bg-amber-500 text-slate-950 border-amber-400"
                  : "bg-slate-950 text-slate-300 border-slate-800 hover:border-slate-600"
              }`}
            >
              {m.code}
            </button>
          ))}
        </div>

        {/* Side-by-side Comparison */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl bg-slate-950 border border-slate-800 p-4 flex flex-col items-center justify-center min-h-[260px]">
            <div className="text-[11px] uppercase tracking-wider text-slate-500 mb-2">
              Your {side} Photo
            </div>
            {userPhoto ? (
              <img
                src={userPhoto}
                alt={`${title} ${side}`}
                className="max-h-[220px] w-auto rounded-lg object-contain border border-slate-800"
              />
            ) : (
              <div className="text-xs text-slate-500 text-center px-4">
                No {side} photo uploaded yet. Add obverse and reverse photos to inspect side by side.
              </div>
            )}
          </div>

          <div className="rounded-xl bg-slate-950 border border-slate-800 p-4 flex flex-col items-center justify-center min-h-[260px]">
            <div className="text-[11px] uppercase tracking-wider text-slate-500 mb-2">
              Reference {milestoneMeta.code} ({milestoneMeta.label})
            </div>
            {detail?.cc0_photo_url ? (
              <div className="space-y-2 text-center">
                <img
                  src={detail.cc0_photo_url}
                  alt={`${activePlate.name} ${milestoneMeta.code} reference`}
                  className="max-h-[210px] w-auto mx-auto rounded-lg object-contain border border-slate-800"
                />
                <div className="text-[10px] text-slate-400">
                  {detail.attribution || "Public Domain / CC0"} {detail.license ? `(${detail.license})` : ""}
                </div>
              </div>
            ) : (
              <WearProgressionPlate
                plate={activePlate}
                side={side}
                wearLevel={milestoneMeta.wear_level}
                showOverlays={showOverlays}
                milestoneCode={milestoneMeta.code}
              />
            )}
          </div>
        </div>

        {/* High-point checklist */}
        <div className="rounded-xl bg-slate-950 border border-slate-800 p-4 space-y-2">
          <div className="text-xs font-semibold text-amber-300">
            {milestoneMeta.code} {side === "obverse" ? "Obverse" : "Reverse"} Wear Checkpoint
          </div>
          <p className="text-xs text-slate-300 leading-relaxed">
            {side === "obverse" ? detail?.obverse_note : detail?.reverse_note}
          </p>
          <div className="flex flex-wrap gap-2 pt-1">
            {highPoints.map((hp, idx) => (
              <span
                key={hp.id}
                className="inline-flex items-center gap-1 rounded-full bg-amber-500/10 border border-amber-500/30 px-2.5 py-0.5 text-[11px] text-amber-200"
              >
                <span className="font-mono font-bold">{idx + 1}.</span> {hp.label}
              </span>
            ))}
          </div>
          <p className="text-[10px] text-slate-500 pt-1">{PHOTOGRADE_LICENSE}</p>
        </div>

        <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-800">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl border border-slate-700 text-xs text-slate-300 hover:bg-slate-800 transition"
          >
            Close
          </button>
          {onSavePhotograde && (
            <button
              type="button"
              disabled={isSaving}
              onClick={async () => {
                await onSavePhotograde(milestoneMeta.code);
                onClose();
              }}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold transition disabled:opacity-50"
            >
              <Check className="h-3.5 w-3.5" />
              {isSaving ? "Saving..." : `Save ${milestoneMeta.code} Estimate`}
            </button>
          )}
        </div>
      </div>
    </Modal>
  );
}
