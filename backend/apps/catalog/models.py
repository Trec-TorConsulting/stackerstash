from __future__ import annotations

import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import models, transaction
from django.db.models.functions import Lower
from django.db.models.signals import post_delete
from django.dispatch import receiver

from apps.accounts.models import Workspace

TROY_OZ_GRAMS = Decimal("31.1034768")
AVDP_OZ_GRAMS = Decimal("28.349523125")
KG_GRAMS = Decimal("1000")


BULLION_METALS = frozenset({"GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER"})


def compute_fine_troy_oz(
    weight_value: Decimal | float | int | str | None,
    weight_unit: str,
    purity: Decimal | float | int | str | None,
    metal_type: str,
) -> Decimal:
    """Normalize any weight unit and purity into fine troy ounces."""
    if metal_type not in BULLION_METALS or weight_value is None:
        return Decimal("0.000000")
    dec_weight = weight_value if isinstance(weight_value, Decimal) else Decimal(str(weight_value))
    if dec_weight <= 0:
        return Decimal("0.000000")

    if purity is not None:
        dec_purity = purity if isinstance(purity, Decimal) else Decimal(str(purity))
        effective_purity = dec_purity if dec_purity > 0 else Decimal("1.000000")
    else:
        effective_purity = Decimal("1.000000")

    if weight_unit == "OZ_T":
        troy_oz = dec_weight
    elif weight_unit == "G":
        troy_oz = dec_weight / TROY_OZ_GRAMS
    elif weight_unit == "KG":
        troy_oz = (dec_weight * KG_GRAMS) / TROY_OZ_GRAMS
    elif weight_unit == "OZ_AVDP":
        troy_oz = (dec_weight * AVDP_OZ_GRAMS) / TROY_OZ_GRAMS
    else:
        troy_oz = Decimal("0")

    fine = troy_oz * effective_purity
    return fine.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


def backfill_fine_troy_ounces() -> int:
    """Recompute fine weight from a stored weight or gross grams. Never guess from a title."""
    from django.db.models import Q

    updated = 0
    qs = CollectionItem.objects.filter(Q(weight_value__gt=0) | Q(gross_weight_grams__gt=0))
    for item in qs.iterator(chunk_size=200):
        before = item.fine_troy_oz
        item.save()
        if item.fine_troy_oz != before:
            updated += 1
    return updated


class Container(models.Model):
    """Hierarchical physical storage container (Safe -> Box -> Tube / Binder)."""

    class ContainerType(models.TextChoices):
        SAFE = "SAFE", "Safe / Vault"
        BOX = "BOX", "Monster Box / Storage Box"
        TUBE = "TUBE", "Coin Tube"
        BINDER = "BINDER", "Binder / Album"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="containers"
    )
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="children",
    )
    name = models.CharField(max_length=120)
    container_type = models.CharField(
        max_length=16, choices=ContainerType.choices, default=ContainerType.BOX
    )
    location_notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.get_container_type_display()})"


