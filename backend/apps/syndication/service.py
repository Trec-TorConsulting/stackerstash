"""`ChannelExportService`: adapter registry orchestration, job recording, API sync and spot-pegged repricing."""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db.models import Prefetch
from django.utils import timezone
from PIL import Image

from apps.accounts.models import User, Workspace, has_dealer_suite
from apps.catalog.holds import assert_not_on_hold
from apps.catalog.models import CollectionItem, ItemPhoto

from . import channels as ch
from .adapters import FILE_ADAPTERS, ExportArtifact
from .clients import API_ADAPTERS, ChannelApiError, PushResult, spot_peg_price
from .listing import ListingRecord, build_listing
from .models import ChannelConnection, ChannelListingLink, ListingExportJob
from .proof import MAX_PROOF_PHOTOS, compose_proof_image

logger = logging.getLogger(__name__)

MAX_EXPORT_ITEMS = 250
MAX_SYNC_ITEMS = 50
NOT_LISTABLE_STATUSES = frozenset({CollectionItem.Status.SOLD, CollectionItem.Status.WISHLIST})
NOT_LISTABLE_OWNERSHIP = frozenset({CollectionItem.OwnershipType.MEMO_OUT})


class SyndicationError(ValueError):
    """Invalid export/sync request (HTTP 400)."""


class ConnectionRequired(SyndicationError):
    """The channel has no active connected account (HTTP 409)."""


