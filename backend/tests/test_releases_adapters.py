from datetime import date

import httpx
import pytest
import respx

from apps.releases.adapters import (
    BaseReleaseAdapter,
    _parse_pub_datetime,
    fetch_release_payload,
    get_adapter,
    infer_metal_and_category,
    infer_producer_from_text,
    parse_flexible_date,
    resolve_status,
)
from apps.releases.models import ReleaseSource


def _make_source(adapter_key: str, producer_slug: str = "test-mint", producer_name: str = "Test Mint") -> ReleaseSource:
    return ReleaseSource(
        slug=f"src-{adapter_key}",
        name="Test Source",
        producer_slug=producer_slug,
        producer_name=producer_name,
        adapter_key=adapter_key,
        feed_url="https://example.com/feed",
        website_url="https://example.com",
        default_category="bullion",
    )


def test_fetch_release_payload_validates_scheme_and_fetches():
    with pytest.raises(ValueError, match="Invalid feed URL"):
        fetch_release_payload("ftp://example.com/feed")

    with respx.mock(assert_all_called=True) as router:
        router.get("https://example.com/feed").mock(
            return_value=httpx.Response(200, text="<rss><channel></channel></rss>")
        )
        body = fetch_release_payload("https://example.com/feed")
        assert "<rss>" in body


def test_rss_and_atom_adapter_parses_fixtures():
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>CoinNews</title>
        <item>
          <title>2027 Royal Canadian Mint Silver Maple Leaf Proof</title>
          <link>https://www.coinnews.net/rcm-maple-2027</link>
          <guid>rcm-2027-maple</guid>
          <description>Limited to 5,000 coins at $125.00 releasing March 15, 2027.</description>
          <pubDate>Fri, 01 Jan 2027 10:00:00 GMT</pubDate>
          <enclosure url="https://www.coinnews.net/img/maple.jpg" type="image/jpeg" />
        </item>
        <item>
          <title></title>
          <link>https://www.coinnews.net/skip</link>
        </item>
      </channel>
    </rss>"""

    atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <title>Bullion News</title>
      <entry>
        <title>Perth Mint 2027 Gold Kangaroo Release</title>
        <link href="https://agaunews.com/perth-kangaroo-2027" />
        <id>perth-kangaroo-2027</id>
        <summary>New gold bullion coin.</summary>
        <published>2027-01-01T08:00:00Z</published>
      </entry>
      <entry>
        <title>Missing Link Entry</title>
      </entry>
    </feed>"""

    adapter = get_adapter("rss_atom_feed")
    src = _make_source("rss_atom_feed", "coinnews", "CoinNews.net")

    rss_items = adapter.parse(rss_xml, src, today=date(2027, 1, 1))
    assert len(rss_items) == 1
    assert rss_items[0].producer_slug == "royal-canadian-mint"
    assert rss_items[0].metal == "silver"
    assert rss_items[0].category == "silver"
    assert rss_items[0].release_date == date(2027, 3, 15)
    assert rss_items[0].status == "upcoming"
    assert rss_items[0].mintage_limit == "5,000"
    assert rss_items[0].issue_price == "$125.00"
    assert rss_items[0].image_url == "https://www.coinnews.net/img/maple.jpg"

    atom_items = adapter.parse(atom_xml, src, today=date(2027, 1, 1))
    assert len(atom_items) == 1
    assert atom_items[0].producer_slug == "perth-mint"
    assert atom_items[0].metal == "gold"
    assert atom_items[0].status == "announced"


