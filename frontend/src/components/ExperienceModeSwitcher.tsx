import {
  EXPERIENCE_MODE_META,
  type ExperienceMode,
} from "../lib/experienceMode";

interface ExperienceModeSwitcherProps {
  value: ExperienceMode;
  onChange: (mode: ExperienceMode) => void;
  compact?: boolean;
  disabled?: boolean;
}

const MODES: ExperienceMode[] = ["BEGINNER", "ADVANCED", "DEALER"];

export function ExperienceModeSwitcher({
  value,
  onChange,
  compact = false,
  disabled = false,
}: ExperienceModeSwitcherProps) {
  return (
    <div
      className={`inline-flex items-center rounded-xl border border-slate-800 bg-slate-950 p-0.5 ${
        compact ? "text-[11px]" : "text-xs"
      }`}
      role="group"
      aria-label="Collector experience mode"
    >
      {MODES.map((mode) => {
        const active = value === mode;
        const meta = EXPERIENCE_MODE_META[mode];
        return (
          <button
            key={mode}
            type="button"
            disabled={disabled}
            aria-pressed={active}
            title={meta.description}
            onClick={() => onChange(mode)}
            className={`px-2.5 py-1 rounded-lg font-medium transition ${
              active
                ? "bg-amber-500 text-slate-950 shadow-sm"
                : "text-slate-400 hover:text-slate-100"
            }`}
          >
            {compact ? meta.shortLabel : meta.label}
          </button>
        );
      })}
    </div>
  );
}
