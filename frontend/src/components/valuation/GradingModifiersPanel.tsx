import { AlertTriangle, Sparkles } from "lucide-react";
import {
  CAC_STICKER_OPTIONS,
  EYE_APPEAL_OPTIONS,
  SLAB_GENERATION_OPTIONS,
  SURFACE_PROBLEM_OPTIONS,
  getEligibleDesignations,
} from "../../data/photogradePlates";

export interface SlabStickerBadge {
  service: string;
  tier?: string;
  source?: string;
  confidence?: number;
  name?: string;
  market_impact?: string;
  comp_qualifier?: string;
}

export interface GradingModifiersValue {
  strike_designation?: string;
  color_designation?: string;
  cac_sticker?: string;
  slab_stickers?: SlabStickerBadge[];
  eye_appeal_tier?: string;
  slab_generation?: string;
  is_details_grade?: boolean;
  details_reason?: string;
  surface_problems?: string[];
}

interface GradingModifiersPanelProps {
  series?: string;
  title?: string;
  grade?: string;
  isSlabbed?: boolean;
  value: GradingModifiersValue;
  onChange: (patch: Partial<GradingModifiersValue>) => void;
  disabled?: boolean;
}

export function GradingModifiersPanel({
  series,
  title,
  grade,
  isSlabbed = false,
  value,
  onChange,
  disabled = false,
}: GradingModifiersPanelProps) {
  const { strike: strikeOptions, color: colorOptions } = getEligibleDesignations(
    series,
    title,
    grade,
  );
  const selectedProblems = value.surface_problems || [];
  const isDetails = Boolean(value.is_details_grade || selectedProblems.length > 0);

  function toggleProblem(code: string) {
    if (disabled) return;
    const exists = selectedProblems.includes(code);
    const next = exists
      ? selectedProblems.filter((c) => c !== code)
      : [...selectedProblems, code];
    onChange({
      surface_problems: next,
      is_details_grade: next.length > 0 ? true : Boolean(value.is_details_grade),
      details_reason: next.length > 0 ? next[0] : "NONE",
    });
  }

  return (
    <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-3.5 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
          <Sparkles className="h-3.5 w-3.5 text-amber-400" />
          Strike, Color &amp; Surface Modifiers
        </div>
        {isDetails && (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-rose-500/15 text-rose-300 border border-rose-500/30">
            <AlertTriangle className="h-3 w-3" />
            Details / Problem Coin
          </span>
        )}
      </div>

      {/* Strike Designation Chips (series-filtered) */}
      <div>
        <div className="text-[11px] text-slate-400 mb-1.5">Strike Designation</div>
        <div className="flex flex-wrap gap-1.5">
          {strikeOptions.map((opt) => {
            const active = (value.strike_designation || "NONE") === opt.code;
            return (
              <button
                key={opt.code}
                type="button"
                disabled={disabled}
                aria-pressed={active}
                onClick={() => onChange({ strike_designation: opt.code })}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-mono border transition ${
                  active
                    ? "bg-amber-500 text-slate-950 border-amber-400 font-semibold"
                    : "bg-slate-900 text-slate-300 border-slate-800 hover:border-slate-600"
                }`}
              >
                {opt.code === "NONE" ? "None" : opt.code}
              </button>
            );
          })}
        </div>
      </div>

      {/* Copper Color Chips (only when eligible) */}
      {colorOptions.length > 1 && (
        <div>
          <div className="text-[11px] text-slate-400 mb-1.5">Copper Color</div>
          <div className="flex flex-wrap gap-1.5">
            {colorOptions.map((opt) => {
              const active = (value.color_designation || "NONE") === opt.code;
              return (
                <button
                  key={opt.code}
                  type="button"
                  disabled={disabled}
                  aria-pressed={active}
                  onClick={() => onChange({ color_designation: opt.code })}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-mono border transition ${
                    active
                      ? "bg-orange-500 text-slate-950 border-orange-400 font-semibold"
                      : "bg-slate-900 text-slate-300 border-slate-800 hover:border-slate-600"
                  }`}
                >
                  {opt.code === "NONE" ? "None" : opt.code}
                </button>
              );
            })}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Eye Appeal</label>
          <select
            aria-label="Eye appeal tier"
            disabled={disabled}
            value={value.eye_appeal_tier || "UNRATED"}
            onChange={(e) => onChange({ eye_appeal_tier: e.target.value })}
            className="w-full rounded-lg bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs text-slate-100"
          >
            {EYE_APPEAL_OPTIONS.map((opt) => (
              <option key={opt.code} value={opt.code}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">CAC Sticker</label>
          <select
            aria-label="CAC sticker"
            disabled={disabled}
            value={value.cac_sticker || "NONE"}
            onChange={(e) => onChange({ cac_sticker: e.target.value })}
            className="w-full rounded-lg bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs text-slate-100"
          >
            {CAC_STICKER_OPTIONS.map((opt) => (
              <option key={opt.code} value={opt.code}>
                {opt.label}
              </option>
            ))}
          </select>
          {Array.isArray(value.slab_stickers) && value.slab_stickers.length > 0 && (
            <div className="mt-1.5 flex flex-wrap gap-1">
              {value.slab_stickers.map((st, idx) => (
                <span
                  key={`${st.service}-${st.tier || idx}`}
                  className="inline-flex items-center gap-1 rounded bg-emerald-500/15 border border-emerald-500/30 px-1.5 py-0.5 text-[10px] text-emerald-200"
                  title={st.name || st.service}
                >
                  {st.comp_qualifier || st.service}
                  {st.market_impact ? ` · ${st.market_impact}` : ""}
                </span>
              ))}
            </div>
          )}
        </div>

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">
            {isSlabbed ? "Slab Generation" : "Holder Generation"}
          </label>
          <select
            aria-label="Slab generation"
            disabled={disabled}
            value={value.slab_generation || ""}
            onChange={(e) => onChange({ slab_generation: e.target.value })}
            className="w-full rounded-lg bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value="">None / Standard</option>
            {SLAB_GENERATION_OPTIONS.map((opt) => (
              <option key={opt.code} value={opt.code}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Details / Surface Problems */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          <label className="inline-flex items-center gap-2 text-[11px] text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              disabled={disabled}
              checked={isDetails}
              onChange={(e) =>
                onChange({
                  is_details_grade: e.target.checked,
                  ...(e.target.checked ? {} : { details_reason: "NONE", surface_problems: [] }),
                })
              }
              className="rounded border-slate-700 bg-slate-900 text-rose-500"
            />
            Details / Problem Coin (suppresses straight-grade MS/PF premiums)
          </label>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {SURFACE_PROBLEM_OPTIONS.map((opt) => {
            const active = selectedProblems.includes(opt.code);
            return (
              <button
                key={opt.code}
                type="button"
                disabled={disabled}
                aria-pressed={active}
                onClick={() => toggleProblem(opt.code)}
                className={`px-2 py-0.5 rounded-full text-[10px] border transition ${
                  active
                    ? "bg-rose-500/25 text-rose-200 border-rose-500/50 font-semibold"
                    : "bg-slate-900 text-slate-400 border-slate-800 hover:border-slate-600"
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