class ChannelExportService:
    """Single entry point used by the API layer for every channel adapter."""

    def __init__(self, workspace: Workspace, user: User | None = None, request: Any = None) -> None:
        self.workspace = workspace
        self.user = user
        self.request = request

    # ---- item loading -------------------------------------------------

    def load_items(self, item_ids: list[UUID], *, limit: int = MAX_EXPORT_ITEMS) -> list[CollectionItem]:
        ordered: list[UUID] = list(dict.fromkeys(item_ids))
        if not ordered:
            raise SyndicationError("Select at least one item.")
        if len(ordered) > limit:
            raise SyndicationError(f"At most {limit} items can be processed at once.")
        qs = CollectionItem.objects.filter(workspace=self.workspace, id__in=ordered).prefetch_related(
            Prefetch("photos", queryset=ItemPhoto.objects.order_by("-is_primary", "sort_order", "created_at"))
        )
        by_id = {i.id: i for i in qs}
        missing = [str(i) for i in ordered if i not in by_id]
        if missing:
            raise SyndicationError(f"{len(missing)} selected item(s) were not found in this vault.")
        items = [by_id[i] for i in ordered]
        blocked = [
            i.title for i in items
            if i.status in NOT_LISTABLE_STATUSES or i.ownership_type in NOT_LISTABLE_OWNERSHIP
        ]
        if blocked:
            label = ", ".join(blocked[:3]) + ("..." if len(blocked) > 3 else "")
            raise SyndicationError(f"Sold, wishlist or memo-out items cannot be listed: {label}.")
        return items

    def build_records(
        self, items: list[CollectionItem], price_overrides: dict[str, Decimal] | None = None
    ) -> list[ListingRecord]:
        overrides = price_overrides or {}
        return [build_listing(i, price_override=overrides.get(str(i.id))) for i in items]

    def _assert_not_held(self, items: list[CollectionItem], override_reason: str | None) -> None:
        assert_not_on_hold(items, request=self.request, override_reason=override_reason, action="marketplace_export")

    # ---- preview ------------------------------------------------------

    def preview(
        self,
        channel: str,
        item_ids: list[UUID],
        *,
        price_overrides: dict[str, Decimal] | None = None,
        fee_pct_override: Decimal | None = None,
    ) -> dict[str, Any]:
        spec = ch.get_channel(channel)
        items = self.load_items(item_ids)
        rows = []
        totals = {"gross": Decimal("0"), "fee": Decimal("0"), "net_proceeds": Decimal("0"), "net_profit": Decimal("0")}
        profit_known = True
        for rec in self.build_records(items, price_overrides):
            line = ch.preview_line(
                spec, unit_price=rec.price, quantity=rec.quantity, cost_basis=rec.cost_basis,
                fee_pct_override=fee_pct_override,
            )
            rows.append({
                "item_id": rec.item.id, "title": rec.title, "quantity": rec.quantity,
                "unit_price": rec.price, "cost_basis": rec.cost_basis, "photo_count": len(rec.photos),
                **line,
            })
            totals["gross"] += line["gross"]
            totals["fee"] += line["fee"]
            totals["net_proceeds"] += line["net_proceeds"]
            if line["net_profit"] is None:
                profit_known = False
            else:
                totals["net_profit"] += line["net_profit"]
        return {
            "channel": spec.code,
            "fee_pct": fee_pct_override if fee_pct_override is not None else spec.fee_pct,
            "fee_fixed": spec.fee_fixed,
            "fee_note": spec.fee_note,
            "items": rows,
            "totals": {**totals, "net_profit": totals["net_profit"] if profit_known else None},
        }

    # ---- artifact storage --------------------------------------------

    def _store(self, job: ListingExportJob, filename: str, data: bytes) -> str:
        path = f"workspaces/{self.workspace.id}/exports/{job.id}/{filename}"
        return default_storage.save(path, ContentFile(data))

    # ---- file exports -------------------------------------------------

    def export(
        self,
        channel: str,
        item_ids: list[UUID],
        *,
        options: dict[str, Any] | None = None,
        price_overrides: dict[str, Decimal] | None = None,
        hold_override_reason: str | None = None,
    ) -> tuple[ListingExportJob, ExportArtifact]:
        spec = ch.get_channel(channel)
        adapter_cls = FILE_ADAPTERS.get(spec.code)
        if adapter_cls is None:
            raise SyndicationError(f"{spec.label} is an API channel; use sync instead.")
        items = self.load_items(item_ids)
        self._assert_not_held(items, hold_override_reason)
        opts = dict(options or {})
        records = self.build_records(items, price_overrides)
        try:
            artifact = adapter_cls().build(records, opts)
        except ValueError as exc:
            raise SyndicationError(str(exc)) from exc
        job = ListingExportJob.objects.create(
            workspace=self.workspace, channel=spec.code, item_ids=[str(i.id) for i in items],
            status=ListingExportJob.Status.PENDING, created_by=self.user,
        )
        job.artifact_path = self._store(job, artifact.filename, artifact.data)
        job.row_count = artifact.row_count
        job.result = {"filename": artifact.filename, "warnings": artifact.warnings, **artifact.extra}
        job.status = ListingExportJob.Status.COMPLETED
        job.save(update_fields=["artifact_path", "row_count", "result", "status"])
        return job, artifact

    # ---- r/pmsforsale -------------------------------------------------

    def pmsforsale(
        self,
        item_ids: list[UUID],
        *,
        options: dict[str, Any],
        price_overrides: dict[str, Decimal] | None = None,
        proof_photo_id: UUID | None = None,
        include_proof: bool = True,
        hold_override_reason: str | None = None,
    ) -> tuple[ListingExportJob, str]:
        """Generate Markdown + watermarked proof PNG; returns `(job, proof_path)` (path may be empty)."""
        from apps.valuation.services import get_latest_spot_map

        items = self.load_items(item_ids)
        self._assert_not_held(items, hold_override_reason)
        today = options.get("today") or timezone.localdate()
        opts = {**options, "today": today, "spot_prices": options.get("spot_prices") or get_latest_spot_map()}
        records = self.build_records(items, price_overrides)
        try:
            artifact = FILE_ADAPTERS[ch.REDDIT_PMSFORSALE]().build(records, opts)
        except ValueError as exc:
            raise SyndicationError(str(exc)) from exc

        proof_bytes = b""
        warnings: list[str] = []
        if include_proof:
            images = self._proof_images(records, proof_photo_id, warnings)
            if images:
                proof_bytes = compose_proof_image(images, artifact.extra["username"], _as_date(today))
            else:
                warnings.append("No readable photos found; proof image was not generated.")
        job = ListingExportJob.objects.create(
            workspace=self.workspace, channel=ch.REDDIT_PMSFORSALE, item_ids=[str(i.id) for i in items],
            status=ListingExportJob.Status.PENDING, created_by=self.user,
        )
        job.artifact_path = self._store(job, artifact.filename, artifact.data)
        proof_path = self._store(job, "proof.png", proof_bytes) if proof_bytes else ""
        job.row_count = artifact.row_count
        job.result = {"warnings": warnings, "proof_image_path": proof_path, **artifact.extra}
        job.status = ListingExportJob.Status.COMPLETED
        job.save(update_fields=["artifact_path", "row_count", "result", "status"])
        return job, proof_path

    def _proof_images(
        self, records: list[ListingRecord], proof_photo_id: UUID | None, warnings: list[str]
    ) -> list[Image.Image]:
        photos: list[ItemPhoto] = []
        if proof_photo_id is not None:
            allowed = {p.photo.id: p.photo for r in records for p in r.photos}
            extra = ItemPhoto.objects.filter(
                workspace=self.workspace, id=proof_photo_id, item_id__in=[r.item.id for r in records]
            ).first()
            chosen = allowed.get(proof_photo_id) or extra
            if chosen is None:
                raise SyndicationError("Selected proof photo does not belong to the chosen items.")
            photos = [chosen]
        else:
            for rec in records:
                if rec.photos:
                    photos.append(rec.photos[0].photo)
        images: list[Image.Image] = []
        for photo in photos[:MAX_PROOF_PHOTOS]:
            try:
                with photo.image.storage.open(photo.image.name, "rb") as fh:
                    img = Image.open(fh)
                    img.load()
                    images.append(img)
            except Exception:  # noqa: BLE001 - unreadable photo is skipped, not fatal
                warnings.append(f"Could not read a photo for '{photo.item.title}'.")
        return images

    # ---- API sync -----------------------------------------------------

    def get_connection(self, channel: str, connection_id: UUID | None = None) -> ChannelConnection:
        spec = ch.get_channel(channel)
        qs = ChannelConnection.objects.filter(workspace=self.workspace, channel=spec.connection_channel)
        if connection_id:
            qs = qs.filter(id=connection_id)
        conn = qs.exclude(status=ChannelConnection.Status.REVOKED).first()
        if conn is None:
            raise ConnectionRequired(f"Connect your {spec.label.replace(' Sync', '')} account before syncing.")
        return conn

    def sync(
        self,
        channel: str,
        item_ids: list[UUID],
        *,
        options: dict[str, Any] | None = None,
        price_overrides: dict[str, Decimal] | None = None,
        hold_override_reason: str | None = None,
        connection_id: UUID | None = None,
    ) -> tuple[ListingExportJob, list[dict[str, Any]]]:
        from apps.valuation.services import get_latest_spot_map

        spec = ch.get_channel(channel)
        adapter_cls = API_ADAPTERS.get(spec.code)
        if adapter_cls is None:
            raise SyndicationError(f"{spec.label} is a file export; use export instead.")
        items = self.load_items(item_ids, limit=MAX_SYNC_ITEMS)
        self._assert_not_held(items, hold_override_reason)
        conn = self.get_connection(spec.code, connection_id)
        opts = dict(options or {})
        mode = str(opts.get("pricing_mode") or ChannelListingLink.PricingMode.FIXED)
        if mode not in ChannelListingLink.PricingMode.values:
            raise SyndicationError("pricing_mode must be FIXED or SPOT_PLUS_PREMIUM.")
        if spec.code == ch.EBAY_API:
            mode = ChannelListingLink.PricingMode.FIXED
        premium = Decimal(str(opts.get("premium_amount") or "0"))
        min_delta = Decimal(str(opts.get("min_price_delta_pct") or "0.5"))
        if min_delta < 0 or min_delta > 100:
            raise SyndicationError("min_price_delta_pct must be between 0 and 100.")
        opts.update({"pricing_mode": mode, "premium_amount": premium})
        if mode == ChannelListingLink.PricingMode.SPOT_PLUS_PREMIUM:
            non_bullion = [i.title for i in items if i.metal_type == CollectionItem.MetalType.NONE]
            if non_bullion:
                raise SyndicationError(f"Spot pricing requires bullion items: {', '.join(non_bullion[:3])}.")
            opts["spot_map"] = get_latest_spot_map()

        records = self.build_records(items, price_overrides)
        job = ListingExportJob.objects.create(
            workspace=self.workspace, channel=spec.code, item_ids=[str(i.id) for i in items],
            status=ListingExportJob.Status.PENDING, created_by=self.user,
        )
        results: list[dict[str, Any]] = []
        adapter = adapter_cls(conn)
        try:
            for rec in records:
                results.append(self._push_one(adapter, conn, spec.code, rec, opts, mode, premium, min_delta))
        finally:
            adapter.close()
        ok = sum(1 for r in results if r["status"] == "OK")
        job.row_count = ok
        job.status = (
            ListingExportJob.Status.COMPLETED if ok == len(results)
            else ListingExportJob.Status.FAILED if ok == 0 else ListingExportJob.Status.PARTIAL
        )
        # JSONField has no DjangoJSONEncoder by default — stringify Decimals for persistence.
        serialized = []
        for r in results:
            row = {**r, "item_id": str(r["item_id"])}
            if row.get("price") is not None:
                row["price"] = format(row["price"], "f")
            serialized.append(row)
        job.result = {"results": serialized}
        if ok == 0:
            job.error = (results[0].get("error") or "")[:300] if results else ""
        job.save(update_fields=["row_count", "status", "result", "error"])
        return job, results

    def _push_one(
        self, adapter, conn: ChannelConnection, channel: str, rec: ListingRecord, opts: dict[str, Any],
        mode: str, premium: Decimal, min_delta: Decimal,
    ) -> dict[str, Any]:
        link = ChannelListingLink.objects.filter(item=rec.item, connection=conn).first()
        try:
            res: PushResult = adapter.push(rec, link, opts)
        except ChannelApiError as exc:
            if link is not None:
                link.status = ChannelListingLink.Status.ERROR
                link.last_error = str(exc)[:300]
                link.save(update_fields=["status", "last_error"])
            return {"item_id": rec.item.id, "status": "ERROR", "error": str(exc), "external_id": link.external_id if link else ""}
        link = link or ChannelListingLink(workspace=self.workspace, item=rec.item, connection=conn, channel=channel)
        link.external_id = res.external_id
        link.external_variant_id = res.external_variant_id or link.external_variant_id
        link.external_offer_id = res.external_offer_id or link.external_offer_id
        link.asking_price = rec.price
        link.last_synced_price = res.price if res.price is not None else rec.price
        link.pricing_mode = mode
        link.premium_amount = premium
        link.min_price_delta_pct = min_delta
        link.status = ChannelListingLink.Status.ACTIVE
        link.last_error = ""
        link.last_synced_at = timezone.now()
        link.save()
        return {
            "item_id": rec.item.id, "status": "OK", "error": "", "external_id": link.external_id,
            "message": res.message, "price": link.last_synced_price,
        }


