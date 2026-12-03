"""Want-List helpers: Trade-List export and the eBay Browse target-price watcher."""

from __future__ import annotations

import csv
import io
import logging
import re
from datetime import timedelta
from decimal import Decimal
from typing import Any

import httpx
from django.utils import timezone

from apps.accounts.email import send_email
from apps.accounts.models import ProviderCredential, resolve_workspace_secret
from apps.catalog.models import CollectionItem

from .engine import parse_grade_points
from .entitlements import want_alerts_allowed
from .models import WantListItem

logger = logging.getLogger(__name__)

TRADE_STATUSES = (CollectionItem.Status.FOR_SALE, CollectionItem.Status.FOR_TRADE)
ALERT_REPEAT_HOURS = 24
_EBAY_BROWSE_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
_LISTING_GRADE_RE = re.compile(r"\b(?:MS|PR|PF|AU|XF|EF|VF|VG|SP|AG|G|F)[\s-]?(\d{1,2})\b", re.IGNORECASE)
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(_CSV_FORMULA_PREFIXES) else text


# ---------------------------------------------------------------------------
# Trade-List
# ---------------------------------------------------------------------------


def trade_list_items(workspace) -> list[CollectionItem]:
    return list(
        CollectionItem.objects.filter(workspace=workspace, status__in=TRADE_STATUSES).order_by("title")
    )


def trade_list_rows(workspace) -> list[dict[str, Any]]:
    rows = []
    for item in trade_list_items(workspace):
        grader = item.grading_service if item.grading_service not in ("", "NONE") else "Raw"
        rows.append(
            {
                "id": item.id,
                "title": item.title,
                "year": item.year,
                "mint_mark": item.mint_mark,
                "grading_service": grader,
                "grade": item.grade,
                "status": item.status,
                "quantity": item.quantity,
                "estimated_value": str(item.market_value_unit) if item.market_value_unit is not None else None,
            }
        )
    return rows


def trade_list_csv(workspace) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Title", "Year", "Mint", "Grader", "Grade", "Status", "Qty", "Est. Value (USD)"])
    for r in trade_list_rows(workspace):
        writer.writerow(
            [
                _csv_cell(r["title"]),
                _csv_cell(r["year"]),
                _csv_cell(r["mint_mark"]),
                _csv_cell(r["grading_service"]),
                _csv_cell(r["grade"]),
                "For Trade" if r["status"] == CollectionItem.Status.FOR_TRADE else "For Sale",
                r["quantity"],
                r["estimated_value"] or "",
            ]
        )
    return buf.getvalue()


