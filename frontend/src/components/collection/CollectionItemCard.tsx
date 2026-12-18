import { CheckSquare, Square } from "lucide-react";
import { Link } from "react-router-dom";
import type { CollectionItem } from "../../lib/api";
import { CATEGORY_LABELS, METAL_BADGE_COLORS, formatEnteredWeight, formatUsd } from "../../lib/format";
import { usePrivacyBlur } from "../../lib/privacyBlur";
import { SignedImage } from "../SignedImage";
import { getValuationFreshness } from "../valuation/ValuationBreakdownCard";

interface CollectionItemCardProps {
  item: CollectionItem;
  isSelected: boolean;
  canEdit: boolean;
  eagerImages?: boolean;
  onToggleSelect: (id: string) => void;
  onRefreshUrl?: () => void;
}

export function CollectionItemCard({
  item,
  isSelected,
  canEdit,
  eagerImages = false,
  onToggleSelect,
  onRefreshUrl,
}: CollectionItemCardProps) {
  const { maskMoney, maskLocation } = usePrivacyBlur();
  const isGraded =
    item.is_graded ??
    (item.category === "SLAB" || (item.grading_service && item.grading_service !== "NONE"));
  const aspectClass =
    item.category === "CARD" || isGraded
      ? "aspect-[2.5/3.5]"
      : item.category === "PAPER"
        ? "aspect-[3/2]"
        : "aspect-square";

  const freshness = getValuationFreshness(item.valued_at);
  const photoUrl = item.primary_thumbnail_url || item.primary_photo_url;

  return (
    <article
      className={`print-avoid-break group relative rounded-2xl bg-slate-900 border overflow-hidden transition flex flex-col ${
        isSelected
          ? "border-amber-400 ring-1 ring-amber-400/50"
          : "border-slate-800 hover:border-amber-500/40"
      }`}
    >
      {canEdit && (
        <button
          type="button"
          aria-pressed={isSelected}
          aria-label={`Select ${item.title}`}
          onClick={() => onToggleSelect(item.id)}
          className={`no-print absolute top-2 right-2 z-10 min-h-[44px] min-w-[44px] md:min-h-0 md:min-w-0 p-1.5 md:p-1 rounded-lg border flex items-center justify-center transition ${
            isSelected
              ? "bg-amber-500 border-amber-400 text-slate-950"
              : "bg-slate-950/80 border-slate-700 text-slate-300 opacity-100 md:opacity-0 md:group-hover:opacity-100 md:focus:opacity-100"
          }`}
        >
          {isSelected ? <CheckSquare className="h-4 w-4" /> : <Square className="h-4 w-4" />}
        </button>
      )}
      <Link
        to={`/items/${item.id}`}
        className="flex-1 flex flex-col focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-400 rounded-2xl"
      >
      <div
        className={`${aspectClass} bg-gradient-to-b from-slate-900 via-slate-900/90 to-slate-950 border-b border-slate-800/80 relative overflow-hidden flex items-center justify-center`}
      >
        {photoUrl ? (
          <SignedImage
            src={photoUrl}
            variants={item.primary_variants}
            placeholder={item.primary_placeholder}
            sizes="(min-width:1280px) 20vw, (min-width:1024px) 25vw, (min-width:640px) 33vw, 50vw"
            width={320}
            height={320}
            cacheKey={`collection:${item.id}`}
            onRefreshUrl={onRefreshUrl}
            alt={item.title}
            loading={eagerImages ? "eager" : "lazy"}
            decoding="async"
            className="h-full w-full object-contain p-2 group-hover:scale-105 transition duration-300"
          />
        ) : (
          <span className="text-xs uppercase tracking-widest text-slate-400">
            {CATEGORY_LABELS[item.category]}
          </span>
        )}
        <div className="absolute top-2.5 left-2.5 right-10 flex flex-wrap items-center gap-1">
          <span
            className={`text-[11px] font-medium px-2 py-0.5 rounded-full border ${
              METAL_BADGE_COLORS[item.metal_type] || METAL_BADGE_COLORS.NONE
            }`}
          >
            {item.metal_type !== "NONE" ? item.metal_type : CATEGORY_LABELS[item.category]}
          </span>
          {item.quantity > 1 && (
            <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-slate-950/90 border border-slate-700 text-slate-200">
              x{item.quantity}
            </span>
          )}
        </div>
      </div>
      <div className="p-3.5 flex-1 flex flex-col justify-between gap-2">
        <div>
          <h3 className="font-semibold text-sm text-slate-100 line-clamp-1 group-hover:text-amber-300 transition">
            {item.title}
          </h3>
          {formatEnteredWeight(item) && (
            <p className="text-[11px] text-slate-400 mt-0.5" data-testid="item-weight">
              {formatEnteredWeight(item)}
            </p>
          )}
          <div className="text-xs text-slate-400 mt-0.5 flex flex-wrap items-center gap-1.5">
            {item.year && <span>{item.year}</span>}
            {isGraded && (
              <span className="px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 text-[10px]">
                Graded
              </span>
            )}
            {item.grading_service !== "NONE" && (
              <span className="text-amber-300/90 font-mono">
                {item.grading_service} {item.grade}
              </span>
            )}
            {item.container_name && (
              <span className="text-slate-400">• {maskLocation(item.container_name)}</span>
            )}
          </div>
        </div>
        <div className="pt-2 border-t border-slate-800/70 flex items-end justify-between text-xs">
          <div>
            <span className="text-slate-400 block text-[10px]">Market Value</span>
            <span className="font-mono font-semibold text-amber-300 text-sm">
              {maskMoney(formatUsd(item.total_market_value))}
            </span>
          </div>
          <div className="text-right">
            <span
              className={`block text-[10px] ${
                freshness.isStale ? "text-amber-400" : "text-slate-400"
              }`}
            >
              {freshness.isStale ? freshness.label : "Melt Value"}
            </span>
            <span className="font-mono text-slate-300">
              {item.melt_incomplete ? "Melt incomplete" : maskMoney(formatUsd(item.total_melt_value))}
            </span>
          </div>
        </div>
      </div>
      </Link>
    </article>
  );
}