def _as_date(value: Any) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value))


# ---------------------------------------------------------------------------
# Spot-pegged repricing (Shopify)
# ---------------------------------------------------------------------------


def sync_spot_pegged_prices(spot_map: dict[str, Decimal] | None = None) -> dict[str, int]:
    """Reprice Shopify variants whose `spot * fine_oz + premium` moved more than `min_price_delta_pct`."""
    from apps.valuation.services import get_latest_spot_map

    spots = spot_map if spot_map is not None else get_latest_spot_map()
    stats = {"checked": 0, "updated": 0, "skipped": 0, "errors": 0, "paused": 0}
    if not spots:
        return stats
    links = (
        ChannelListingLink.objects.filter(
            pricing_mode=ChannelListingLink.PricingMode.SPOT_PLUS_PREMIUM,
            channel=ch.SHOPIFY,
            connection__status=ChannelConnection.Status.ACTIVE,
        )
        .exclude(status=ChannelListingLink.Status.PAUSED)
        .select_related("item", "connection", "connection__workspace", "connection__workspace__owner")
        .order_by("connection_id")
    )
    owner_ok: dict[Any, bool] = {}
    adapters: dict[Any, Any] = {}
    try:
        for link in links:
            stats["checked"] += 1
            workspace = link.connection.workspace
            if workspace.owner_id not in owner_ok:
                owner_ok[workspace.owner_id] = has_dealer_suite(workspace.owner)
            if not owner_ok[workspace.owner_id]:
                stats["skipped"] += 1
                continue
            if link.item.status == CollectionItem.Status.SOLD:
                link.status = ChannelListingLink.Status.PAUSED
                link.save(update_fields=["status"])
                stats["paused"] += 1
                continue
            try:
                new_price = spot_peg_price(link.item, spots, link.premium_amount)
                last = link.last_synced_price
                if last and last > 0:
                    delta_pct = abs(new_price - last) / last * Decimal("100")
                    if delta_pct < link.min_price_delta_pct:
                        stats["skipped"] += 1
                        continue
                adapter = adapters.get(link.connection_id)
                if adapter is None:
                    adapter = adapters[link.connection_id] = API_ADAPTERS[ch.SHOPIFY](link.connection)
                adapter.update_price(link, new_price)
            except ChannelApiError as exc:
                link.status = ChannelListingLink.Status.ERROR
                link.last_error = str(exc)[:300]
                link.save(update_fields=["status", "last_error"])
                stats["errors"] += 1
                continue
            link.asking_price = new_price
            link.last_synced_price = new_price
            link.last_synced_at = timezone.now()
            link.status = ChannelListingLink.Status.ACTIVE
            link.last_error = ""
            link.save(update_fields=["asking_price", "last_synced_price", "last_synced_at", "status", "last_error"])
            stats["updated"] += 1
    finally:
        for adapter in adapters.values():
            adapter.close()
    return stats
