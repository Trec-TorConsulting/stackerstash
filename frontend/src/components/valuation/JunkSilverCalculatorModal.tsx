import { useId, useMemo, useState } from "react";
import { Calculator, X } from "lucide-react";
import { Modal } from "../Modal";
import {
  CONSTITUTIONAL_SILVER_PRESETS,
  buildJunkSilverIntake,
  calculateJunkSilver,
  formatMoney,
  type JunkSilverIntakePreset,
} from "../../lib/valuationView";

interface JunkSilverCalculatorModalProps {
  open: boolean;
  onClose: () => void;
  /** Live silver spot in USD per troy ounce (null when unavailable). */
  silverSpotUsd?: number | null;
  /** When provided, shows a "Pre-fill intake form" action (editors only). */
  onPrefillIntake?: (preset: JunkSilverIntakePreset) => void;
}

export function JunkSilverCalculatorModal({
  open,
  onClose,
  silverSpotUsd = null,
  onPrefillIntake,
}: JunkSilverCalculatorModalProps) {
  const fieldId = useId();
  const [presetKey, setPresetKey] = useState(CONSTITUTIONAL_SILVER_PRESETS[0].key);
  const [faceInput, setFaceInput] = useState("50.00");

  const faceValue = Number(faceInput);
  const result = useMemo(
    () => calculateJunkSilver(faceValue, presetKey, silverSpotUsd),
    [faceValue, presetKey, silverSpotUsd]
  );
  const canPrefill = Boolean(onPrefillIntake) && result.faceValue > 0;

  return (
    <Modal
      open={open}
      onClose={onClose}
      ariaLabelledBy={`${fieldId}-title`}
      panelClassName="w-full max-w-md rounded-2xl bg-slate-900 border border-slate-800 p-5 shadow-2xl"
    >
      <div className="flex items-center justify-between mb-4">
        <h2 id={`${fieldId}-title`} className="flex items-center gap-2 text-base font-semibold text-slate-100">
          <Calculator className="h-4 w-4 text-amber-400" />
          Junk Silver Calculator
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close junk silver calculator"
          className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="space-y-3">
        <div>
          <label htmlFor={`${fieldId}-preset`} className="block text-xs text-slate-400 mb-1">
            Coin type
          </label>
          <select
            id={`${fieldId}-preset`}
            value={presetKey}
            onChange={(e) => setPresetKey(e.target.value)}
            className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100"
          >
            {CONSTITUTIONAL_SILVER_PRESETS.map((p) => (
              <option key={p.key} value={p.key}>
                {p.label} ({p.ozPerDollar} ozt / $1)
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={`${fieldId}-face`} className="block text-xs text-slate-400 mb-1">
            Face value ($)
          </label>
          <input
            id={`${fieldId}-face`}
            type="number"
            inputMode="decimal"
            min="0"
            step="0.01"
            value={faceInput}
            onChange={(e) => setFaceInput(e.target.value)}
            className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm font-mono text-slate-100"
          />
        </div>

        <dl className="grid grid-cols-3 gap-2 text-center" aria-live="polite">
          <div className="rounded-xl bg-slate-950 border border-slate-800 p-3">
            <dt className="text-[11px] text-slate-400">Fine silver</dt>
            <dd data-testid="junk-fine-oz" className="font-mono font-semibold text-slate-100">
              {result.fineTroyOz.toFixed(4)} ozt
            </dd>
          </div>
          <div className="rounded-xl bg-slate-950 border border-slate-800 p-3">
            <dt className="text-[11px] text-slate-400">X × Face</dt>
            <dd data-testid="junk-x-face" className="font-mono font-semibold text-amber-300">
              {result.xFace === null ? "—" : `${result.xFace.toFixed(2)}×`}
            </dd>
          </div>
          <div className="rounded-xl bg-slate-950 border border-slate-800 p-3">
            <dt className="text-[11px] text-slate-400">Melt value</dt>
            <dd data-testid="junk-melt" className="font-mono font-semibold text-slate-100">
              {formatMoney(result.meltValueUsd, "USD")}
            </dd>
          </div>
        </dl>
        {silverSpotUsd === null && (
          <p className="text-xs text-slate-500">Live silver spot unavailable — showing fine weight only.</p>
        )}
      </div>

      <div className="mt-5 flex justify-end gap-2">
        <button
          type="button"
          onClick={onClose}
          className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm text-slate-100"
        >
          Close
        </button>
        {onPrefillIntake && (
          <button
            type="button"
            disabled={!canPrefill}
            onClick={() => {
              const intake = buildJunkSilverIntake(result.faceValue, presetKey);
              if (intake) onPrefillIntake(intake);
            }}
            className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-sm font-semibold text-slate-950"
          >
            Pre-fill intake form
          </button>
        )}
      </div>
    </Modal>
  );
}