def test_dedicated_html_adapters_parse_fixtures():
    us_mint_html = """
    <table><tbody>
      <tr class="product-row">
        <td class="product-name"><a href="/shop/morgan-2027">2027 Morgan Silver Dollar Proof</a></td>
        <td class="release-date">2027-06-10</td>
        <td><p class="product-description">Mintage: 175,000 at $85.00</p></td>
      </tr>
      <tr class="product-row">
        <td class="product-name"></td>
      </tr>
      <tr class="product-row">
        <td>No title cell</td>
      </tr>
    </tbody></table>"""
    us_items = get_adapter("us_mint_schedule").parse(
        us_mint_html, _make_source("us_mint_schedule", "us-mint", "U.S. Mint"), today=date(2027, 1, 1)
    )
    assert len(us_items) == 1
    assert us_items[0].release_date == date(2027, 6, 10)
    assert us_items[0].status == "upcoming"
    assert us_items[0].metal == "silver"

    goldback_html = """
    <article>
      <h2><a href="/news/arizona-goldback">Arizona Goldback Series Launch</a></h2>
      <time>Q2 2027</time>
      <p class="excerpt">New state Goldback currency series.</p>
    </article>"""
    gb_items = get_adapter("goldback_news").parse(
        goldback_html, _make_source("goldback_news", "goldback", "Goldback"), today=date(2027, 1, 1)
    )
    assert len(gb_items) == 1
    assert gb_items[0].category == "currency"
    assert gb_items[0].metal == "gold"
    assert gb_items[0].release_date is None
    assert gb_items[0].release_date_label == "Q2 2027"
    assert gb_items[0].status == "announced"

    geiger_html = """
    <div class="product-box">
      <a class="product-name" href="/en/noahs-ark-2027">2027 Noah's Ark 1 oz Silver Coin</a>
      <img src="/img/noah.jpg" />
      <p class="product-description">Geiger Edelmetalle 2027 issue.</p>
    </div>"""
    geiger_items = get_adapter("geiger_catalog").parse(
        geiger_html, _make_source("geiger_catalog", "geiger", "Geiger Edelmetalle"), today=date(2027, 1, 1)
    )
    assert len(geiger_items) == 1
    assert geiger_items[0].image_url == "https://example.com/img/noah.jpg"

    scottsdale_html = """
    <li class="product">
      <h2 class="woocommerce-loop-product__title"><a href="/product/stacker-2027">2027 10 oz Platinum Stacker</a></h2>
      <span class="release-date">2026-12-01</span>
    </li>"""
    sc_items = get_adapter("scottsdale_coming_soon").parse(
        scottsdale_html, _make_source("scottsdale_coming_soon", "scottsdale-mint", "Scottsdale Mint"), today=date(2027, 1, 1)
    )
    assert len(sc_items) == 1
    assert sc_items[0].status == "released"
    assert sc_items[0].metal == "platinum"

    royal_html = """
    <div class="product-card">
      <h3 class="product-card__title">2027 Britannia Palladium 1 oz</h3>
      <span class="release-date">2027-02-01</span>
    </div>"""
    rm_items = get_adapter("royal_mint_upcoming").parse(
        royal_html, _make_source("royal_mint_upcoming", "royal-mint", "The Royal Mint"), today=date(2027, 1, 1)
    )
    assert len(rm_items) == 1
    assert rm_items[0].metal == "palladium"


def test_helper_edge_cases():
    assert infer_producer_from_text("Unknown mint coin", "fallback", "Fallback") == ("fallback", "Fallback")
    assert infer_metal_and_category("Silverback 2027 note")[:2] == ("silver", "currency")
    assert infer_metal_and_category("Copper round")[:2] == ("copper", "copper")
    assert infer_metal_and_category("2027 Banknote issue")[:2] == ("", "currency")
    assert infer_metal_and_category("Mystery collectible", "coin")[:2] == ("", "coin")
    assert parse_flexible_date("") == (None, "")
    assert parse_flexible_date("Fri, 01 Jan 2027 00:00:00 GMT")[0] == date(2027, 1, 1)
    assert resolve_status(None, default_status="announced") == "announced"
    assert _parse_pub_datetime("") is None
    assert _parse_pub_datetime("Fri, 01 Jan 2027 10:00:00") is not None
    assert _parse_pub_datetime("2027-01-01T10:00:00") is not None
    assert _parse_pub_datetime("not-a-date") is None
    assert get_adapter("us_mint_schedule").parse("<div>empty</div>", _make_source("us_mint_schedule")) == []
    with pytest.raises(NotImplementedError):
        BaseReleaseAdapter().parse("", _make_source("rss_atom_feed"))
    with pytest.raises(ValueError, match="Unknown release adapter"):
        get_adapter("does_not_exist")
