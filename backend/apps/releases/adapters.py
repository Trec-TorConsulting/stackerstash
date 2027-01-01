from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING
from urllib.parse import urljoin, urlparse

import defusedxml.ElementTree as DefusedET
from bs4 import BeautifulSoup

from config.safe_http import create_safe_httpx_client, read_bounded_response

if TYPE_CHECKING:
    from apps.releases.models import ReleaseSource

MAX_FEED_BYTES = 5 * 1024 * 1024
DEFAULT_FETCH_TIMEOUT = 15.0
USER_AGENT = "StackerStashReleaseBot/1.0 (+https://stackerstash.com)"

PRODUCER_RULES: list[tuple[str, str, tuple[str, ...]]] = [
    ("us-mint", "U.S. Mint", ("u.s. mint", "united states mint", "us mint")),
    ("royal-canadian-mint", "Royal Canadian Mint", ("royal canadian mint", "rcm")),
    ("royal-mint", "The Royal Mint", ("the royal mint", "british royal mint", "royal mint")),
    ("perth-mint", "Perth Mint", ("perth mint",)),
    ("austrian-mint", "Austrian Mint", ("austrian mint", "münze österreich", "munze osterreich", "vienna philharmonic")),
    ("royal-australian-mint", "Royal Australian Mint", ("royal australian mint",)),
    ("monnaie-de-paris", "Monnaie de Paris", ("monnaie de paris",)),
    ("casa-de-moneda", "Casa de Moneda de México", ("casa de moneda", "mexican mint", "libertad")),
    ("south-african-mint", "South African Mint", ("south african mint", "krugerrand")),
    ("new-zealand-mint", "New Zealand Mint", ("new zealand mint", "nz mint")),
    ("pamp-suisse", "PAMP Suisse", ("pamp suisse", "pamp")),
    ("valcambi", "Valcambi", ("valcambi",)),
    ("argor-heraeus", "Argor-Heraeus", ("argor-heraeus", "argor heraeus")),
    ("scottsdale-mint", "Scottsdale Mint", ("scottsdale mint",)),
    ("germania-mint", "Germania Mint", ("germania mint",)),
    ("geiger", "Geiger Edelmetalle", ("geiger edelmetalle", "geiger", "noah's ark")),
    ("goldback", "Goldback", ("goldback", "silverback")),
]

_TAG_KEYWORDS = ("proof", "commemorative", "privy", "limited", "bullion", "bar", "coin", "silverback", "goldback")
_DATE_FORMATS = ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y", "%m/%d/%Y")
_DATE_PATTERN = re.compile(
    r"(\d{4}-\d{2}-\d{2}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},\s+\d{4})"
)
_MINTAGE_PATTERN = re.compile(r"(?:mintage|limit(?:ed)?(?:\s+to)?)\s*:?\s*([\d,]+)", re.IGNORECASE)
_PRICE_PATTERN = re.compile(r"([$€£]\s?[\d,]+(?:\.\d{2})?)")


@dataclass(slots=True)
class NormalizedRelease:
    """Normalized release record produced by any source adapter."""

    external_id: str
    title: str
    source_url: str
    producer_slug: str
    producer_name: str
    summary: str = ""
    category: str = "bullion"
    metal: str = ""
    tags: list[str] = field(default_factory=list)
    release_date: date | None = None
    release_date_label: str = ""
    status: str = "announced"
    mintage_limit: str = ""
    issue_price: str = ""
    image_url: str = ""
    published_at: datetime | None = None
    dedup_key: str = ""