class TaxonomyNode(models.Model):
    """Canonical hierarchical collectible taxonomy node (Main / Sub / deeper)."""

    class Kind(models.TextChoices):
        MAIN = "MAIN", "Main"
        BRANCH = "BRANCH", "Branch"
        LEAF = "LEAF", "Leaf"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="children",
    )
    slug = models.SlugField(max_length=80)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.BRANCH)
    path = models.CharField(max_length=512, unique=True, db_index=True)
    sort_key = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["path"]
        indexes = [
            models.Index(fields=["parent", "slug"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["parent", "slug"],
                name="uniq_taxonomy_parent_slug",
            ),
        ]

    def __str__(self) -> str:
        return self.path


class CollectionItem(models.Model):
    """Unified polymorphic record for coins, paper currency, bars, rounds, slabs, and flips."""

    class Category(models.TextChoices):
        COIN = "COIN", "Coin"
        PAPER = "PAPER", "Paper Currency"
        BAR = "BAR", "Bar / Ingot"
        ROUND = "ROUND", "Round"
        CARD = "CARD", "Trading Card"
        SLAB = "SLAB", "Graded Slab"
        FLIPPER = "FLIPPER", "Coin Flip / Holder"
        OTHER = "OTHER", "Other Collectible"

    class SortCategory(models.TextChoices):
        COIN = "COIN", "Coins"
        PAPER = "PAPER", "Paper Currency"
        BAR = "BAR", "Bars / Ingots"
        ROUND = "ROUND", "Rounds"
        CARD = "CARD", "Trading Cards"
        OTHER = "OTHER", "Other"

    class MetalType(models.TextChoices):
        NONE = "NONE", "None / Non-Bullion"
        GOLD = "GOLD", "Gold (Au)"
        SILVER = "SILVER", "Silver (Ag)"
        PLATINUM = "PLATINUM", "Platinum (Pt)"
        PALLADIUM = "PALLADIUM", "Palladium (Pd)"
        COPPER = "COPPER", "Copper (Cu)"
        CLAD = "CLAD", "Copper-Nickel Clad"
        NICKEL = "NICKEL", "Nickel (Ni)"
        BRONZE = "BRONZE", "Bronze"
        BRASS = "BRASS", "Brass"
        TITANIUM = "TITANIUM", "Titanium (Ti)"
        STEEL = "STEEL", "Steel"
        ZINC = "ZINC", "Zinc (Zn)"
        ALUMINUM = "ALUMINUM", "Aluminum (Al)"

    class WeightUnit(models.TextChoices):
        OZ_T = "OZ_T", "Troy Ounces (ozt)"
        G = "G", "Grams (g)"
        KG = "KG", "Kilograms (kg)"
        OZ_AVDP = "OZ_AVDP", "Avoirdupois Ounces (oz)"

    class GradingService(models.TextChoices):
        NONE = "NONE", "Raw / Ungraded"
        PCGS = "PCGS", "PCGS"
        NGC = "NGC", "NGC"
        PMG = "PMG", "PMG"
        PCGS_BANKNOTE = "PCGS_BANKNOTE", "PCGS Banknote"
        CACG = "CACG", "CACG"
        ANACS = "ANACS", "ANACS"
        ICG = "ICG", "ICG"
        SEGS = "SEGS", "SEGS"
        PSA = "PSA", "PSA"
        BGS = "BGS", "BGS"
        CGC = "CGC", "CGC"
        SGC = "SGC", "SGC"
        TAG = "TAG", "TAG"
        OTHER = "OTHER", "Other"

    CARD_GRADING_SERVICES = frozenset({
        GradingService.PSA,
        GradingService.BGS,
        GradingService.CGC,
        GradingService.SGC,
        GradingService.TAG,
    })

    class Status(models.TextChoices):
        IN_COLLECTION = "IN_COLLECTION", "In Collection"
        FOR_SALE = "FOR_SALE", "For Sale"
        FOR_TRADE = "FOR_TRADE", "For Trade"
        SOLD = "SOLD", "Sold"
        WISHLIST = "WISHLIST", "Wishlist"

    class OwnershipType(models.TextChoices):
        OWNED = "OWNED", "Owned Inventory"
        CONSIGNED_IN = "CONSIGNED_IN", "Consigned In (Not Owned)"
        MEMO_OUT = "MEMO_OUT", "Memo Out (On Approval)"

    class ValuationSource(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        SPOT_MELT = "SPOT_MELT", "Live Spot Melt"
        PCGS = "PCGS", "PCGS Price Guide"
        GREYSHEET = "GREYSHEET", "Greysheet CDN"
        NUMISMEDIA = "NUMISMEDIA", "NumisMedia FMV"
        COMPS = "COMPS", "Realized Sold Comps"
        LOCAL_GUIDE = "LOCAL_GUIDE", "Local Pricing Registry"
        AI_ESTIMATE = "AI_ESTIMATE", "AI Estimate"

    class ValuationConfidence(models.TextChoices):
        HIGH = "HIGH", "High"
        MEDIUM = "MEDIUM", "Medium"
        LOW = "LOW", "Low"

    class CollectibilityTier(models.TextChoices):
        BULLION = "BULLION", "Bullion / Melt-Driven"
        SEMI_NUMISMATIC = "SEMI_NUMISMATIC", "Semi-Numismatic"
        KEY_DATE_COLLECTIBLE = "KEY_DATE_COLLECTIBLE", "Key Date / Scarce"
        NUMISMATIC = "NUMISMATIC", "Numismatic Collectible"

    class IntakeSource(models.TextChoices):
        CAMERA = "CAMERA", "Guided Camera"
        UPLOAD = "UPLOAD", "File Upload"
        CSV = "CSV", "CSV / Bulk Import"
        MANUAL = "MANUAL", "Manual Entry"

    class CertVerificationStatus(models.TextChoices):
        VERIFIED = "VERIFIED", "Verified"
        NOT_FOUND = "NOT_FOUND", "Not Found"
        MISMATCH = "MISMATCH", "Mismatch"
        UNVERIFIED = "UNVERIFIED", "Unverified"

    class PhotoVerificationStatus(models.TextChoices):
        NONE = "NONE", "Not Checked"
        VERIFIED = "VERIFIED", "Verified Physical Photo"
        FLAGGED = "FLAGGED", "Flagged / Needs Review"
        OVERRIDDEN = "OVERRIDDEN", "User Overridden"

    class AttributionStatus(models.TextChoices):
        UNCHECKED = "UNCHECKED", "Unchecked"
        CONFIRMED = "CONFIRMED", "Confirmed Variety/Error"
        PMD_RULED_OUT = "PMD_RULED_OUT", "Ruled Out (PMD)"
        NEEDS_REVIEW = "NEEDS_REVIEW", "Needs Review"

    class ErrorClassification(models.TextChoices):
        NONE = "NONE", "None"
        DIE_VARIETY = "DIE_VARIETY", "Die Variety"
        PLANCHET_ERROR = "PLANCHET_ERROR", "Planchet Error"
        STRIKING_ERROR = "STRIKING_ERROR", "Striking Error"
        DIE_ERROR = "DIE_ERROR", "Die Error"
        PMD = "PMD", "Post-Mint Damage"

    class PmdType(models.TextChoices):
        NONE = "NONE", "None"
        MACHINE_DOUBLING = "MACHINE_DOUBLING", "Machine / Strike Doubling"
        DRYER_COIN = "DRYER_COIN", "Dryer Coin"
        VISE_JOB = "VISE_JOB", "Vise Job / Squeeze"
        PLATING_BLISTER = "PLATING_BLISTER", "Zinc Plating Blister"
        DIE_DETERIORATION = "DIE_DETERIORATION", "Die Deterioration Doubling"
        ACID_CORROSION = "ACID_CORROSION", "Acid / Environmental Corrosion"
        SPOONED_EDGE = "SPOONED_EDGE", "Spooned / Hammered Edge"
        POST_MINT_PLATED = "POST_MINT_PLATED", "Post-Mint Plated / Altered Metal"
        ALTERED_DATE_MINTMARK = "ALTERED_DATE_MINTMARK", "Altered Date or Mintmark"
        OTHER_PMD = "OTHER_PMD", "Other Post-Mint Damage"

    class PhysicalAuthStatus(models.TextChoices):
        UNVERIFIED = "UNVERIFIED", "Unverified"
        PASSED = "PASSED", "Passed"
        WARNING = "WARNING", "Warning"
        FAILED = "FAILED", "Failed"

    class MagneticResponse(models.TextChoices):
        UNKNOWN = "UNKNOWN", "Unknown"
        NON_MAGNETIC = "NON_MAGNETIC", "Non-Magnetic"
        DIAMAGNETIC_SLIDE = "DIAMAGNETIC_SLIDE", "Diamagnetic Slide (Silver/Gold)"
        WEAKLY_MAGNETIC = "WEAKLY_MAGNETIC", "Weakly Magnetic"
        STRONGLY_MAGNETIC = "STRONGLY_MAGNETIC", "Strongly Magnetic"

    class StrikeDesignation(models.TextChoices):
        NONE = "NONE", "None"
        FS = "FS", "Full Steps (FS)"
        FB = "FB", "Full Bands (FB)"
        FSB = "FSB", "Full Split Bands (FSB)"
        FBL = "FBL", "Full Bell Lines (FBL)"
        FH = "FH", "Full Head (FH)"
        DMPL = "DMPL", "Deep Mirror Prooflike (DMPL)"
        DPL = "DPL", "Deep Prooflike (DPL)"
        PL = "PL", "Prooflike (PL)"
        CAM = "CAM", "Cameo (CAM)"
        DCAM = "DCAM", "Deep Cameo (DCAM)"
        UCAM = "UCAM", "Ultra Cameo (UCAM)"

    class ColorDesignation(models.TextChoices):
        NONE = "NONE", "None"
        RD = "RD", "Red (RD)"
        RB = "RB", "Red-Brown (RB)"
        BN = "BN", "Brown (BN)"

    class DetailsReason(models.TextChoices):
        NONE = "NONE", "None"
        CLEANED = "CLEANED", "Cleaned"
        SCRATCHED = "SCRATCHED", "Scratched"
        ENVIRONMENTAL_DAMAGE = "ENVIRONMENTAL_DAMAGE", "Environmental Damage"
        WHIZZED = "WHIZZED", "Whizzed"
        TOOLED = "TOOLED", "Tooled"
        BENT = "BENT", "Bent"
        HOLED = "HOLED", "Holed"
        PLUGGED = "PLUGGED", "Plugged"
        QUESTIONABLE_COLOR = "QUESTIONABLE_COLOR", "Questionable Color"
        ALTERED_SURFACES = "ALTERED_SURFACES", "Altered Surfaces"
        CORROSION = "CORROSION", "Corrosion"
        DAMAGED = "DAMAGED", "Damaged"
        GENUINE = "GENUINE", "Genuine (No Numeric Grade)"

    class CacSticker(models.TextChoices):
        NONE = "NONE", "None"
        GREEN = "GREEN", "CAC Green Bean"
        GOLD = "GOLD", "CAC Gold Bean"

    class EyeAppealTier(models.TextChoices):
        UNRATED = "UNRATED", "Unrated"
        BELOW_AVG = "BELOW_AVG", "Below Average"
        AVERAGE = "AVERAGE", "Average"
        ABOVE_AVG = "ABOVE_AVG", "Above Average"
        PREMIUM = "PREMIUM", "Premium / Monster"

    class KeyDateTier(models.TextChoices):
        COMMON = "COMMON", "Common"
        SEMI_KEY = "SEMI_KEY", "Semi-Key"
        KEY_DATE = "KEY_DATE", "Key Date"
        CONDITIONAL_RARITY = "CONDITIONAL_RARITY", "Conditional Rarity"

    class StarNoteRarityTier(models.TextChoices):
        NONE = "NONE", "None"
        COMMON = "COMMON", "Common"
        SEMI_SCARCE = "SEMI_SCARCE", "Semi-Scarce"
        SCARCE = "SCARCE", "Scarce"
        RARE = "RARE", "Rare"

    class PaperQualityDesignation(models.TextChoices):
        NONE = "NONE", "None"
        EPQ = "EPQ", "EPQ (PMG)"
        PPQ = "PPQ", "PPQ (PCGS Banknote)"

    class RefinerAccreditation(models.TextChoices):
        NONE = "NONE", "None"
        LBMA_GD = "LBMA_GD", "LBMA Good Delivery"
        SOVEREIGN = "SOVEREIGN", "Sovereign Mint"
        BOUTIQUE = "BOUTIQUE", "Boutique / Private Refiner"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="items"
    )
    container = models.ForeignKey(
        Container,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="items",
    )

    category = models.CharField(max_length=16, choices=Category.choices, default=Category.COIN)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.IN_COLLECTION
    )
    ownership_type = models.CharField(
        max_length=16, choices=OwnershipType.choices, default=OwnershipType.OWNED
    )
    # Secondhand-dealer police hold: sale / POS checkout / marketplace export blocked until this moment.
    hold_until = models.DateTimeField(null=True, blank=True)
    title = models.CharField(max_length=200)
    country = models.CharField(max_length=100, blank=True, default="")
    year = models.CharField(max_length=32, blank=True, default="")
    mint_or_refiner = models.CharField(max_length=120, blank=True, default="")
    denomination = models.CharField(max_length=64, blank=True, default="")
    series = models.CharField(max_length=120, blank=True, default="")
    quantity = models.PositiveIntegerField(default=1)

    # Bullion & Melt
    metal_type = models.CharField(
        max_length=16, choices=MetalType.choices, default=MetalType.NONE
    )
    weight_value = models.DecimalField(max_digits=14, decimal_places=6, default=Decimal("0"))
    weight_unit = models.CharField(
        max_length=12, choices=WeightUnit.choices, default=WeightUnit.OZ_T
    )
    purity = models.DecimalField(max_digits=7, decimal_places=6, default=Decimal("0.999000"))
    fine_troy_oz = models.DecimalField(
        max_digits=14, decimal_places=6, default=Decimal("0.000000")
    )

    # Grading, Certs & Serials
    grading_service = models.CharField(
        max_length=20, choices=GradingService.choices, default=GradingService.NONE
    )
    cert_number = models.CharField(max_length=64, blank=True, default="", db_index=True)
    cert_verification_status = models.CharField(
        max_length=16, choices=CertVerificationStatus.choices, blank=True, default=""
    )
    cert_verified_at = models.DateTimeField(null=True, blank=True)
    cert_verification_source = models.CharField(max_length=64, blank=True, default="")
    cert_verification_url = models.CharField(max_length=512, blank=True, default="")
    grade = models.CharField(max_length=32, blank=True, default="")
    numeric_grade = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    photograde_user_grade = models.CharField(max_length=32, blank=True, default="")
    strike_designation = models.CharField(
        max_length=12,
        choices=StrikeDesignation.choices,
        default=StrikeDesignation.NONE,
    )
    color_designation = models.CharField(
        max_length=8,
        choices=ColorDesignation.choices,
        default=ColorDesignation.NONE,
    )
    is_details_grade = models.BooleanField(default=False)
    details_reason = models.CharField(
        max_length=24,
        choices=DetailsReason.choices,
        default=DetailsReason.NONE,
    )
    surface_problems = models.JSONField(default=list, blank=True)
    cac_sticker = models.CharField(
        max_length=8,
        choices=CacSticker.choices,
        default=CacSticker.NONE,
    )
    slab_stickers = models.JSONField(default=list, blank=True)
    eye_appeal_tier = models.CharField(
        max_length=12,
        choices=EyeAppealTier.choices,
        default=EyeAppealTier.UNRATED,
    )
    slab_generation = models.CharField(max_length=32, blank=True, default="")
    slab_designation = models.CharField(max_length=120, blank=True, default="")
    estimated_grade = models.CharField(max_length=32, blank=True, default="")
    estimated_grade_range = models.CharField(max_length=32, blank=True, default="")
    estimated_grade_rationale = models.TextField(blank=True, default="")
    grading_upside_usd = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    ai_confidence = models.FloatField(null=True, blank=True)
    ai_enrichment_pending = models.BooleanField(default=False, db_index=True)
    ai_enrichment_attempts = models.PositiveSmallIntegerField(default=0)
    ai_enrichment_last_error = models.TextField(blank=True, default="")
    ai_enqueued_at = models.DateTimeField(null=True, blank=True)
    serial_number = models.CharField(max_length=64, blank=True, default="", db_index=True)

    # Cost Basis & Disposition
    purchase_price = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    purchase_date = models.DateField(null=True, blank=True)
    vendor = models.CharField(max_length=120, blank=True, default="")
    sold_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    sold_date = models.DateField(null=True, blank=True)

    # Cached Valuation (per unit; multiply by quantity for lot total)
    melt_value_unit = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    market_value_unit = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    market_value_low = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    market_value_high = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    buyback_spread_pct = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    valuation_source = models.CharField(
        max_length=20, choices=ValuationSource.choices, default=ValuationSource.MANUAL
    )
    valuation_confidence = models.CharField(
        max_length=12, choices=ValuationConfidence.choices, blank=True, default=""
    )
    collectibility_tier = models.CharField(
        max_length=24, choices=CollectibilityTier.choices, blank=True, default=""
    )
    hold_outlook = models.TextField(blank=True, default="")
    valuation_drivers = models.JSONField(default=list, blank=True)
    is_estimate = models.BooleanField(default=False)
    valued_at = models.DateTimeField(null=True, blank=True)

    # Numismatic & Physical Specifications
    static_ref_key = models.CharField(max_length=120, blank=True, default="")
    canonical_issue_id = models.CharField(max_length=40, blank=True, default="", db_index=True)
    canonical_type_id = models.CharField(max_length=40, blank=True, default="", db_index=True)
    mint_mark = models.CharField(max_length=16, blank=True, default="")
    mintage = models.PositiveBigIntegerField(null=True, blank=True)
    is_key_date = models.BooleanField(default=False)
    key_date_tier = models.CharField(
        max_length=20,
        choices=KeyDateTier.choices,
        default=KeyDateTier.COMMON,
    )
    survival_estimate_total = models.PositiveBigIntegerField(null=True, blank=True)
    survival_estimate_ms65 = models.PositiveBigIntegerField(null=True, blank=True)
    cert_population = models.PositiveIntegerField(null=True, blank=True)
    cert_population_higher = models.PositiveIntegerField(null=True, blank=True)
    transition_variant = models.CharField(max_length=48, blank=True, default="")
    variety = models.CharField(max_length=120, blank=True, default="")
    vam_number = models.CharField(max_length=32, blank=True, default="")
    fs_number = models.CharField(max_length=32, blank=True, default="")
    breen_number = models.CharField(max_length=32, blank=True, default="")
    overton_number = models.CharField(max_length=32, blank=True, default="")
    sheldon_number = models.CharField(max_length=32, blank=True, default="")
    coneca_number = models.CharField(max_length=32, blank=True, default="")
    snow_number = models.CharField(max_length=32, blank=True, default="")
    attribution_status = models.CharField(
        max_length=16,
        choices=AttributionStatus.choices,
        default=AttributionStatus.UNCHECKED,
    )
    error_classification = models.CharField(
        max_length=24,
        choices=ErrorClassification.choices,
        default=ErrorClassification.NONE,
    )
    pmd_type = models.CharField(
        max_length=32,
        choices=PmdType.choices,
        default=PmdType.NONE,
    )
    error_type = models.CharField(max_length=80, blank=True, default="")
    pick_number = models.CharField(max_length=32, blank=True, default="")
    friedberg_number = models.CharField(max_length=32, blank=True, default="")
    fancy_serial_tags = models.JSONField(default=list, blank=True)
    # Multi-asset indexed fields: Trading Cards
    card_game = models.CharField(max_length=64, blank=True, default="")
    set_name = models.CharField(max_length=160, blank=True, default="")
    set_code = models.CharField(max_length=32, blank=True, default="")
    card_number = models.CharField(max_length=32, blank=True, default="")
    card_rarity = models.CharField(max_length=64, blank=True, default="")
    card_finish = models.CharField(max_length=64, blank=True, default="")
    card_edition = models.CharField(max_length=64, blank=True, default="")
    card_language = models.CharField(max_length=32, blank=True, default="")
    raw_condition = models.CharField(max_length=16, blank=True, default="")
    # Multi-asset indexed fields: Paper Banknotes & Goldbacks
    frb_district = models.CharField(max_length=16, blank=True, default="")
    series_year = models.CharField(max_length=16, blank=True, default="")
    treasurer_signature = models.CharField(max_length=64, blank=True, default="")
    secretary_signature = models.CharField(max_length=64, blank=True, default="")
    seal_color = models.CharField(max_length=24, blank=True, default="")
    is_star_note = models.BooleanField(default=False)
    star_note_rarity_tier = models.CharField(
        max_length=16,
        choices=StarNoteRarityTier.choices,
        default=StarNoteRarityTier.NONE,
    )
    paper_quality_designation = models.CharField(
        max_length=12,
        choices=PaperQualityDesignation.choices,
        default=PaperQualityDesignation.NONE,
    )
    goldback_state = models.CharField(max_length=32, blank=True, default="")
    # Multi-asset indexed fields: Bullion Bars / Rounds / Assay
    refiner_id = models.CharField(max_length=64, blank=True, default="")
    refiner_accreditation = models.CharField(
        max_length=16,
        choices=RefinerAccreditation.choices,
        default=RefinerAccreditation.NONE,
    )
    assay_serial = models.CharField(max_length=64, blank=True, default="")
    is_sealed_assay = models.BooleanField(default=False)
    bar_dimensions_mm = models.CharField(max_length=48, blank=True, default="")
    composition = models.CharField(max_length=120, blank=True, default="")
    gross_weight_grams = models.DecimalField(
        max_digits=10, decimal_places=4, null=True, blank=True
    )
    diameter_mm = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    thickness_mm = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    edge_type = models.CharField(max_length=64, blank=True, default="")
    designer = models.CharField(max_length=120, blank=True, default="")
    physical_auth_status = models.CharField(
        max_length=16,
        choices=PhysicalAuthStatus.choices,
        default=PhysicalAuthStatus.UNVERIFIED,
    )
    last_verified_at = models.DateTimeField(null=True, blank=True)
    measured_weight_g = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    measured_diameter_mm = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    measured_thickness_mm = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    measured_sg = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    measured_ping_hz = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    magnetic_response = models.CharField(
        max_length=24,
        choices=MagneticResponse.choices,
        default=MagneticResponse.UNKNOWN,
    )
    weight_tolerance_g = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    specific_gravity_target = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    ping_frequency_hz_target = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    catalog_numbers = models.JSONField(default=dict, blank=True)
    specs_provenance = models.JSONField(default=dict, blank=True)

    # Intake & Photo Verification Provenance
    intake_source = models.CharField(
        max_length=16, choices=IntakeSource.choices, default=IntakeSource.MANUAL
    )
    photo_verification_status = models.CharField(
        max_length=16,
        choices=PhotoVerificationStatus.choices,
        default=PhotoVerificationStatus.NONE,
    )
    photo_verification_notes = models.JSONField(default=list, blank=True)

    # Auto-Sort Taxonomy
    sort_category = models.CharField(
        max_length=16, choices=SortCategory.choices, blank=True, default=""
    )
    sort_subcategory = models.CharField(max_length=120, blank=True, default="", db_index=True)
    sort_override = models.BooleanField(default=False)
    sort_updated_at = models.DateTimeField(null=True, blank=True)
    taxonomy_node = models.ForeignKey(
        TaxonomyNode,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="items",
    )
    taxonomy_path = models.CharField(max_length=512, blank=True, default="", db_index=True)

    tags = models.JSONField(default=list, blank=True)
    attributes = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True, default="")
    is_locked = models.BooleanField(default=False, db_index=True)
    is_sample = models.BooleanField(default=False, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["workspace", "category"]),
            models.Index(fields=["workspace", "sort_category", "sort_subcategory"]),
            models.Index(fields=["workspace", "taxonomy_path"]),
            models.Index(fields=["workspace", "metal_type"]),
            models.Index(fields=["workspace", "status"]),
            models.Index(fields=["workspace", "ownership_type"]),
            models.Index(fields=["workspace", "-market_value_unit"]),
            models.Index(fields=["workspace", "-created_at"], name="cat_item_ws_created_idx"),
            models.Index(fields=["workspace", "static_ref_key"], name="cat_item_ws_static_ref_idx"),
            models.Index(fields=["workspace", "fs_number"], name="cat_item_ws_fs_num_idx"),
            models.Index(fields=["workspace", "vam_number"], name="cat_item_ws_vam_num_idx"),
            models.Index(fields=["workspace", "overton_number"], name="cat_item_ws_overton_idx"),
            models.Index(fields=["workspace", "sheldon_number"], name="cat_item_ws_sheldon_idx"),
            models.Index(fields=["workspace", "coneca_number"], name="cat_item_ws_coneca_idx"),
            models.Index(fields=["workspace", "breen_number"], name="cat_item_ws_breen_idx"),
            models.Index(fields=["workspace", "snow_number"], name="cat_item_ws_snow_idx"),
            models.Index(fields=["workspace", "error_classification"], name="cat_item_ws_err_cls_idx"),
            models.Index(fields=["workspace", "attribution_status"], name="cat_item_ws_attr_stat_idx"),
            models.Index(fields=["workspace", "physical_auth_status"], name="cat_item_ws_phys_auth_idx"),
            models.Index(fields=["workspace", "last_verified_at"], name="cat_item_ws_last_ver_idx"),
            models.Index(fields=["workspace", "magnetic_response"], name="cat_item_ws_mag_resp_idx"),
            models.Index(fields=["workspace", "numeric_grade"], name="cat_item_ws_num_grade_idx"),
            models.Index(fields=["workspace", "strike_designation"], name="cat_item_ws_strike_idx"),
            models.Index(fields=["workspace", "color_designation"], name="cat_item_ws_color_idx"),
            models.Index(fields=["workspace", "is_details_grade", "details_reason"], name="cat_item_ws_details_idx"),
            models.Index(fields=["workspace", "cac_sticker"], name="cat_item_ws_cac_idx"),
            models.Index(fields=["workspace", "grade"], name="cat_item_ws_grade_idx"),
            models.Index(fields=["workspace", "estimated_grade"], name="cat_item_ws_est_grade_idx"),
            models.Index(fields=["workspace", "mintage"], name="cat_item_ws_mintage_idx"),
            models.Index(fields=["workspace", "is_key_date"], name="cat_item_ws_key_date_idx"),
            models.Index(fields=["workspace", "key_date_tier"], name="cat_item_ws_key_tier_idx"),
            models.Index(fields=["workspace", "survival_estimate_ms65"], name="cat_item_ws_surv_ms65_idx"),
            models.Index(fields=["workspace", "year", "mint_mark"], name="cat_item_ws_yr_mm_idx"),
            models.Index(fields=["workspace", "series"], name="cat_item_ws_series_idx"),
            models.Index(fields=["workspace", "card_game", "set_code", "card_number"], name="cat_item_ws_card_key_idx"),
            models.Index(fields=["workspace", "card_game", "set_name"], name="cat_item_ws_card_set_idx"),
            models.Index(fields=["workspace", "card_rarity"], name="cat_item_ws_card_rar_idx"),
            models.Index(fields=["workspace", "friedberg_number"], name="cat_item_ws_friedberg_idx"),
            models.Index(fields=["workspace", "pick_number"], name="cat_item_ws_pick_idx"),
            models.Index(fields=["workspace", "frb_district"], name="cat_item_ws_frb_dist_idx"),
            models.Index(fields=["workspace", "is_star_note", "star_note_rarity_tier"], name="cat_item_ws_star_note_idx"),
            models.Index(fields=["workspace", "goldback_state"], name="cat_item_ws_gb_state_idx"),
            models.Index(fields=["workspace", "paper_quality_designation"], name="cat_item_ws_paper_qual_idx"),
            models.Index(fields=["workspace", "refiner_id"], name="cat_item_ws_refiner_id_idx"),
            models.Index(fields=["workspace", "refiner_accreditation"], name="cat_item_ws_refiner_acc_idx"),
            models.Index(fields=["workspace", "is_sealed_assay"], name="cat_item_ws_sealed_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                models.F("workspace"),
                Lower("cert_number"),
                condition=~models.Q(cert_number=""),
                name="uniq_ws_lower_cert_number",
            ),
        ]

    def save(self, *args, **kwargs) -> None:
        for field in self._meta.concrete_fields:
            if isinstance(field, models.CharField) and field.max_length and not field.choices:
                val = getattr(self, field.attname, None)
                if isinstance(val, str) and len(val) > field.max_length:
                    setattr(self, field.attname, val[: field.max_length].strip())
        eff_weight = self.weight_value
        eff_unit = self.weight_unit
        if (
            (eff_weight is None or eff_weight <= Decimal("0"))
            and self.gross_weight_grams
            and self.gross_weight_grams > Decimal("0")
        ):
            eff_weight = self.gross_weight_grams
            eff_unit = self.WeightUnit.G
        self.fine_troy_oz = compute_fine_troy_oz(
            eff_weight, eff_unit, self.purity, self.metal_type
        )
        super().save(*args, **kwargs)

    @property
    def hold_active(self) -> bool:
        from django.utils import timezone

        return self.hold_until is not None and self.hold_until > timezone.now()

    def requires_fine_weight(self) -> bool:
        """Priced metals, Goldbacks, and Silverbacks need a positive fine weight."""
        if self.metal_type in {
            self.MetalType.GOLD,
            self.MetalType.SILVER,
            self.MetalType.PLATINUM,
            self.MetalType.PALLADIUM,
            self.MetalType.COPPER,
        }:
            return True
        haystack = " ".join(
            part
            for part in (self.title, self.series, self.denomination, self.taxonomy_path)
            if part
        ).lower()
        return "goldback" in haystack or "silverback" in haystack

    def melt_weight_complete(self) -> bool:
        if not self.requires_fine_weight():
            return True
        return self.fine_troy_oz is not None and self.fine_troy_oz > Decimal("0")

    @property
    def total_melt_value(self) -> Decimal:
        return (self.melt_value_unit * self.quantity).quantize(Decimal("0.01"))

    @property
    def vault_melt_value(self) -> Decimal:
        """Melt that belongs in vault totals. Missing fine weight contributes nothing."""
        if not self.melt_weight_complete():
            return Decimal("0.00")
        return self.total_melt_value

    @property
    def is_graded(self) -> bool:
        return (
            self.category == self.Category.SLAB
            or self.grading_service not in ("", self.GradingService.NONE)
        )

    @property
    def is_card_item(self) -> bool:
        attrs = self.attributes if isinstance(self.attributes, dict) else {}
        return (
            self.category == self.Category.CARD
            or self.sort_category == self.SortCategory.CARD
            or self.grading_service in self.CARD_GRADING_SERVICES
            or bool(str(attrs.get("card_game") or "").strip())
        )

    @property
    def total_market_value(self) -> Decimal:
        return (self.market_value_unit * self.quantity).quantize(Decimal("0.01"))

    @property
    def collector_premium_total(self) -> Decimal:
        if self.metal_type == self.MetalType.NONE:
            return self.total_market_value
        return (self.total_market_value - self.total_melt_value).quantize(Decimal("0.01"))

    @property
    def collector_premium_pct(self) -> float | None:
        if self.metal_type == self.MetalType.NONE or self.total_melt_value <= Decimal("0.00"):
            return None
        pct = ((self.total_market_value - self.total_melt_value) / self.total_melt_value) * Decimal("100")
        return float(pct.quantize(Decimal("0.1")))

    @property
    def unrealized_gain_loss(self) -> Decimal | None:
        if self.purchase_price is None:
            return None
        return (self.total_market_value - self.purchase_price).quantize(Decimal("0.01"))

    def __str__(self) -> str:
        return f"{self.title} (x{self.quantity})"


