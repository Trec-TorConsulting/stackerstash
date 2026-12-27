import { RotateCcw, SlidersHorizontal, X } from "lucide-react";
import { Modal } from "../Modal";
import {
  ATTRIBUTION_STATUS_LABELS,
  ERROR_CLASSIFICATION_LABELS,
} from "../../lib/attribution";
import {
  CATEGORY_LABELS,
  METAL_LABELS,
  SORT_CATEGORY_LABELS,
  SORT_CATEGORY_ORDER,
} from "../../lib/format";

interface CollectionFilterModalProps {
  open: boolean;
  onClose: () => void;
  sort: string;
  onSortChange: (value: string) => void;
  sortCategory: string;
  onSortCategoryChange: (value: string) => void;
  sortSubcategory: string;
  onSortSubcategoryChange: (value: string) => void;
  subcategoryOptions: string[];
  gradedFilter: string;
  onGradedFilterChange: (value: string) => void;
  category: string;
  onCategoryChange: (value: string) => void;
  containerId: string;
  onContainerIdChange: (value: string) => void;
  flatContainers: Array<{ id: string; label: string }>;
  metalType: string;
  onMetalTypeChange: (value: string) => void;
  status: string;
  onStatusChange: (value: string) => void;
  taxonomyPath: string;
  onTaxonomyPathChange: (value: string) => void;
  fsNumber?: string;
  onFsNumberChange?: (value: string) => void;
  vamNumber?: string;
  onVamNumberChange?: (value: string) => void;
  overtonNumber?: string;
  onOvertonNumberChange?: (value: string) => void;
  sheldonNumber?: string;
  onSheldonNumberChange?: (value: string) => void;
  conecaNumber?: string;
  onConecaNumberChange?: (value: string) => void;
  errorClassification?: string;
  onErrorClassificationChange?: (value: string) => void;
  attributionStatus?: string;
  onAttributionStatusChange?: (value: string) => void;
  hasAttribution?: string;
  onHasAttributionChange?: (value: string) => void;
  physicalAuthStatus?: string;
  onPhysicalAuthStatusChange?: (value: string) => void;
  magneticResponse?: string;
  onMagneticResponseChange?: (value: string) => void;
  strikeDesignation?: string;
  onStrikeDesignationChange?: (value: string) => void;
  colorDesignation?: string;
  onColorDesignationChange?: (value: string) => void;
  isDetailsGrade?: string;
  onIsDetailsGradeChange?: (value: string) => void;
  cacSticker?: string;
  onCacStickerChange?: (value: string) => void;
  keyDateTier?: string;
  onKeyDateTierChange?: (value: string) => void;
  activeFilterCount: number;
  onClearAll: () => void;
}

/**
 * Dedicated Filter & Sort modal for Collection Vault, modeled after the iOS FilterModal.
 */
