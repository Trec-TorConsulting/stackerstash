import { Award, ChevronDown, ChevronRight, ShieldAlert, ShieldQuestion } from "lucide-react";
import { useEffect, useState } from "react";
import type { SpotCheckItem } from "../../lib/api";
import {
  ATTRIBUTION_STATUS_LABELS,
  ERROR_CLASSIFICATION_LABELS,
  findSpecificDieMarkerOverlay,
  isEligibleForCoinTriage,
  PMD_TYPE_LABELS,
  type AttributionPatch,
} from "../../lib/attribution";
import { CATEGORY_LABELS, GRADING_SERVICE_OPTIONS, METAL_LABELS } from "../../lib/format";
import { DieMarkerOverlay } from "../numismatics/DieMarkerOverlay";
import { PmdTriageWizard } from "../numismatics/PmdTriageWizard";
import { GradingModifiersPanel } from "../valuation/GradingModifiersPanel";
import { ExperienceModeSwitcher } from "../ExperienceModeSwitcher";
import {
  TOP_10_PMD_FALSE_ALARMS,
  formatBeginnerCallouts,
  type ExperienceMode,
} from "../../lib/experienceMode";

export type ScanItemFormState = {
  category: string;
  title: string;
  country: string;
  year: string;
  mint_or_refiner: string;
  denomination: string;
  series: string;
  quantity: number;
  metal_type: string;
  weight_value: string;
  weight_unit: string;
  purity: string;
  grading_service: string;
  cert_number: string;
  grade: string;
  slab_designation: string;
  estimated_grade: string;
  photograde_user_grade?: string;
  strike_designation?: string;
  color_designation?: string;
  is_details_grade?: boolean;
  details_reason?: string;
  surface_problems?: string[];
  cac_sticker?: string;
  slab_stickers?: Array<{
    service: string;
    tier?: string;
    source?: string;
    confidence?: number;
    name?: string;
    market_impact?: string;
    comp_qualifier?: string;
  }>;
  eye_appeal_tier?: string;
  slab_generation?: string;
  ai_confidence: number | null;
  serial_number: string;
  container_id: string;
  purchase_price: string;
  purchase_date: string;
  vendor: string;
  market_value_unit: string;
  valuation_source: string;
  is_estimate: boolean;
  tagsText: string;
  notes: string;
  card_game: string;
  set_name: string;
  set_code: string;
  card_number: string;
  rarity: string;
  card_finish: string;
  card_edition: string;
  language: string;
  raw_condition: string;
  taxonomy_path: string;
  mint_mark: string;
  mintage: number | null;
  is_key_date: boolean;
  transition_variant?: string;
  composition: string;
  diameter_mm: string | null;
  thickness_mm: string | null;
  edge_type: string;
  designer: string;
  variety: string;
  variety_candidates: Array<Record<string, unknown>>;
  friedberg_number: string;
  pick_number: string;
  fancy_serial_tags: string[];
  vam_number: string;
  fs_number: string;
  overton_number?: string;
  sheldon_number?: string;
  coneca_number?: string;
  breen_number?: string;
  snow_number?: string;
  attribution_status?: string;
  error_classification?: string;
  pmd_type?: string;
  error_type: string;
  catalog_numbers: Record<string, string>;
}

interface ScanDetailsFormProps {
  form: ScanItemFormState;
  setForm: React.Dispatch<React.SetStateAction<ScanItemFormState>>;
  flatContainers: Array<{ id: string; label: string }>;
  saving: boolean;
  onSubmit: (e: React.FormEvent) => void;
  onSaveAndScanNext?: () => void;
  spotChecks?: SpotCheckItem[];
  onConfirmVariety?: (check: SpotCheckItem) => void;
  obversePreviewUrl?: string | null;
  reversePreviewUrl?: string | null;
  experienceMode?: ExperienceMode;
  onExperienceModeChange?: (mode: ExperienceMode) => void;
  geigerSerialRequired?: boolean;
  hasReversePhoto?: boolean;
}

/**
 * Clean, progressive-disclosure item details form inspired by the iOS ScanReviewScreen.
 * Keeps essential fields front-and-center while tucking reference & taxonomy specs
 * into an expandable "More Details & Reference Specs" section.
 */