def trade_list_text(workspace) -> str:
    lines = ["Trade / Sale List", ""]
    for r in trade_list_rows(workspace):
        tag = "TRADE" if r["status"] == CollectionItem.Status.FOR_TRADE else "SALE"
        grade = f"{r['grading_service']} {r['grade']}".strip()
        value = f" ~${r['estimated_value']}" if r["estimated_value"] else ""
        lines.append(f"[{tag}] {r['title']} ({grade}){value}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Missing-slot -> Want-List helpers
# ---------------------------------------------------------------------------


def listing_grade_points(title: str) -> float | None:
    m = _LISTING_GRADE_RE.search(title or "")
    return parse_grade_points(m.group(1), "COIN") if m else None


# ---------------------------------------------------------------------------
# eBay Browse target-price watcher
# ---------------------------------------------------------------------------


def listing_matches_filters(entry: dict[str, Any], want: WantListItem) -> bool:
    title = str(entry.get("title") or "")
    if want.grading_service and want.grading_service.upper() not in title.upper():
        return False
    if want.min_grade:
        floor = parse_grade_points(want.min_grade, "COIN")
        if floor is not None:
            points = listing_grade_points(title)
            if points is None or points < floor:
                return False
    return True


def find_listing_at_or_below_target(
    client: httpx.Client, token: str, want: WantListItem
) -> dict[str, Any] | None:
    """Return the cheapest active eBay listing priced <= ``want.max_price`` (USD) that fits the filters."""
    from apps.valuation.providers import _COMP_EXCLUDE_TERMS
    from apps.valuation.services import convert_to_usd

    max_price = Decimal(str(want.max_price))
    query = want.title_query
    if want.grading_service:
        query = f"{query} {want.grading_service}"
    resp = client.get(
        _EBAY_BROWSE_URL,
        params={
            "q": query,
            "limit": 25,
            "filter": f"price:[..{max_price}],priceCurrency:USD",
            "sort": "price",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    if resp.status_code != 200:
        logger.info("eBay browse returned %s for want-list %s", resp.status_code, want.id)
        return None
    q_lower = (want.title_query or "").lower()
    excludes = [t for t in _COMP_EXCLUDE_TERMS if t not in q_lower]
    best: dict[str, Any] | None = None
    for entry in resp.json().get("itemSummaries") or []:
        title = str(entry.get("title") or "")
        if any(t in title.lower() for t in excludes):
            continue
        price_obj = entry.get("price") or {}
        try:
            amount = Decimal(str(price_obj.get("value")))
        except Exception as exc:
            logger.debug("Skipping eBay listing with unparseable price %r: %s", price_obj.get("value"), exc)
            continue
        usd = convert_to_usd(amount, str(price_obj.get("currency") or "USD").upper())
        if usd is None or usd <= 0 or usd > max_price:
            continue
        if not listing_matches_filters(entry, want):
            continue
        if best is None or usd < best["price"]:
            best = {
                "title": title[:300],
                "price": usd.quantize(Decimal("0.01")),
                "url": str(entry.get("itemWebUrl") or "")[:500],
            }
    return best


def _notify_match(want: WantListItem, match: dict[str, Any]) -> None:
    to = (getattr(want.user, "email", "") or "").strip()
    if not to:
        return
    title = f"Want-list hit: {want.title_query} at ${match['price']}"
    body = f"{match['title']} is listed for ${match['price']} (your target: ${want.max_price}).\n{match['url']}"
    esc = body.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    send_email(to=to, subject=title, html=f"<p><strong>{title}</strong></p><p>{esc}</p>", text=f"{title}\n\n{body}")


def check_want_list_targets(*, now=None, client: httpx.Client | None = None) -> dict[str, int]:
    """Check each alert-enabled want-list row against eBay Browse active listings."""
    from apps.valuation.providers import _get_ebay_token

    now = now or timezone.now()
    stats = {"checked": 0, "alerted": 0, "skipped": 0, "errors": 0}
    wants = WantListItem.objects.filter(
        auto_alert=True, is_fulfilled=False, max_price__isnull=False
    ).select_related("user", "workspace")
    own_client = client is None
    http = client or httpx.Client(timeout=10.0)
    tokens: dict[Any, str | None] = {}
    entitled: dict[Any, bool] = {}
    try:
        for want in wants.iterator(chunk_size=100):
            try:
                if want.user_id not in entitled:
                    entitled[want.user_id] = want_alerts_allowed(want.user)
                if not entitled[want.user_id]:
                    stats["skipped"] += 1
                    continue
                ws_id = want.workspace_id
                if ws_id not in tokens:
                    cid = resolve_workspace_secret(want.workspace, ProviderCredential.Provider.EBAY_CLIENT_ID)
                    secret = resolve_workspace_secret(want.workspace, ProviderCredential.Provider.EBAY_CLIENT_SECRET)
                    tokens[ws_id] = (
                        _get_ebay_token(http, cid, secret, "https://api.ebay.com/oauth/api_scope")
                        if cid and secret
                        else None
                    )
                token = tokens[ws_id]
                if not token:
                    stats["skipped"] += 1
                    continue
                stats["checked"] += 1
                match = find_listing_at_or_below_target(http, token, want)
                want.last_checked_at = now
                fields = ["last_checked_at", "updated_at"]
                if match:
                    recently = (
                        want.last_alert_at is not None
                        and want.last_match_url == match["url"]
                        and now - want.last_alert_at < timedelta(hours=ALERT_REPEAT_HOURS)
                    )
                    if not recently:
                        want.last_alert_at = now
                        want.last_match_title = match["title"]
                        want.last_match_price = match["price"]
                        want.last_match_url = match["url"]
                        fields += ["last_alert_at", "last_match_title", "last_match_price", "last_match_url"]
                        want.save(update_fields=fields)
                        _notify_match(want, match)
                        stats["alerted"] += 1
                        continue
                want.save(update_fields=fields)
            except Exception:
                logger.exception("Want-list check failed for %s", want.id)
                stats["errors"] += 1
    finally:
        if own_client:
            http.close()
    return stats