export function CollectionFilterModal({
  open,
  onClose,
  sort,
  onSortChange,
  sortCategory,
  onSortCategoryChange,
  sortSubcategory,
  onSortSubcategoryChange,
  subcategoryOptions,
  gradedFilter,
  onGradedFilterChange,
  category,
  onCategoryChange,
  containerId,
  onContainerIdChange,
  flatContainers,
  metalType,
  onMetalTypeChange,
  status,
  onStatusChange,
  taxonomyPath,
  onTaxonomyPathChange,
  fsNumber = "",
  onFsNumberChange,
  vamNumber = "",
  onVamNumberChange,
  overtonNumber = "",
  onOvertonNumberChange,
  sheldonNumber = "",
  onSheldonNumberChange,
  conecaNumber = "",
  onConecaNumberChange,
  errorClassification = "",
  onErrorClassificationChange,
  attributionStatus = "",
  onAttributionStatusChange,
  hasAttribution = "",
  onHasAttributionChange,
  physicalAuthStatus = "",
  onPhysicalAuthStatusChange,
  magneticResponse = "",
  onMagneticResponseChange,
  strikeDesignation = "",
  onStrikeDesignationChange,
  colorDesignation = "",
  onColorDesignationChange,
  isDetailsGrade = "",
  onIsDetailsGradeChange,
  cacSticker = "",
  onCacStickerChange,
  keyDateTier = "",
  onKeyDateTierChange,
  activeFilterCount,
  onClearAll,
}: CollectionFilterModalProps) {
  return (
    <Modal
      open={open}
      onClose={onClose}
      ariaLabel="Filter Collection"
      backdropClassName="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm"
      panelClassName="w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl overflow-hidden"
    >
      <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3.5">
        <div className="flex items-center gap-2">
          <SlidersHorizontal className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-slate-100">Filter &amp; Sort</h2>
          {activeFilterCount > 0 && (
            <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-amber-500 px-1.5 text-[11px] font-bold text-slate-950">
              {activeFilterCount}
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close filters"
          className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white transition"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="p-5 space-y-4 max-h-[75vh] overflow-y-auto">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          <div>
            <label htmlFor="collection-sort-order" className="block text-xs text-slate-400 mb-1">
              Sort Order
            </label>
            <select
              id="collection-sort-order"
              name="sort"
              aria-label="Sort items"
              value={sort}
              onChange={(e) => onSortChange(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
            >
              <option value="-created_at">Newest First</option>
              <option value="-market_value_total">Highest Value</option>
              <option value="market_value_total">Lowest Value</option>
              <option value="-melt_value_total">Highest Melt</option>
              <option value="-gain_loss">Best Gain/Loss</option>
              <option value="title">Title A–Z</option>
              <option value="-numeric_grade">Highest Grade (Numeric)</option>
              <option value="numeric_grade">Lowest Grade (Numeric)</option>
              <option value="mintage">Lowest Mintage</option>
              <option value="-mintage">Highest Mintage</option>
              <option value="survival_estimate_ms65">Lowest MS-65 Survival</option>
              <option value="-survival_estimate_ms65">Highest MS-65 Survival</option>
              <option value="fs_number">FS #</option>
              <option value="vam_number">VAM #</option>
              <option value="overton_number">Overton #</option>
              <option value="sheldon_number">Sheldon #</option>
              <option value="attribution_status">Attribution Status</option>
              <option value="-last_verified_at">Recently Verified</option>
              <option value="physical_auth_status">Auth Status</option>
            </select>
          </div>

          <div>
            <label htmlFor="collection-sort-category" className="block text-xs text-slate-400 mb-1">
              Primary Group
            </label>
            <select
              id="collection-sort-category"
              name="sort_category"
              aria-label="Filter by sort category"
              value={sortCategory}
              onChange={(e) => {
                onSortCategoryChange(e.target.value);
                onSortSubcategoryChange("");
              }}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
            >
              <option value="">All Primary Groups</option>
              {SORT_CATEGORY_ORDER.map((k) => (
                <option key={k} value={k}>
                  {SORT_CATEGORY_LABELS[k]}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="collection-sort-subcategory" className="block text-xs text-slate-400 mb-1">
              Sub-Category
            </label>
            <select
              id="collection-sort-subcategory"
              name="sort_subcategory"
              aria-label="Filter by sub-category"
              value={sortSubcategory}
              onChange={(e) => onSortSubcategoryChange(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
            >
              <option value="">All Sub-Categories</option>
              {subcategoryOptions.map((sub) => (
                <option key={sub} value={sub}>
                  {sub}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="collection-graded-filter" className="block text-xs text-slate-400 mb-1">
              Grading
            </label>
            <select
              id="collection-graded-filter"
              name="graded_filter"
              aria-label="Filter by graded status"
              value={gradedFilter}
              onChange={(e) => onGradedFilterChange(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
            >
              <option value="">All Grading</option>
              <option value="true">Graded Only</option>
              <option value="false">Raw / Ungraded</option>
            </select>
          </div>

          <div>
            <label htmlFor="collection-category-filter" className="block text-xs text-slate-400 mb-1">
              Item Type
            </label>
            <select
              id="collection-category-filter"
              aria-label="Filter by category"
              value={category}
              onChange={(e) => onCategoryChange(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
            >
              <option value="">All Raw Item Types</option>
              {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="collection-metal-filter" className="block text-xs text-slate-400 mb-1">
              Metal
            </label>
            <select
              id="collection-metal-filter"
              aria-label="Filter by metal"
              value={metalType}
              onChange={(e) => onMetalTypeChange(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
            >
              <option value="">All Metals</option>
              {Object.entries(METAL_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="collection-container-filter" className="block text-xs text-slate-400 mb-1">
              Container
            </label>
            <select
              id="collection-container-filter"
              aria-label="Filter by container"
              value={containerId}
              onChange={(e) => onContainerIdChange(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
            >
              <option value="">All Containers</option>
              {flatContainers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="collection-status-filter" className="block text-xs text-slate-400 mb-1">
              Status
            </label>
            <select
              id="collection-status-filter"
              aria-label="Filter by status"
              value={status}
              onChange={(e) => onStatusChange(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
            >
              <option value="">All Statuses</option>
              <option value="IN_COLLECTION">In Collection</option>
              <option value="FOR_SALE">For Sale</option>
              <option value="FOR_TRADE">For Trade</option>
              <option value="SOLD">Sold</option>
              <option value="WISHLIST">Wishlist</option>
            </select>
          </div>

          <div className="sm:col-span-2">
            <label htmlFor="collection-taxonomy-filter" className="block text-xs text-slate-400 mb-1">
              Taxonomy Path
            </label>
            <input
              id="collection-taxonomy-filter"
              aria-label="Filter by taxonomy path"
              data-testid="taxonomy-path-filter"
              value={taxonomyPath}
              onChange={(e) => onTaxonomyPathChange(e.target.value)}
              placeholder="e.g. Coins/World"
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
            />
          </div>

          {onFsNumberChange && (
            <>
              <div>
                <label htmlFor="collection-fs-filter" className="block text-xs text-slate-400 mb-1">
                  FS #
                </label>
                <input
                  id="collection-fs-filter"
                  aria-label="Filter by FS number"
                  value={fsNumber}
                  onChange={(e) => onFsNumberChange(e.target.value)}
                  placeholder="e.g. FS-101"
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm font-mono text-slate-100"
                />
              </div>
              <div>
                <label htmlFor="collection-vam-filter" className="block text-xs text-slate-400 mb-1">
                  VAM #
                </label>
                <input
                  id="collection-vam-filter"
                  aria-label="Filter by VAM number"
                  value={vamNumber}
                  onChange={(e) => onVamNumberChange?.(e.target.value)}
                  placeholder="e.g. VAM-14"
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm font-mono text-slate-100"
                />
              </div>
              <div>
                <label htmlFor="collection-overton-filter" className="block text-xs text-slate-400 mb-1">
                  Overton #
                </label>
                <input
                  id="collection-overton-filter"
                  aria-label="Filter by Overton number"
                  value={overtonNumber}
                  onChange={(e) => onOvertonNumberChange?.(e.target.value)}
                  placeholder="e.g. O-101"
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm font-mono text-slate-100"
                />
              </div>
              <div>
                <label htmlFor="collection-sheldon-filter" className="block text-xs text-slate-400 mb-1">
                  Sheldon #
                </label>
                <input
                  id="collection-sheldon-filter"
                  aria-label="Filter by Sheldon number"
                  value={sheldonNumber}
                  onChange={(e) => onSheldonNumberChange?.(e.target.value)}
                  placeholder="e.g. S-1"
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm font-mono text-slate-100"
                />
              </div>
              <div>
                <label htmlFor="collection-coneca-filter" className="block text-xs text-slate-400 mb-1">
                  CONECA #
                </label>
                <input
                  id="collection-coneca-filter"
                  aria-label="Filter by CONECA number"
                  value={conecaNumber}
                  onChange={(e) => onConecaNumberChange?.(e.target.value)}
                  placeholder="e.g. DDO-001"
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm font-mono text-slate-100"
                />
              </div>
              <div>
                <label htmlFor="collection-error-class-filter" className="block text-xs text-slate-400 mb-1">
                  Error Classification
                </label>
                <select
                  id="collection-error-class-filter"
                  aria-label="Filter by error classification"
                  value={errorClassification}
                  onChange={(e) => onErrorClassificationChange?.(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                >
                  <option value="">All Classifications</option>
                  {Object.entries(ERROR_CLASSIFICATION_LABELS).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="collection-attr-status-filter" className="block text-xs text-slate-400 mb-1">
                  Attribution Status
                </label>
                <select
                  id="collection-attr-status-filter"
                  aria-label="Filter by attribution status"
                  value={attributionStatus}
                  onChange={(e) => onAttributionStatusChange?.(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                >
                  <option value="">All Statuses</option>
                  {Object.entries(ATTRIBUTION_STATUS_LABELS).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="collection-has-attr-filter" className="block text-xs text-slate-400 mb-1">
                  Attributed Items
                </label>
                <select
                  id="collection-has-attr-filter"
                  aria-label="Filter by attributed items"
                  value={hasAttribution}
                  onChange={(e) => onHasAttributionChange?.(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                >
                  <option value="">All Items</option>
                  <option value="true">Attributed Only</option>
                  <option value="false">Unattributed Only</option>
                </select>
              </div>
              {onPhysicalAuthStatusChange && (
                <div>
                  <label htmlFor="collection-phys-auth-filter" className="block text-xs text-slate-400 mb-1">
                    Physical Auth Status
                  </label>
                  <select
                    id="collection-phys-auth-filter"
                    aria-label="Filter by physical authentication status"
                    value={physicalAuthStatus}
                    onChange={(e) => onPhysicalAuthStatusChange(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                  >
                    <option value="">All Auth Statuses</option>
                    <option value="PASSED">Passed</option>
                    <option value="WARNING">Warning</option>
                    <option value="FAILED">Failed</option>
                    <option value="UNVERIFIED">Unverified</option>
                  </select>
                </div>
              )}
              {onMagneticResponseChange && (
                <div>
                  <label htmlFor="collection-mag-filter" className="block text-xs text-slate-400 mb-1">
                    Magnetic Response
                  </label>
                  <select
                    id="collection-mag-filter"
                    aria-label="Filter by magnetic response"
                    value={magneticResponse}
                    onChange={(e) => onMagneticResponseChange(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                  >
                    <option value="">All Responses</option>
                    <option value="NON_MAGNETIC">Non-Magnetic</option>
                    <option value="DIAMAGNETIC_SLIDE">Diamagnetic Slide</option>
                    <option value="WEAKLY_MAGNETIC">Weakly Magnetic</option>
                    <option value="STRONGLY_MAGNETIC">Strongly Magnetic</option>
                  </select>
                </div>
              )}
              {onStrikeDesignationChange && (
                <div>
                  <label htmlFor="collection-strike-filter" className="block text-xs text-slate-400 mb-1">
                    Strike Designation
                  </label>
                  <select
                    id="collection-strike-filter"
                    aria-label="Filter by strike designation"
                    value={strikeDesignation}
                    onChange={(e) => onStrikeDesignationChange(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                  >
                    <option value="">All Strikes</option>
                    <option value="FS">FS (Full Steps)</option>
                    <option value="FB">FB (Full Bands)</option>
                    <option value="FSB">FSB (Full Split Bands)</option>
                    <option value="FBL">FBL (Full Bell Lines)</option>
                    <option value="FH">FH (Full Head)</option>
                    <option value="DMPL">DMPL</option>
                    <option value="DPL">DPL</option>
                    <option value="PL">PL</option>
                    <option value="CAM">CAM</option>
                    <option value="DCAM">DCAM</option>
                    <option value="UCAM">UCAM</option>
                  </select>
                </div>
              )}
              {onColorDesignationChange && (
                <div>
                  <label htmlFor="collection-color-filter" className="block text-xs text-slate-400 mb-1">
                    Copper Color
                  </label>
                  <select
                    id="collection-color-filter"
                    aria-label="Filter by copper color"
                    value={colorDesignation}
                    onChange={(e) => onColorDesignationChange(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                  >
                    <option value="">All Colors</option>
                    <option value="RD">RD (Red)</option>
                    <option value="RB">RB (Red-Brown)</option>
                    <option value="BN">BN (Brown)</option>
                  </select>
                </div>
              )}
              {onIsDetailsGradeChange && (
                <div>
                  <label htmlFor="collection-details-filter" className="block text-xs text-slate-400 mb-1">
                    Details / Problem Flag
                  </label>
                  <select
                    id="collection-details-filter"
                    aria-label="Filter by Details or problem coin flag"
                    value={isDetailsGrade}
                    onChange={(e) => onIsDetailsGradeChange(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                  >
                    <option value="">All Items</option>
                    <option value="true">Details / Problem Only</option>
                    <option value="false">Straight Grade Only</option>
                  </select>
                </div>
              )}
              {onCacStickerChange && (
                <div>
                  <label htmlFor="collection-cac-filter" className="block text-xs text-slate-400 mb-1">
                    CAC Sticker
                  </label>
                  <select
                    id="collection-cac-filter"
                    aria-label="Filter by CAC sticker"
                    value={cacSticker}
                    onChange={(e) => onCacStickerChange(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                  >
                    <option value="">All Items</option>
                    <option value="GREEN">CAC Green Bean</option>
                    <option value="GOLD">CAC Gold Bean</option>
                  </select>
                </div>
              )}
              {onKeyDateTierChange && (
                <div>
                  <label htmlFor="collection-key-tier-filter" className="block text-xs text-slate-400 mb-1">
                    Rarity Tier
                  </label>
                  <select
                    id="collection-key-tier-filter"
                    aria-label="Filter by key date tier"
                    value={keyDateTier}
                    onChange={(e) => onKeyDateTierChange(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
                  >
                    <option value="">All Tiers</option>
                    <option value="KEY_DATE">Key Date</option>
                    <option value="SEMI_KEY">Semi-Key</option>
                    <option value="CONDITIONAL_RARITY">Conditional Rarity</option>
                    <option value="COMMON">Common</option>
                  </select>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      <div className="flex items-center justify-between border-t border-slate-800 px-5 py-3.5 bg-slate-950/60">
        <button
          type="button"
          onClick={onClearAll}
          disabled={activeFilterCount === 0}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-300 hover:text-amber-300 disabled:opacity-40 transition"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Clear Filters
        </button>
        <button
          type="button"
          onClick={onClose}
          className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold transition"
        >
          Done
        </button>
      </div>
    </Modal>
  );
}