def item_photo_upload_path(instance: ItemPhoto, filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    return f"workspaces/{instance.workspace_id}/items/{instance.item_id}/{uuid.uuid4()}.{ext}"


def item_photo_backup_path(instance: ItemPhoto, filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    return f"workspaces/{instance.workspace_id}/items/{instance.item_id}/originals/{uuid.uuid4()}.{ext}"


class ItemPhoto(models.Model):
    """Multi-photo attachment for an item (obverse, reverse, slab label, assay, receipt)."""

    class CleanupStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        CLEANED = "CLEANED", "Cleaned"
        SKIPPED_ALREADY_CLEAN = "SKIPPED_ALREADY_CLEAN", "Already Clean"
        SKIPPED_LOCKED = "SKIPPED_LOCKED", "Locked"
        FLAGGED = "FLAGGED", "Flagged"
        REVERTED = "REVERTED", "Reverted"

    class Label(models.TextChoices):
        OBVERSE = "OBVERSE", "Obverse / Front"
        REVERSE = "REVERSE", "Reverse / Back"
        SLAB_FRONT = "SLAB_FRONT", "Full Slab Front"
        SLAB_BACK = "SLAB_BACK", "Full Slab Back"
        SLAB_LABEL = "SLAB_LABEL", "Slab Label"
        ASSAY = "ASSAY", "Assay / Packaging"
        RECEIPT = "RECEIPT", "Receipt"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="item_photos"
    )
    item = models.ForeignKey(CollectionItem, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to=item_photo_upload_path, max_length=255)
    thumbnail = models.ImageField(
        upload_to=item_photo_upload_path, max_length=255, null=True, blank=True
    )
    # Responsive WebP variants keyed by width tier: {"320": {"path","width","height","bytes"}, ...}
    variants = models.JSONField(default=dict, blank=True)
    # Tiny (<=2KB) WebP data URI used for blur-up while the real image loads.
    placeholder = models.TextField(blank=True, default="")
    label = models.CharField(max_length=16, choices=Label.choices, default=Label.OBVERSE)
    is_primary = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    verification_status = models.CharField(
        max_length=16,
        choices=CollectionItem.PhotoVerificationStatus.choices,
        default=CollectionItem.PhotoVerificationStatus.NONE,
    )
    verification_notes = models.JSONField(default=list, blank=True)
    is_locked = models.BooleanField(default=False)
    original_image = models.ImageField(
        upload_to=item_photo_backup_path, max_length=255, null=True, blank=True
    )
    original_expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    cleanup_pipeline_version = models.PositiveSmallIntegerField(default=0)
    cleaned_at = models.DateTimeField(null=True, blank=True)
    cleanup_status = models.CharField(
        max_length=24, choices=CleanupStatus.choices, default=CleanupStatus.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "sort_order", "created_at"]
        indexes = [
            models.Index(fields=["item", "label"], name="cat_photo_item_label_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["item"],
                condition=models.Q(is_primary=True),
                name="uniq_primary_photo_per_item",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item.title} [{self.label}]"


class PhotoUploadKey(models.Model):
    """Idempotency record so a retried photo upload returns the first result, never a duplicate."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="photo_upload_keys"
    )
    item = models.ForeignKey(CollectionItem, on_delete=models.CASCADE, related_name="+")
    key = models.CharField(max_length=128)
    photo = models.ForeignKey(ItemPhoto, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "item", "key"], name="uniq_photo_upload_key_per_item"
            )
        ]
        indexes = [models.Index(fields=["created_at"], name="cat_photokey_created_idx")]


@receiver(post_delete, sender=ItemPhoto)
def _cleanup_item_photo_files_on_delete(sender, instance: ItemPhoto, **kwargs) -> None:
    storage = instance.image.storage if instance.image else (instance.original_image.storage if instance.original_image else None)
    names = [
        n
        for n in (
            instance.image.name if instance.image else "",
            instance.thumbnail.name if instance.thumbnail else "",
            instance.original_image.name if instance.original_image else "",
        )
        if n
    ]
    names += [m["path"] for m in (instance.variants or {}).values() if isinstance(m, dict) and m.get("path")]
    if storage and names:
        transaction.on_commit(lambda: [storage.delete(n) for n in names])


class VaultReviewRun(models.Model):
    """Persisted summary of automated or manual non-AI vault review & image cleanup runs."""

    class Trigger(models.TextChoices):
        HOURLY_DELTA = "HOURLY_DELTA", "Hourly KB Delta"
        DAILY_REVIEW = "DAILY_REVIEW", "Daily Post-Sync Review"
        MANUAL = "MANUAL", "Manual Review"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="vault_review_runs"
    )
    trigger = models.CharField(max_length=16, choices=Trigger.choices, default=Trigger.DAILY_REVIEW)
    kb_version = models.CharField(max_length=128, blank=True, default="")
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    items_scanned = models.PositiveIntegerField(default=0)
    items_updated = models.PositiveIntegerField(default=0)
    items_skipped_locked = models.PositiveIntegerField(default=0)
    photos_scanned = models.PositiveIntegerField(default=0)
    photos_cleaned = models.PositiveIntegerField(default=0)
    photos_flagged = models.PositiveIntegerField(default=0)
    flags = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["workspace", "-started_at"], name="cat_vreview_ws_started_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.workspace_id} [{self.trigger}] ({self.items_updated} updated)"


class PublicShowcase(models.Model):
    """Unlisted read-only gallery link (`/s/<slug>`) scoped to a vault, container, or tag."""

    class ScopeType(models.TextChoices):
        VAULT = "VAULT", "Entire vault"
        CONTAINER = "CONTAINER", "Container (and children)"
        TAG = "TAG", "Tag"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="showcases"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_showcases",
    )
    slug = models.SlugField(max_length=64, unique=True)
    title = models.CharField(max_length=120)
    description = models.CharField(max_length=500, blank=True, default="")
    scope_type = models.CharField(
        max_length=12, choices=ScopeType.choices, default=ScopeType.VAULT
    )
    scope_id_or_tag = models.CharField(max_length=255, blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    show_market_value = models.BooleanField(default=True)
    show_cost_basis = models.BooleanField(default=False)
    mask_cert_numbers = models.BooleanField(default=True)
    allow_inquiries = models.BooleanField(default=False)
    expires_at = models.DateTimeField(null=True, blank=True)
    view_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.title} ({self.slug})"


class ShowcaseInquiry(models.Model):
    """Visitor 'Inquire / Make Offer' message relayed to the vault owner by email."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    showcase = models.ForeignKey(
        PublicShowcase, on_delete=models.CASCADE, related_name="inquiries"
    )
    item = models.ForeignKey(
        CollectionItem,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="showcase_inquiries",
    )
    sender_name = models.CharField(max_length=80, blank=True, default="")
    sender_email = models.EmailField(max_length=254)
    message = models.TextField(max_length=2000)
    relayed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


# ---------------------------------------------------------------------------
# Re-export Static Reference Models for Guru & Offline Cache
# ---------------------------------------------------------------------------
from .collection_models import (  # noqa: E402
    CollectionLearning,
    CollectionPack,
    CollectionPackSlot,
)
from .reference_models import (  # noqa: E402
    CorpusAlias,
    CorpusEstimate,
    CorpusFieldSource,
    CorpusIssue,
    CorpusIssuer,
    CorpusMint,
    CorpusSource,
    CorpusSpec,
    CorpusType,
    ReferenceSyncLog,
    StaticBanknoteSpec,
    StaticCardSpec,
    StaticGradingReference,
    StaticMarketBaseline,
    StaticNumismaticSpec,
)
from .stewardship_models import (  # noqa: E402
    CorpusChangeProposal,
    CorpusCorrectionReport,
    CorpusIntakeFeed,
    CorpusSuppression,
)

__all__ = [
    "TROY_OZ_GRAMS",
    "AVDP_OZ_GRAMS",
    "KG_GRAMS",
    "compute_fine_troy_oz",
    "Container",
    "CollectionItem",
    "ItemPhoto",
    "VaultReviewRun",
    "PublicShowcase",
    "ShowcaseInquiry",
    "StaticNumismaticSpec",
    "StaticBanknoteSpec",
    "StaticCardSpec",
    "StaticGradingReference",
    "StaticMarketBaseline",
    "ReferenceSyncLog",
    "CorpusSource",
    "CorpusIssuer",
    "CorpusMint",
    "CorpusType",
    "CorpusSpec",
    "CorpusIssue",
    "CorpusEstimate",
    "CorpusAlias",
    "CorpusFieldSource",
    "CorpusCorrectionReport",
    "CorpusChangeProposal",
    "CorpusSuppression",
    "CorpusIntakeFeed",
    "CollectionPack",
    "CollectionPackSlot",
    "CollectionLearning",
]
