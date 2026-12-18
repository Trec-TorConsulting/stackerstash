from django.contrib import admin

from .models import (
    FxRateSnapshot,
    LocalPriceEntry,
    LocalPriceHistory,
    SpotPriceSnapshot,
    ValuationHistory,
    VaultAllocationTarget,
    VaultValuationSnapshot,
)


@admin.register(SpotPriceSnapshot)
class SpotPriceSnapshotAdmin(admin.ModelAdmin):
    list_display = ("metal_type", "price_usd_per_troy_oz", "source", "fetched_at")
    list_filter = ("metal_type", "source")


@admin.register(ValuationHistory)
class ValuationHistoryAdmin(admin.ModelAdmin):
    list_display = ("item", "market_value_unit", "melt_value_unit", "source", "is_estimate", "recorded_at")
    list_filter = ("source", "is_estimate")



@admin.register(FxRateSnapshot)
class FxRateSnapshotAdmin(admin.ModelAdmin):
    list_display = ("base", "quote", "rate", "source", "fetched_at")
    list_filter = ("quote", "source")


@admin.register(VaultValuationSnapshot)
class VaultValuationSnapshotAdmin(admin.ModelAdmin):
    list_display = ("workspace", "snapshot_date", "total_market_value", "total_melt_value", "total_cost_basis")
    list_filter = ("snapshot_date",)


@admin.register(VaultAllocationTarget)
class VaultAllocationTargetAdmin(admin.ModelAdmin):
    list_display = ("workspace", "updated_at")


@admin.register(LocalPriceEntry)
class LocalPriceEntryAdmin(admin.ModelAdmin):
    list_display = (
        "canonical_key",
        "asset_class",
        "grading_tier",
        "grade_bucket",
        "source_name",
        "pricing_basis",
        "mid_usd",
        "as_of_date",
        "is_active",
    )
    list_filter = ("asset_class", "source_name", "pricing_basis", "as_of_date", "is_active")
    search_fields = ("canonical_key", "source_name", "finish_or_designation")


@admin.register(LocalPriceHistory)
class LocalPriceHistoryAdmin(admin.ModelAdmin):
    list_display = ("canonical_key", "grade_bucket", "source_name", "as_of_date", "mid_usd")
    list_filter = ("source_name", "pricing_basis", "as_of_date")
    search_fields = ("canonical_key", "source_name")
