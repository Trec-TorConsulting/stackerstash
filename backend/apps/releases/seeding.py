from __future__ import annotations

from typing import Any

from apps.releases.models import ReleaseSource

DEFAULT_RELEASE_SOURCES: list[dict[str, Any]] = [
    {
        "slug": "us-mint-schedule",
        "name": "U.S. Mint Product Schedule",
        "producer_slug": "us-mint",
        "producer_name": "U.S. Mint",
        "adapter_key": "us_mint_schedule",
        "feed_url": "https://www.usmint.gov/learn/product-schedule",
        "website_url": "https://www.usmint.gov/learn/product-schedule",
        "default_category": "coin",
        "is_enabled": True,
        "metadata": {"region": "US", "priority": 1},
    },
    {
        "slug": "geiger-edelmetalle",
        "name": "Geiger Edelmetalle New Releases",
        "producer_slug": "geiger",
        "producer_name": "Geiger Edelmetalle",
        "adapter_key": "geiger_catalog",
        "feed_url": "https://www.geiger-edelmetalle.de/en/online-shop/new-products",
        "website_url": "https://www.geiger-edelmetalle.de",
        "default_category": "bullion",
        "is_enabled": True,
        "metadata": {"region": "DE", "priority": 2},
    },
    {
        "slug": "goldbacks-official",
        "name": "Goldbacks & Silverback Announcements",
        "producer_slug": "goldback",
        "producer_name": "Goldback",
        "adapter_key": "goldback_news",
        "feed_url": "https://www.goldback.com/news",
        "website_url": "https://www.goldback.com",
        "default_category": "currency",
        "is_enabled": True,
        "metadata": {"region": "US", "priority": 3},
    },
    {
        "slug": "scottsdale-mint",
        "name": "Scottsdale Mint Coming Soon",
        "producer_slug": "scottsdale-mint",
        "producer_name": "Scottsdale Mint",
        "adapter_key": "scottsdale_coming_soon",
        "feed_url": "https://www.scottsdalemint.com/coming-soon/",
        "website_url": "https://www.scottsdalemint.com",
        "default_category": "bullion",
        "is_enabled": True,
        "metadata": {"region": "US", "priority": 4},
    },
    {
        "slug": "the-royal-mint",
        "name": "The Royal Mint New Releases",
        "producer_slug": "royal-mint",
        "producer_name": "The Royal Mint",
        "adapter_key": "royal_mint_upcoming",
        "feed_url": "https://www.royalmint.com/new-releases/",
        "website_url": "https://www.royalmint.com",
        "default_category": "coin",
        "is_enabled": True,
        "metadata": {"region": "UK", "priority": 5},
    },
    {
        "slug": "coinnews-rss",
        "name": "CoinNews.net RSS",
        "producer_slug": "coinnews",
        "producer_name": "CoinNews.net",
        "adapter_key": "rss_atom_feed",
        "feed_url": "https://www.coinnews.net/feed/",
        "website_url": "https://www.coinnews.net",
        "default_category": "coin",
        "is_enabled": True,
        "metadata": {"aggregator": True, "priority": 10},
    },
    {
        "slug": "agaunews-rss",
        "name": "AgAuNEWS Bullion & Coin Feed",
        "producer_slug": "agaunews",
        "producer_name": "AgAuNEWS",
        "adapter_key": "rss_atom_feed",
        "feed_url": "https://agaunews.com/feed/",
        "website_url": "https://agaunews.com",
        "default_category": "bullion",
        "is_enabled": True,
        "metadata": {"aggregator": True, "priority": 11},
    },
    {
        "slug": "coinweek-rss",
        "name": "CoinWeek Numismatic Feed",
        "producer_slug": "coinweek",
        "producer_name": "CoinWeek",
        "adapter_key": "rss_atom_feed",
        "feed_url": "https://coinweek.com/feed/",
        "website_url": "https://coinweek.com",
        "default_category": "coin",
        "is_enabled": True,
        "metadata": {"aggregator": True, "priority": 12},
    },
    {
        "slug": "mintnewsblog-rss",
        "name": "MintNewsBlog Feed",
        "producer_slug": "mintnewsblog",
        "producer_name": "MintNewsBlog",
        "adapter_key": "rss_atom_feed",
        "feed_url": "https://mintnewsblog.com/feed/",
        "website_url": "https://mintnewsblog.com",
        "default_category": "coin",
        "is_enabled": True,
        "metadata": {"aggregator": True, "priority": 13},
    },
    {
        "slug": "coinworld-rss",
        "name": "Coin World News RSS",
        "producer_slug": "coinworld",
        "producer_name": "Coin World",
        "adapter_key": "rss_atom_feed",
        "feed_url": "https://www.coinworld.com/news/rss",
        "website_url": "https://www.coinworld.com",
        "default_category": "coin",
        "is_enabled": True,
        "metadata": {"aggregator": True, "priority": 14},
    },
]


def seed_release_sources(source_model: type[ReleaseSource] | None = None) -> tuple[int, int]:
    """Idempotently seed default release sources. Returns (created_count, updated_count)."""
    model = source_model or ReleaseSource
    created_count = 0
    updated_count = 0
    for entry in DEFAULT_RELEASE_SOURCES:
        defaults = {k: v for k, v in entry.items() if k != "slug"}
        _, created = model.objects.update_or_create(slug=entry["slug"], defaults=defaults)
        if created:
            created_count += 1
        else:
            updated_count += 1
    return created_count, updated_count