export function ScanDetailsForm({
  form,
  setForm,
  flatContainers,
  saving,
  onSubmit,
  onSaveAndScanNext,
  spotChecks = [],
  onConfirmVariety,
  obversePreviewUrl,
  reversePreviewUrl,
  experienceMode = "BEGINNER",
  onExperienceModeChange,
  geigerSerialRequired = false,
  hasReversePhoto = true,
}: ScanDetailsFormProps) {
  const hasEnrichedSpecs = Boolean(
    form.mintage ||
      form.is_key_date ||
      form.composition ||
      form.diameter_mm ||
      form.mint_mark ||
      form.variety_candidates.length > 0 ||
      form.friedberg_number ||
      form.fs_number ||
      form.vam_number ||
      form.overton_number ||
      form.sheldon_number ||
      form.coneca_number
  );

  const [moreDetailsOpen, setMoreDetailsOpen] = useState(hasEnrichedSpecs);
  const [triageOpen, setTriageOpen] = useState(false);

  const applyTriage = (patch: AttributionPatch) => {
    setForm((prev) => ({
      ...prev,
      attribution_status: patch.attribution_status,
      error_classification: patch.error_classification,
      pmd_type: patch.pmd_type,
      fs_number: patch.fs_number ?? prev.fs_number,
      vam_number: patch.vam_number ?? prev.vam_number,
      overton_number: patch.overton_number ?? prev.overton_number,
      sheldon_number: patch.sheldon_number ?? prev.sheldon_number,
      coneca_number: patch.coneca_number ?? prev.coneca_number,
    }));
    setTriageOpen(false);
  };

  useEffect(() => {
    if (hasEnrichedSpecs) setMoreDetailsOpen(true);
  }, [hasEnrichedSpecs]);

  const isGraded = form.grading_service !== "NONE" || form.category === "SLAB";

  return (
    <form onSubmit={onSubmit} className="space-y-5">
      {/* 1. Core Item Essentials */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="sm:col-span-2">
          <label htmlFor="scan-title" className="block text-xs font-medium text-slate-300 mb-1">
            Title *
          </label>
          <input
            id="scan-title"
            name="title"
            required
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            placeholder="e.g. Geiger 1oz Silver Square, 1928 $20 Note, Tube of 20 Eagles"
            className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100 placeholder:text-slate-500 focus:border-amber-400/60 focus:outline-none"
          />
        </div>

        <div>
          <label htmlFor="scan-category" className="block text-xs text-slate-400 mb-1">
            Category
          </label>
          <select
            id="scan-category"
            name="category"
            value={form.category}
            onChange={(e) => setForm({ ...form, category: e.target.value })}
            className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
          >
            {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="scan-container" className="block text-xs text-slate-400 mb-1">
            Container / Location
          </label>
          <select
            id="scan-container"
            name="container_id"
            value={form.container_id}
            onChange={(e) => setForm({ ...form, container_id: e.target.value })}
            className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
          >
            <option value="">Unassigned</option>
            {flatContainers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="scan-year" className="block text-xs text-slate-400 mb-1">
            {form.category === "CARD"
              ? "Release Year"
              : form.category === "PAPER"
                ? "Series / Year Date"
                : form.category === "BAR"
                  ? "Production Year / Vintage"
                  : "Year / Series Date"}
          </label>
          <input
            id="scan-year"
            name="year"
            value={form.year}
            onChange={(e) => setForm({ ...form, year: e.target.value })}
            placeholder={
              form.category === "CARD"
                ? "e.g. 1999, 2023"
                : form.category === "PAPER"
                  ? "e.g. 1934, 2017A"
                  : "e.g. 1921, 2024"
            }
            className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm font-mono text-slate-100"
          />
        </div>

        <div>
          <label htmlFor="scan-country" className="block text-xs text-slate-400 mb-1">
            Country
          </label>
          <input
            id="scan-country"
            name="country"
            value={form.country}
            onChange={(e) => setForm({ ...form, country: e.target.value })}
            placeholder="e.g. United States"
            className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
          />
        </div>

        {form.category !== "CARD" &&
          form.category !== "BAR" &&
          form.category !== "ROUND" && (
            <div>
              <label htmlFor="scan-denomination" className="block text-xs text-slate-400 mb-1">
                Denomination
              </label>
              <input
                id="scan-denomination"
                name="denomination"
                value={form.denomination}
                onChange={(e) => setForm({ ...form, denomination: e.target.value })}
                placeholder="e.g. $100, $1"
                className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
              />
            </div>
          )}

        <div>
          <label htmlFor="scan-quantity" className="block text-xs text-slate-400 mb-1">
            Quantity
          </label>
          <input
            id="scan-quantity"
            name="quantity"
            type="number"
            min={1}
            value={form.quantity}
            onChange={(e) => setForm({ ...form, quantity: Number(e.target.value) || 1 })}
            className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
          />
        </div>

        <div>
          <label htmlFor="scan-purchase-price" className="block text-xs text-slate-400 mb-1">
            Total Cost Basis ($)
          </label>
          <input
            id="scan-purchase-price"
            name="purchase_price"
            type="number"
            step="0.01"
            value={form.purchase_price}
            onChange={(e) => setForm({ ...form, purchase_price: e.target.value })}
            placeholder="0.00"
            className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
          />
        </div>

        <div>
          <label htmlFor="scan-market-value" className="block text-xs text-slate-400 mb-1">
            Market Value / Unit ($)
          </label>
          <input
            id="scan-market-value"
            name="market_value_unit"
            type="number"
            step="0.01"
            value={form.market_value_unit}
            onChange={(e) => setForm({ ...form, market_value_unit: e.target.value })}
            className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
          />
        </div>
      </div>

      {/* 2. Precious Metal & Weight */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div>
          <label htmlFor="scan-metal-type" className="block text-xs text-slate-400 mb-1">
            Metal Type
          </label>
          <select
            id="scan-metal-type"
            name="metal_type"
            value={form.metal_type}
            onChange={(e) => setForm({ ...form, metal_type: e.target.value })}
            className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
          >
            {Object.entries(METAL_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </div>

        {(form.metal_type !== "NONE" ||
          form.category === "BAR" ||
          form.category === "ROUND" ||
          form.category === "COIN") && (
          <>
            <div>
              <label htmlFor="scan-weight-value" className="block text-xs text-slate-400 mb-1">
                Weight (per unit)
              </label>
              <div className="flex gap-2">
                <input
                  id="scan-weight-value"
                  name="weight_value"
                  type="number"
                  step="0.0001"
                  value={form.weight_value}
                  onChange={(e) => setForm({ ...form, weight_value: e.target.value })}
                  className="flex-1 min-w-0 px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                />
                <select
                  id="scan-weight-unit"
                  name="weight_unit"
                  aria-label="Weight unit"
                  value={form.weight_unit}
                  onChange={(e) => setForm({ ...form, weight_unit: e.target.value })}
                  className="px-2.5 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                >
                  <option value="OZ_T">ozt</option>
                  <option value="G">g</option>
                  <option value="KG">kg</option>
                  <option value="OZ_AVDP">oz</option>
                </select>
              </div>
            </div>

            <div>
              <label htmlFor="scan-purity" className="block text-xs text-slate-400 mb-1">
                Purity (e.g. 0.999)
              </label>
              <input
                id="scan-purity"
                name="purity"
                type="number"
                step="0.000001"
                value={form.purity}
                onChange={(e) => setForm({ ...form, purity: e.target.value })}
                className="w-full px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
              />
            </div>
          </>
        )}
      </div>

      {(form.category === "PAPER" || form.category === "CARD") && form.metal_type === "NONE" && (
        <div>
          <button
            type="button"
            onClick={() =>
              setForm({
                ...form,
                metal_type: "GOLD",
                weight_value: form.category === "CARD" ? "0" : "0.001",
                weight_unit: "OZ_T",
                purity: "0.999000",
              })
            }
            className="text-xs font-medium text-amber-400 hover:text-amber-300 transition"
          >
            {form.category === "CARD"
              ? "+ Add Precious Metal Content (e.g. metal card)"
              : "+ Add Precious Metal Content (e.g. Goldback)"}
          </button>
        </div>
      )}

      {/* 3. Trading Card Attributes (contextual) */}
      {form.category === "CARD" && (
        <div className="p-4 rounded-xl bg-slate-950/70 border border-slate-800 space-y-3">
          <div className="text-xs font-semibold uppercase tracking-wider text-amber-300">
            Trading Card Attributes
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label htmlFor="scan-card-game" className="block text-xs text-slate-400 mb-1">
                Card Game
              </label>
              <input
                id="scan-card-game"
                name="card_game"
                value={form.card_game}
                onChange={(e) => setForm({ ...form, card_game: e.target.value })}
                placeholder="e.g. Pokémon, MTG, YGO"
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
            </div>
            <div>
              <label htmlFor="scan-set-name" className="block text-xs text-slate-400 mb-1">
                Set Name
              </label>
              <input
                id="scan-set-name"
                name="set_name"
                value={form.set_name}
                onChange={(e) => setForm({ ...form, set_name: e.target.value })}
                placeholder="e.g. Base Set, 151"
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
            </div>
            <div>
              <label htmlFor="scan-set-code" className="block text-xs text-slate-400 mb-1">
                Set Code
              </label>
              <input
                id="scan-set-code"
                name="set_code"
                value={form.set_code}
                onChange={(e) => setForm({ ...form, set_code: e.target.value })}
                placeholder="e.g. BS, MEW"
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
            </div>
            <div>
              <label htmlFor="scan-card-number" className="block text-xs text-slate-400 mb-1">
                Card #
              </label>
              <input
                id="scan-card-number"
                name="card_number"
                value={form.card_number}
                onChange={(e) => setForm({ ...form, card_number: e.target.value })}
                placeholder="e.g. 4/102"
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
            </div>
            <div>
              <label htmlFor="scan-rarity" className="block text-xs text-slate-400 mb-1">
                Rarity
              </label>
              <input
                id="scan-rarity"
                name="rarity"
                value={form.rarity}
                onChange={(e) => setForm({ ...form, rarity: e.target.value })}
                placeholder="e.g. Holo Rare, SIR"
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
            </div>
            <div>
              <label htmlFor="scan-card-finish" className="block text-xs text-slate-400 mb-1">
                Finish
              </label>
              <input
                id="scan-card-finish"
                name="card_finish"
                value={form.card_finish}
                onChange={(e) => setForm({ ...form, card_finish: e.target.value })}
                placeholder="e.g. Holo, Foil"
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
            </div>
            <div>
              <label htmlFor="scan-card-edition" className="block text-xs text-slate-400 mb-1">
                Edition
              </label>
              <input
                id="scan-card-edition"
                name="card_edition"
                value={form.card_edition}
                onChange={(e) => setForm({ ...form, card_edition: e.target.value })}
                placeholder="e.g. 1st Edition, Unlimited"
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
            </div>
            <div>
              <label htmlFor="scan-raw-condition" className="block text-xs text-slate-400 mb-1">
                Raw Condition
              </label>
              <input
                id="scan-raw-condition"
                name="raw_condition"
                value={form.raw_condition}
                onChange={(e) => setForm({ ...form, raw_condition: e.target.value })}
                placeholder="e.g. NM, LP, MP"
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
            </div>
          </div>
        </div>
      )}

      {/* 4. Grading & Slab Section (iOS-inspired contextual toggle) */}
      <div className="p-4 rounded-xl bg-slate-950/70 border border-slate-800 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-300">
            <Award className="h-3.5 w-3.5" />
            <span>Grading &amp; Serial</span>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={isGraded}
              onChange={(e) => {
                if (e.target.checked) {
                  setForm({
                    ...form,
                    category: "SLAB",
                    grading_service: form.grading_service === "NONE" ? "PCGS" : form.grading_service,
                  });
                } else {
                  setForm({
                    ...form,
                    category: form.category === "SLAB" ? "COIN" : form.category,
                    grading_service: "NONE",
                    cert_number: "",
                    grade: "",
                    slab_designation: "",
                  });
                }
              }}
              className="rounded border-slate-700 bg-slate-950 text-amber-500"
            />
            Slabbed / Third-Party Graded
          </label>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label htmlFor="scan-grading-service" className="block text-xs text-slate-400 mb-1">
              Grading Service
            </label>
            <select
              id="scan-grading-service"
              name="grading_service"
              value={form.grading_service}
              onChange={(e) => {
                const svc = e.target.value;
                setForm({
                  ...form,
                  grading_service: svc,
                  category: svc !== "NONE" && form.category === "COIN" ? "SLAB" : form.category,
                });
              }}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            >
              {GRADING_SERVICE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {form.grading_service !== "NONE" ? (
            <>
              <div>
                <label htmlFor="scan-grade" className="block text-xs text-slate-400 mb-1">
                  Certified Grade
                </label>
                <input
                  id="scan-grade"
                  name="grade"
                  value={form.grade}
                  onChange={(e) => setForm({ ...form, grade: e.target.value })}
                  placeholder="e.g. MS65, PF70 UC"
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                />
              </div>
              <div>
                <label htmlFor="scan-cert-number" className="block text-xs text-slate-400 mb-1">
                  Slab Cert / Registry #
                </label>
                <input
                  id="scan-cert-number"
                  name="cert_number"
                  value={form.cert_number}
                  onChange={(e) => setForm({ ...form, cert_number: e.target.value })}
                  placeholder="e.g. 48291045"
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm font-mono"
                />
              </div>
              <div>
                <label htmlFor="scan-slab-designation" className="block text-xs text-slate-400 mb-1">
                  Slab Designation / Label
                </label>
                <input
                  id="scan-slab-designation"
                  name="slab_designation"
                  value={form.slab_designation}
                  onChange={(e) => setForm({ ...form, slab_designation: e.target.value })}
                  placeholder="e.g. First Strike, DCAM, EPQ"
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                />
              </div>
            </>
          ) : (
            <div>
              <label htmlFor="scan-estimated-grade" className="block text-xs text-slate-400 mb-1">
                Estimated Grade (Raw)
              </label>
              <input
                id="scan-estimated-grade"
                name="estimated_grade"
                value={form.estimated_grade}
                onChange={(e) => setForm({ ...form, estimated_grade: e.target.value })}
                placeholder="e.g. XF45, AU58, BU"
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
            </div>
          )}

          {form.category !== "CARD" && form.category !== "PAPER" && (
            <div className="sm:col-span-2">
              <label htmlFor="scan-transition-variant" className="block text-xs text-slate-400 mb-1">
                Transition Variant (optional)
              </label>
              <select
                id="scan-transition-variant"
                name="transition_variant"
                value={form.transition_variant || ""}
                onChange={(e) => setForm({ ...form, transition_variant: e.target.value })}
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              >
                <option value="">None / Standard</option>
                <option value="COPPER_LARGE_DATE">1982 Copper Large Date (3.11g)</option>
                <option value="COPPER_SMALL_DATE">1982 Copper Small Date (3.11g)</option>
                <option value="ZINC_LARGE_DATE">1982 Zinc Large Date (2.50g)</option>
                <option value="ZINC_SMALL_DATE">1982 Zinc Small Date (2.50g)</option>
                <option value="STEEL">1943 Steel Cent (2.70g magnetic)</option>
                <option value="WAR_SILVER">1942-45 Wartime 35% Silver Nickel (Large P/D/S)</option>
                <option value="CUPRONICKEL">1942 Cupronickel Nickel (0% Ag)</option>
                <option value="SILVER_40">1965-70 40% Silver Kennedy Half</option>
                <option value="SILVER_90">Pre-1965 90% Silver</option>
                <option value="CLAD">Cupronickel Clad</option>
                <option value="WIDE_RIM">1979-P SBA Wide Rim (Near Date)</option>
                <option value="NARROW_RIM">1979-P SBA Narrow Rim</option>
              </select>
            </div>
          )}

          <div className={form.grading_service !== "NONE" ? "sm:col-span-2" : ""}>
            <label htmlFor="scan-serial-number" className="block text-xs text-slate-400 mb-1">
              {geigerSerialRequired
                ? "Item / Banknote / Bar Serial # (Required — stamped on back)"
                : "Item / Banknote / Bar Serial #"}
            </label>
            {geigerSerialRequired && (
              <div
                data-testid="geiger-serial-required-banner"
                role="alert"
                className="mb-2 rounded-xl border border-amber-500/50 bg-amber-500/10 px-3 py-2 text-xs text-amber-200"
              >
                Geiger Silver Bars have a serial number stamped on the back — please record it
                before saving to prevent duplicate scans.
                {!hasReversePhoto && " Attach a back (reverse) photo to capture it automatically."}
              </div>
            )}
            <input
              id="scan-serial-number"
              name="serial_number"
              value={form.serial_number}
              onChange={(e) => setForm({ ...form, serial_number: e.target.value })}
              placeholder={
                geigerSerialRequired
                  ? "Stamped back serial (e.g. A1234567)"
                  : "Note serial # or serialized bar #"
              }
              className={`w-full px-3 py-2 rounded-xl bg-slate-950 text-sm font-mono border ${
                geigerSerialRequired ? "border-amber-500" : "border-slate-800"
              }`}
            />
          </div>
        </div>

        {form.category !== "CARD" && form.category !== "PAPER" && (
          <div className="space-y-3">
            {onExperienceModeChange && (
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] text-slate-400">Experience Mode</span>
                <ExperienceModeSwitcher
                  compact
                  value={experienceMode}
                  onChange={onExperienceModeChange}
                />
              </div>
            )}

            {experienceMode === "BEGINNER" && (() => {
              const callouts = formatBeginnerCallouts({
                title: form.title,
                series: form.series,
                year: form.year,
                denomination: form.denomination,
                metal_type: form.metal_type,
                purity: form.purity,
                mintage: form.mintage,
                is_key_date: form.is_key_date,
                transition_variant: form.transition_variant,
              });
              return (
                <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-3 space-y-2" data-testid="beginner-callouts">
                  {callouts.map((c, idx) => (
                    <div key={`${c.kind}-${idx}`} className="text-xs">
                      <div className="font-semibold text-amber-200">{c.title}</div>
                      <div className="text-slate-300 text-[11px]">{c.body}</div>
                    </div>
                  ))}
                  <details className="text-[11px] text-slate-300">
                    <summary className="cursor-pointer font-semibold text-amber-300">
                      Top-10 PMD False-Alarm Checklist (check before tagging an error)
                    </summary>
                    <ul className="mt-1.5 space-y-1 pl-4 list-disc text-slate-400">
                      {TOP_10_PMD_FALSE_ALARMS.map((item) => (
                        <li key={item.title}>
                          <strong className="text-slate-200">{item.title}:</strong> {item.cue}
                        </li>
                      ))}
                    </ul>
                  </details>
                </div>
              );
            })()}

            <GradingModifiersPanel
            series={form.series}
            title={form.title}
            grade={form.grade || form.photograde_user_grade || form.estimated_grade}
            isSlabbed={form.grading_service !== "NONE"}
            value={{
              strike_designation: form.strike_designation,
              color_designation: form.color_designation,
              cac_sticker: form.cac_sticker,
              slab_stickers: form.slab_stickers,
              eye_appeal_tier: form.eye_appeal_tier,
              slab_generation: form.slab_generation,
              is_details_grade: form.is_details_grade,
              details_reason: form.details_reason,
              surface_problems: form.surface_problems,
            }}
            onChange={(patch) => setForm({ ...form, ...patch })}
          />
          </div>
        )}
      </div>

      {/* 5. Progressive Disclosure: More Details & Reference Specs */}
      <div className="rounded-xl border border-slate-800 bg-slate-950/50 overflow-hidden">
        <button
          type="button"
          aria-expanded={moreDetailsOpen}
          onClick={() => setMoreDetailsOpen((v) => !v)}
          className="w-full flex items-center justify-between gap-2 px-4 py-3 text-left text-xs font-medium text-slate-300 hover:bg-slate-800/40 transition"
        >
          <span className="flex items-center gap-2">
            {moreDetailsOpen ? (
              <ChevronDown className="h-3.5 w-3.5 text-amber-400" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
            )}
            More Details &amp; Reference Specs
          </span>
          <span className="text-[11px] text-slate-500">
            {moreDetailsOpen ? "Hide" : "Series, Mint, Taxonomy, Tags"}
          </span>
        </button>

        {moreDetailsOpen && (
          <div className="border-t border-slate-800 p-4 space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {form.category !== "BAR" && form.category !== "ROUND" && (
                <div>
                  <label htmlFor="scan-series" className="block text-xs text-slate-400 mb-1">
                    Series
                  </label>
                  <input
                    id="scan-series"
                    name="series"
                    value={form.series}
                    onChange={(e) => setForm({ ...form, series: e.target.value })}
                    placeholder={
                      form.category === "CARD"
                        ? "e.g. Base Set, Sun & Moon"
                        : "e.g. Federal Reserve Note, Morgan Dollar"
                    }
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
              )}

              <div>
                <label htmlFor="scan-mint" className="block text-xs text-slate-400 mb-1">
                  {form.category === "CARD"
                    ? "Manufacturer / Publisher"
                    : form.category === "PAPER"
                      ? "Issuing Bank / Printer"
                      : "Mint / Refiner"}
                </label>
                <input
                  id="scan-mint"
                  name="mint_or_refiner"
                  value={form.mint_or_refiner}
                  onChange={(e) => setForm({ ...form, mint_or_refiner: e.target.value })}
                  placeholder={
                    form.category === "CARD"
                      ? "e.g. Nintendo, Topps"
                      : form.category === "PAPER"
                        ? "e.g. BEP, New York Fed"
                        : "e.g. U.S. Mint, Geiger"
                  }
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                />
              </div>

              <div>
                <label htmlFor="scan-purchase-date" className="block text-xs text-slate-400 mb-1">
                  Purchase Date
                </label>
                <input
                  id="scan-purchase-date"
                  name="purchase_date"
                  type="date"
                  value={form.purchase_date}
                  onChange={(e) => setForm({ ...form, purchase_date: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                />
              </div>

              <div>
                <label htmlFor="scan-taxonomy-path" className="block text-xs text-slate-400 mb-1">
                  Taxonomy path
                </label>
                <input
                  id="scan-taxonomy-path"
                  data-testid="taxonomy-path-input"
                  value={form.taxonomy_path}
                  onChange={(e) => setForm({ ...form, taxonomy_path: e.target.value })}
                  placeholder="e.g. Coins/United States"
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                />
              </div>

              <div className="sm:col-span-2">
                <label htmlFor="scan-tags-input" className="block text-xs text-slate-400 mb-1">
                  Tags (comma-separated)
                </label>
                <input
                  id="scan-tags-input"
                  value={form.tagsText}
                  onChange={(e) => setForm({ ...form, tagsText: e.target.value })}
                  placeholder="geiger, star-note, key-date"
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                />
              </div>
            </div>

            {hasEnrichedSpecs && (
              <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-3 space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-amber-300">
                  Enriched reference specs
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
                  <label>
                    <span className="text-slate-400 block mb-1">Mint Mark</span>
                    <input
                      value={form.mint_mark}
                      onChange={(e) => setForm({ ...form, mint_mark: e.target.value })}
                      className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800 font-mono"
                    />
                  </label>
                  <label>
                    <span className="text-slate-400 block mb-1">Mintage</span>
                    <input
                      type="number"
                      value={form.mintage ?? ""}
                      onChange={(e) =>
                        setForm({
                          ...form,
                          mintage: e.target.value ? Number(e.target.value) : null,
                        })
                      }
                      className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800 font-mono"
                    />
                  </label>
                  <label className="flex items-end gap-2 pb-1">
                    <input
                      type="checkbox"
                      checked={form.is_key_date}
                      onChange={(e) => setForm({ ...form, is_key_date: e.target.checked })}
                    />
                    <span className="text-slate-300">Key date</span>
                  </label>
                  <label className="sm:col-span-2">
                    <span className="text-slate-400 block mb-1">Composition</span>
                    <input
                      value={form.composition}
                      onChange={(e) => setForm({ ...form, composition: e.target.value })}
                      className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800"
                    />
                  </label>
                  <label>
                    <span className="text-slate-400 block mb-1">Diameter (mm)</span>
                    <input
                      value={form.diameter_mm ?? ""}
                      onChange={(e) => setForm({ ...form, diameter_mm: e.target.value || null })}
                      className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800 font-mono"
                    />
                  </label>
                  {form.category === "PAPER" && (
                    <label>
                      <span className="text-slate-400 block mb-1">Friedberg #</span>
                      <input
                        value={form.friedberg_number}
                        onChange={(e) => setForm({ ...form, friedberg_number: e.target.value })}
                        className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800 font-mono"
                      />
                    </label>
                  )}
                  <label>
                    <span className="text-slate-400 block mb-1">FS #</span>
                    <input
                      value={form.fs_number || ""}
                      onChange={(e) => setForm({ ...form, fs_number: e.target.value })}
                      placeholder="FS-101"
                      className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800 font-mono"
                    />
                  </label>
                  <label>
                    <span className="text-slate-400 block mb-1">VAM #</span>
                    <input
                      value={form.vam_number || ""}
                      onChange={(e) => setForm({ ...form, vam_number: e.target.value })}
                      placeholder="VAM-14"
                      className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800 font-mono"
                    />
                  </label>
                  <label>
                    <span className="text-slate-400 block mb-1">Overton #</span>
                    <input
                      value={form.overton_number || ""}
                      onChange={(e) => setForm({ ...form, overton_number: e.target.value })}
                      placeholder="O-101"
                      className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800 font-mono"
                    />
                  </label>
                  <label>
                    <span className="text-slate-400 block mb-1">Sheldon #</span>
                    <input
                      value={form.sheldon_number || ""}
                      onChange={(e) => setForm({ ...form, sheldon_number: e.target.value })}
                      placeholder="S-1"
                      className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800 font-mono"
                    />
                  </label>
                  <label>
                    <span className="text-slate-400 block mb-1">CONECA #</span>
                    <input
                      value={form.coneca_number || ""}
                      onChange={(e) => setForm({ ...form, coneca_number: e.target.value })}
                      placeholder="DDO-001"
                      className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800 font-mono"
                    />
                  </label>
                  <label>
                    <span className="text-slate-400 block mb-1">Attribution Status</span>
                    <select
                      value={form.attribution_status || "UNCHECKED"}
                      onChange={(e) => setForm({ ...form, attribution_status: e.target.value })}
                      className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800"
                    >
                      {Object.entries(ATTRIBUTION_STATUS_LABELS).map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    <span className="text-slate-400 block mb-1">Error Classification</span>
                    <select
                      value={form.error_classification || "NONE"}
                      onChange={(e) => setForm({ ...form, error_classification: e.target.value })}
                      className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800"
                    >
                      {Object.entries(ERROR_CLASSIFICATION_LABELS).map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    <span className="text-slate-400 block mb-1">PMD Type</span>
                    <select
                      value={form.pmd_type || "NONE"}
                      onChange={(e) => setForm({ ...form, pmd_type: e.target.value })}
                      className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-800"
                    >
                      {Object.entries(PMD_TYPE_LABELS).map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                {form.variety_candidates.length > 0 && (
                  <div className="text-xs text-slate-300">
                    <span className="text-slate-400">Variety candidates: </span>
                    {form.variety_candidates
                      .map((v) => String(v.title || v.ref_key || "variety"))
                      .join(" · ")}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Deterministic Spot Checks ("Check your coin") */}
      {spotChecks.length > 0 && (
        <section
          aria-label="Check your coin"
          className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 space-y-3"
        >
          {(() => {
            const scanCatalogCode =
              spotChecks.find((c) => c.kind === "VARIETY" && c.catalog_code)?.catalog_code ||
              form.fs_number ||
              form.vam_number ||
              form.overton_number ||
              form.sheldon_number ||
              form.coneca_number;
            const specificOverlay = findSpecificDieMarkerOverlay({
              series: form.series,
              title: form.title,
              year: form.year,
              mintMark: form.mint_mark,
              catalogCode: scanCatalogCode,
            });
            const canTriage = isEligibleForCoinTriage(form);
            return (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0" />
                  <h3 className="text-sm font-semibold text-amber-200">Check your coin</h3>
                  <span className="text-[11px] text-amber-300/80 ml-auto">
                    {spotChecks.length} check{spotChecks.length === 1 ? "" : "s"}
                  </span>
                  {canTriage && (
                    <button
                      type="button"
                      onClick={() => setTriageOpen((o) => !o)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-slate-900 border border-slate-700 hover:border-amber-500/50 text-[11px] font-medium text-slate-200 transition"
                    >
                      <ShieldQuestion className="h-3.5 w-3.5 text-amber-400" />
                      {triageOpen ? "Hide PMD Triage" : "PMD vs Error Triage"}
                    </button>
                  )}
                </div>
                {triageOpen && canTriage && (
                  <PmdTriageWizard
                    seriesHint={form.series || form.title}
                    itemTitle={form.title}
                    knownVarietyTitle={specificOverlay?.title || null}
                    onApplyOutcome={applyTriage}
                    onClose={() => setTriageOpen(false)}
                  />
                )}
                {spotChecks.some((c) => c.kind === "VARIETY") && specificOverlay && (
                  <DieMarkerOverlay
                    overlay={specificOverlay}
                    series={form.series}
                    title={form.title}
                    year={form.year}
                    mintMark={form.mint_mark}
                    catalogCode={scanCatalogCode}
                    obverseImageUrl={obversePreviewUrl}
                    reverseImageUrl={reversePreviewUrl}
                  />
                )}
              </>
            );
          })()}
          <div className="space-y-2.5">
            {spotChecks.map((chk, idx) => (
              <div
                key={`${chk.kind}-${chk.ref_key || chk.title}-${idx}`}
                className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 space-y-1.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold text-slate-100">{chk.title}</span>
                    {chk.key_tier && (
                      <span className="px-1.5 py-0.5 rounded bg-amber-500/20 border border-amber-500/30 text-[10px] font-semibold text-amber-300">
                        {chk.key_tier.replace("_", " ")}
                      </span>
                    )}
                    {chk.catalog_code && (
                      <span className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] font-mono text-slate-300">
                        {chk.catalog_code}
                      </span>
                    )}
                  </div>
                  {chk.kind === "VARIETY" && onConfirmVariety && (
                    <button
                      type="button"
                      onClick={() => onConfirmVariety(chk)}
                      className="px-2.5 py-1 rounded-md bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/40 text-[11px] font-semibold text-amber-200 transition"
                    >
                      Confirm variety
                    </button>
                  )}
                </div>
                <ul className="list-disc pl-4 space-y-0.5 text-xs text-slate-300">
                  {chk.how_to_check.map((line, i) => (
                    <li key={i}>{line}</li>
                  ))}
                </ul>
                {chk.pmd_check && (
                  <p className="text-[11px] text-slate-400">
                    <span className="font-semibold text-slate-300">False-alarm / PMD check:</span>{" "}
                    {chk.pmd_check}
                  </p>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Primary Save CTAs */}
      <div className={onSaveAndScanNext ? "grid grid-cols-1 sm:grid-cols-2 gap-3" : ""}>
        <button
          type="submit"
          disabled={saving}
          className="w-full py-3.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm transition disabled:opacity-50 shadow-lg"
        >
          {saving ? "Saving to Vault..." : "Save Item to Vault"}
        </button>
        {onSaveAndScanNext && (
          <button
            type="button"
            disabled={saving}
            onClick={onSaveAndScanNext}
            className="w-full py-3.5 rounded-xl border border-amber-500/50 bg-amber-500/10 hover:bg-amber-500/20 text-amber-200 font-semibold text-sm transition disabled:opacity-50"
          >
            {saving ? "Saving..." : "Save & Scan Next"}
          </button>
        )}
      </div>
    </form>
  );
}