def fetch_release_payload(
    url: str,
    *,
    timeout: float = DEFAULT_FETCH_TIMEOUT,
    max_bytes: int = MAX_FEED_BYTES,
) -> str:
    """Fetch an external HTML/RSS/Atom feed using the SSRF-safe pinned HTTP client."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"Invalid feed URL: {url}")

    with create_safe_httpx_client(timeout=timeout, allowed_ports={80, 443}) as client:
        resp = client.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, text/html, */*"},
        )
        resp.raise_for_status()
        raw = read_bounded_response(resp, max_bytes=max_bytes)
    return raw.decode("utf-8", errors="replace")


def infer_producer_from_text(
    text: str,
    fallback_slug: str,
    fallback_name: str,
) -> tuple[str, str]:
    """Match canonical producer slug/name from text keywords, falling back to source defaults."""
    lowered = text.lower()
    for slug, name, keywords in PRODUCER_RULES:
        if any(kw in lowered for kw in keywords):
            return slug, name
    return fallback_slug, fallback_name


def infer_metal_and_category(text: str, default_category: str = "bullion") -> tuple[str, str, list[str]]:
    """Infer metal, category, and tags from release title/summary text."""
    lowered = text.lower()
    tags = [kw for kw in _TAG_KEYWORDS if kw in lowered]

    if "silverback" in lowered:
        return "silver", "currency", tags
    if "goldback" in lowered:
        return "gold", "currency", tags
    if "palladium" in lowered:
        return "palladium", "palladium", tags
    if "platinum" in lowered:
        return "platinum", "platinum", tags
    if "gold" in lowered:
        return "gold", "gold", tags
    if "silver" in lowered:
        return "silver", "silver", tags
    if "copper" in lowered:
        return "copper", "copper", tags
    if any(k in lowered for k in ("banknote", "paper currency", "note series")):
        return "", "currency", tags
    return "", default_category, tags


def parse_flexible_date(raw: str) -> tuple[date | None, str]:
    """Parse common date strings or return (None, label) for seasonal/quarter labels."""
    cleaned = " ".join((raw or "").split()).strip()
    if not cleaned:
        return None, ""

    match = _DATE_PATTERN.search(cleaned)
    candidate = match.group(1) if match else cleaned
    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(candidate, fmt).date()
            return parsed, parsed.isoformat()
        except ValueError:
            continue

    try:
        dt = parsedate_to_datetime(cleaned)
        return dt.date(), dt.date().isoformat()
    except (TypeError, ValueError):
        return None, cleaned[:80]


def resolve_status(
    release_date: date | None,
    *,
    today: date | None = None,
    default_status: str = "announced",
) -> str:
    """Determine release status from release_date relative to today."""
    ref_today = today or date.today()
    if release_date is not None:
        return "released" if release_date < ref_today else "upcoming"
    return default_status


def build_dedup_key(producer_slug: str, title: str, release_date: date | None) -> str:
    """Build a normalized deduplication key across sources."""
    slug_title = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:80]
    date_part = release_date.isoformat() if release_date else "undated"
    return f"{producer_slug}:{slug_title}:{date_part}"


def _stable_external_id(raw_id: str, fallback_text: str) -> str:
    cleaned = (raw_id or "").strip()
    if cleaned:
        return cleaned[:255]
    return hashlib.sha256(fallback_text.encode("utf-8")).hexdigest()[:32]


def _parse_pub_datetime(raw: str) -> datetime | None:
    cleaned = (raw or "").strip()
    if not cleaned:
        return None
    try:
        dt = parsedate_to_datetime(cleaned)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt
    except (TypeError, ValueError):
        pass
    try:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt
    except ValueError:
        return None


def _extract_mintage_and_price(text: str) -> tuple[str, str]:
    mintage_match = _MINTAGE_PATTERN.search(text)
    price_match = _PRICE_PATTERN.search(text)
    mintage = mintage_match.group(1) if mintage_match else ""
    price = price_match.group(1) if price_match else ""
    return mintage[:80], price[:80]


class BaseReleaseAdapter:
    """Base interface for release feed/page adapters."""

    adapter_key: str = ""

    def parse(self, payload: str, source: ReleaseSource, *, today: date | None = None) -> list[NormalizedRelease]:
        raise NotImplementedError


class RssAtomFeedAdapter(BaseReleaseAdapter):
    """Safe defusedxml parser for RSS 2.0 and Atom feeds."""

    adapter_key = "rss_atom_feed"

    def parse(self, payload: str, source: ReleaseSource, *, today: date | None = None) -> list[NormalizedRelease]:
        root = DefusedET.fromstring(payload.encode("utf-8"))
        tag_lower = root.tag.lower()
        if tag_lower.endswith("feed"):
            return self._parse_atom(root, source, today=today)
        return self._parse_rss(root, source, today=today)

    def _parse_rss(self, root, source: ReleaseSource, *, today: date | None = None) -> list[NormalizedRelease]:
        items: list[NormalizedRelease] = []
        for item in root.findall("./channel/item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            if not title or not link:
                continue
            guid = (item.findtext("guid") or link).strip()
            summary = re.sub(r"<[^>]+>", " ", (item.findtext("description") or "")).strip()
            pub_raw = (item.findtext("pubDate") or "").strip()
            published_at = _parse_pub_datetime(pub_raw)
            enclosure = item.find("enclosure")
            image_url = enclosure.attrib.get("url", "").strip() if enclosure is not None else ""
            items.append(
                self._build_entry(
                    source=source,
                    external_id=guid,
                    title=title,
                    link=link,
                    summary=summary,
                    image_url=image_url,
                    published_at=published_at,
                    today=today,
                )
            )
        return items

    def _parse_atom(self, root, source: ReleaseSource, *, today: date | None = None) -> list[NormalizedRelease]:
        ns = ""
        if root.tag.startswith("{"):
            ns = root.tag.split("}", 1)[0] + "}"
        items: list[NormalizedRelease] = []
        for entry in root.findall(f"./{ns}entry"):
            title = (entry.findtext(f"{ns}title") or "").strip()
            link_el = entry.find(f"{ns}link")
            link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
            if not title or not link:
                continue
            entry_id = (entry.findtext(f"{ns}id") or link).strip()
            raw_summary = entry.findtext(f"{ns}summary") or entry.findtext(f"{ns}content") or ""
            summary = re.sub(r"<[^>]+>", " ", raw_summary).strip()
            pub_raw = (entry.findtext(f"{ns}published") or entry.findtext(f"{ns}updated") or "").strip()
            published_at = _parse_pub_datetime(pub_raw)
            items.append(
                self._build_entry(
                    source=source,
                    external_id=entry_id,
                    title=title,
                    link=link,
                    summary=summary,
                    image_url="",
                    published_at=published_at,
                    today=today,
                )
            )
        return items

    def _build_entry(
        self,
        *,
        source: ReleaseSource,
        external_id: str,
        title: str,
        link: str,
        summary: str,
        image_url: str,
        published_at: datetime | None,
        today: date | None,
    ) -> NormalizedRelease:
        combined = f"{title} {summary}"
        producer_slug, producer_name = infer_producer_from_text(
            combined, source.producer_slug, source.producer_name
        )
        metal, category, tags = infer_metal_and_category(combined, source.default_category)
        release_date, date_label = parse_flexible_date(combined)
        mintage, price = _extract_mintage_and_price(combined)
        status = resolve_status(release_date, today=today, default_status="announced")
        return NormalizedRelease(
            external_id=_stable_external_id(external_id, f"{source.slug}:{title}"),
            title=title[:300],
            source_url=urljoin(source.website_url or source.feed_url, link)[:600],
            producer_slug=producer_slug,
            producer_name=producer_name,
            summary=summary[:1000],
            category=category,
            metal=metal,
            tags=tags,
            release_date=release_date,
            release_date_label=date_label,
            status=status,
            mintage_limit=mintage,
            issue_price=price,
            image_url=image_url[:600],
            published_at=published_at,
            dedup_key=build_dedup_key(producer_slug, title, release_date),
        )


def _extract_html_cards(
    payload: str,
    source: ReleaseSource,
    *,
    card_selectors: tuple[str, ...],
    title_selectors: tuple[str, ...],
    date_selectors: tuple[str, ...],
    summary_selectors: tuple[str, ...],
    default_status: str = "upcoming",
    today: date | None = None,
) -> list[NormalizedRelease]:
    """Shared BeautifulSoup card extractor for structured mint HTML pages."""
    soup = BeautifulSoup(payload, "html.parser")
    cards = []
    for selector in card_selectors:
        cards = soup.select(selector)
        if cards:
            break

    base_url = source.website_url or source.feed_url
    results: list[NormalizedRelease] = []
    for card in cards:
        title_el = next((card.select_one(sel) for sel in title_selectors if card.select_one(sel)), None)
        if title_el is None:
            continue
        title = " ".join(title_el.get_text(" ", strip=True).split())
        if not title:
            continue

        link_el = title_el if title_el.name == "a" else (title_el.select_one("a") or card.select_one("a"))
        href = link_el.get("href", "").strip() if link_el is not None else ""
        source_url = urljoin(base_url, href) if href else source.feed_url

        date_el = next((card.select_one(sel) for sel in date_selectors if card.select_one(sel)), None)
        raw_date = card.get("data-release-date", "") or (date_el.get_text(" ", strip=True) if date_el else "")
        release_date, date_label = parse_flexible_date(str(raw_date))

        summary_el = next((card.select_one(sel) for sel in summary_selectors if card.select_one(sel)), None)
        summary = " ".join(summary_el.get_text(" ", strip=True).split()) if summary_el else ""

        img_el = card.select_one("img")
        image_raw = (img_el.get("src") or img_el.get("data-src") or "").strip() if img_el else ""
        image_url = urljoin(base_url, image_raw) if image_raw else ""

        combined = f"{title} {summary} {card.get_text(' ', strip=True)}"
        metal, category, tags = infer_metal_and_category(combined, source.default_category)
        mintage, price = _extract_mintage_and_price(combined)
        status = resolve_status(release_date, today=today, default_status=default_status)

        results.append(
            NormalizedRelease(
                external_id=_stable_external_id(href, f"{source.slug}:{title}:{date_label}"),
                title=title[:300],
                source_url=source_url[:600],
                producer_slug=source.producer_slug,
                producer_name=source.producer_name,
                summary=summary[:1000],
                category=category,
                metal=metal,
                tags=tags,
                release_date=release_date,
                release_date_label=date_label,
                status=status,
                mintage_limit=mintage,
                issue_price=price,
                image_url=image_url[:600],
                dedup_key=build_dedup_key(source.producer_slug, title, release_date),
            )
        )
    return results


class UsMintScheduleAdapter(BaseReleaseAdapter):
    adapter_key = "us_mint_schedule"

    def parse(self, payload: str, source: ReleaseSource, *, today: date | None = None) -> list[NormalizedRelease]:
        return _extract_html_cards(
            payload,
            source,
            card_selectors=("tr.product-row", ".product-schedule-item", "table tbody tr"),
            title_selectors=(".product-title", "td.product-name", "a", "h3"),
            date_selectors=(".release-date", "td.release-date", "time", "td"),
            summary_selectors=(".product-description", ".summary", "p"),
            default_status="upcoming",
            today=today,
        )


class GoldbackNewsAdapter(BaseReleaseAdapter):
    adapter_key = "goldback_news"

    def parse(self, payload: str, source: ReleaseSource, *, today: date | None = None) -> list[NormalizedRelease]:
        return _extract_html_cards(
            payload,
            source,
            card_selectors=("article", ".news-item", ".post-card"),
            title_selectors=("h2", "h3", ".post-title", "a"),
            date_selectors=("time", ".release-date", ".post-date"),
            summary_selectors=(".excerpt", ".summary", "p"),
            default_status="announced",
            today=today,
        )


class GeigerCatalogAdapter(BaseReleaseAdapter):
    adapter_key = "geiger_catalog"

    def parse(self, payload: str, source: ReleaseSource, *, today: date | None = None) -> list[NormalizedRelease]:
        return _extract_html_cards(
            payload,
            source,
            card_selectors=(".product-box", ".product-item", "article"),
            title_selectors=(".product-title", "h2", "h3", "a.product-name"),
            date_selectors=(".release-date", "time", ".availability"),
            summary_selectors=(".product-description", "p"),
            default_status="announced",
            today=today,
        )


class ScottsdaleComingSoonAdapter(BaseReleaseAdapter):
    adapter_key = "scottsdale_coming_soon"

    def parse(self, payload: str, source: ReleaseSource, *, today: date | None = None) -> list[NormalizedRelease]:
        return _extract_html_cards(
            payload,
            source,
            card_selectors=("li.product", ".product-card", "article"),
            title_selectors=(".woocommerce-loop-product__title", "h2", "h3", "a"),
            date_selectors=(".release-date", ".coming-soon-date", "time"),
            summary_selectors=(".product-excerpt", "p"),
            default_status="upcoming",
            today=today,
        )


class RoyalMintUpcomingAdapter(BaseReleaseAdapter):
    adapter_key = "royal_mint_upcoming"

    def parse(self, payload: str, source: ReleaseSource, *, today: date | None = None) -> list[NormalizedRelease]:
        return _extract_html_cards(
            payload,
            source,
            card_selectors=(".product-card", ".release-card", "article"),
            title_selectors=("h2", "h3", ".product-card__title", "a"),
            date_selectors=(".release-date", "time", ".launch-date"),
            summary_selectors=(".product-card__summary", "p"),
            default_status="upcoming",
            today=today,
        )


ADAPTER_REGISTRY: dict[str, BaseReleaseAdapter] = {
    "rss_atom_feed": RssAtomFeedAdapter(),
    "us_mint_schedule": UsMintScheduleAdapter(),
    "goldback_news": GoldbackNewsAdapter(),
    "geiger_catalog": GeigerCatalogAdapter(),
    "scottsdale_coming_soon": ScottsdaleComingSoonAdapter(),
    "royal_mint_upcoming": RoyalMintUpcomingAdapter(),
}


def get_adapter(adapter_key: str) -> BaseReleaseAdapter:
    """Look up a registered release adapter by key."""
    adapter = ADAPTER_REGISTRY.get(adapter_key)
    if adapter is None:
        raise ValueError(f"Unknown release adapter: {adapter_key}")
    return adapter
