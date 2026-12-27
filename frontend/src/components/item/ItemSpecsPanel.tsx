import type { CollectionItem, ValuationHistoryEntry } from "../../lib/api";
import { isBanknoteItem, isCardItem } from "../../lib/format";
import { BanknoteSpecsCard } from "../valuation/BanknoteSpecsCard";
import { CardSpecsCard } from "../valuation/CardSpecsCard";
import { CollectibilityThesisCard } from "../valuation/CollectibilityThesisCard";
import { EstimatedGradeCard } from "../valuation/EstimatedGradeCard";
import { NumismaticSpecsCard } from "../valuation/NumismaticSpecsCard";
import { ValuationBreakdownCard } from "../valuation/ValuationBreakdownCard";

interface ItemSpecsPanelProps {
  item: CollectionItem;
  latestHistory: ValuationHistoryEntry | null;
  canEdit: boolean;
  isSaving: boolean;
  reappraising: boolean;
  mode?: "all" | "valuation" | "specs";
  onReappraise?: () => void;
  onUpdateItem: (patch: Record<string, unknown>) => Promise<unknown>;
}

/**
 * Renders Collector Intelligence (Valuation Breakdown, Collectibility Thesis, Estimated Grade)
 * and category-specific specifications (Card / Banknote / Numismatic).
 */
export function ItemSpecsPanel({
  item,
  latestHistory,
  canEdit,
  isSaving,
  reappraising,
  mode = "all",
  onReappraise,
  onUpdateItem,
}: ItemSpecsPanelProps) {
  const showValuation = mode === "all" || mode === "valuation";
  const showSpecs = mode === "all" || mode === "specs";

  const specsCard = isCardItem(item) ? (
    <CardSpecsCard
      key={`card-specs-${item.id}`}
      item={item}
      isSaving={isSaving}
      onSaveSpecs={
        canEdit
          ? async (patch) => {
              await onUpdateItem(patch);
            }
          : undefined
      }
    />
  ) : isBanknoteItem(item) ? (
    <BanknoteSpecsCard
      key={`banknote-specs-${item.id}`}
      item={item}
      isSaving={isSaving}
      onSaveSpecs={
        canEdit
          ? async (patch) => {
              await onUpdateItem(patch);
            }
          : undefined
      }
    />
  ) : (
    <NumismaticSpecsCard
      key={`numismatic-specs-${item.id}`}
      item={item}
      isSaving={isSaving}
      onSaveSpecs={
        canEdit
          ? async (patch) => {
              await onUpdateItem(patch);
            }
          : undefined
      }
    />
  );

  return (
    <div className={mode === "all" ? "grid grid-cols-1 lg:grid-cols-2 gap-6" : "space-y-6"}>
      {showValuation && (
        <div className="space-y-6">
          <ValuationBreakdownCard
            key={`val-${item.id}`}
            item={item}
            latestHistory={latestHistory}
            onReappraise={canEdit ? onReappraise : undefined}
            reappraising={reappraising}
          />
          <CollectibilityThesisCard key={`thesis-${item.id}`} item={item} />
          <EstimatedGradeCard
            key={`grade-${item.id}`}
            item={item}
            isSaving={isSaving}
            onUpdateItem={canEdit ? onUpdateItem : undefined}
            onSaveGrade={
              canEdit
                ? async (estimated_grade) => {
                    await onUpdateItem({ estimated_grade });
                  }
                : undefined
            }
          />
        </div>
      )}
      {showSpecs && (
        <div className="space-y-6">
          {specsCard}
          {mode === "specs" && (
            <>
              <CollectibilityThesisCard key={`thesis-specs-${item.id}`} item={item} />
              <EstimatedGradeCard
                key={`grade-specs-${item.id}`}
                item={item}
                isSaving={isSaving}
                onUpdateItem={canEdit ? onUpdateItem : undefined}
                onSaveGrade={
                  canEdit
                    ? async (estimated_grade) => {
                        await onUpdateItem({ estimated_grade });
                      }
                    : undefined
                }
              />
            </>
          )}
        </div>
      )}
    </div>
  );
}
