"""OAuth connection flows (eBay Seller API, Shopify Admin API) and live API listing adapters.

All outbound traffic uses the SSRF-pinned httpx client, only talks to fixed marketplace hosts
(`api.ebay.com` / validated `*.myshopify.com`), and backs off exponentially on HTTP 429/5xx.
"""

from __future__ import annotations

import logging
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from urllib.parse import quote, urlencode

import httpx
from django.conf import settings
from django.core import signing
from django.utils import timezone

from apps.accounts.models import ProviderCredential, User, Workspace, resolve_workspace_secret
from apps.catalog.models import CollectionItem
from config.safe_http import create_safe_httpx_client

from . import channels as ch
from .listing import ListingRecord
from .models import ChannelConnection, ChannelListingLink

logger = logging.getLogger(__name__)

OAUTH_STATE_SALT = "syndication.oauth.state"
OAUTH_STATE_MAX_AGE_SECONDS = 15 * 60
SHOP_DOMAIN_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}\.myshopify\.com$")
MAX_RETRIES = 4
MAX_BACKOFF_SECONDS = 30
TOKEN_REFRESH_SKEW = timedelta(seconds=90)
EBAY_SCOPES = (
    "https://api.ebay.com/oauth/api_scope/sell.inventory "
    "https://api.ebay.com/oauth/api_scope/sell.account"
)
EBAY_ENDPOINTS = {
    "production": {"api": "https://api.ebay.com", "auth": "https://auth.ebay.com"},
    "sandbox": {"api": "https://api.sandbox.ebay.com", "auth": "https://auth.sandbox.ebay.com"},
}


class ChannelApiError(Exception):
    """A marketplace API call failed (`status` carries the upstream HTTP status when known)."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class ChannelNotConfigured(ChannelApiError):
    """Platform-level OAuth app credentials are missing for this channel (HTTP 503)."""


class OAuthStateError(ValueError):
    """The OAuth `state` is missing, expired, tampered with, or belongs to another vault/user."""


# ---------------------------------------------------------------------------
# HTTP plumbing
# ---------------------------------------------------------------------------


def _http_client() -> httpx.Client:
    """SSRF-pinned, no-redirect client (HTTPS only). Tests monkeypatch this with a MockTransport."""
    return create_safe_httpx_client(timeout=20.0, allowed_ports={443})


def request_with_backoff(
    client: httpx.Client, method: str, url: str, *, retries: int = MAX_RETRIES, **kwargs: Any
) -> httpx.Response:
    """Issue a request, retrying 429/5xx with exponential backoff (honoring `Retry-After`)."""
    resp: httpx.Response | None = None
    for attempt in range(max(1, retries)):
        try:
            resp = client.request(method, url, **kwargs)
        except httpx.TransportError as exc:
            if attempt == retries - 1:
                raise ChannelApiError(f"Network error contacting marketplace: {type(exc).__name__}.") from exc
            time.sleep(min(float(2**attempt), MAX_BACKOFF_SECONDS))
            continue
        if resp.status_code != 429 and resp.status_code < 500:
            return resp
        if attempt == retries - 1:
            break
        try:
            delay = float(resp.headers.get("Retry-After", ""))
        except ValueError:
            delay = float(2**attempt)
        time.sleep(min(max(delay, 0.0), MAX_BACKOFF_SECONDS))
    if resp is None:  # pragma: no cover - loop always assigns or raises
        raise ChannelApiError("No response from marketplace.")
    return resp


def _json(resp: httpx.Response) -> dict[str, Any]:
    try:
        data = resp.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _raise_for(resp: httpx.Response, action: str) -> None:
    if resp.status_code < 400:
        return
    body = _json(resp)
    detail = ""
    errors = body.get("errors")
    if isinstance(errors, list) and errors and isinstance(errors[0], dict):
        detail = str(errors[0].get("message") or errors[0].get("longMessage") or "")
    elif isinstance(errors, (str, dict)):
        detail = str(errors)
    elif body.get("error_description"):
        detail = str(body["error_description"])
    raise ChannelApiError(f"{action} failed (HTTP {resp.status_code}). {detail}".strip()[:300], resp.status_code)


# ---------------------------------------------------------------------------
# OAuth state + app credentials
# ---------------------------------------------------------------------------


def make_oauth_state(workspace: Workspace, user: User, channel: str, shop_domain: str = "") -> str:
    return signing.dumps(
        {"w": str(workspace.id), "u": str(user.id), "c": channel, "s": shop_domain}, salt=OAUTH_STATE_SALT
    )


def read_oauth_state(state: str, workspace: Workspace, user: User, channel: str) -> dict[str, Any]:
    try:
        payload = signing.loads(state, salt=OAUTH_STATE_SALT, max_age=OAUTH_STATE_MAX_AGE_SECONDS)
    except signing.BadSignature as exc:
        raise OAuthStateError("OAuth state is invalid or expired. Restart the connection.") from exc
    if payload.get("w") != str(workspace.id) or payload.get("u") != str(user.id) or payload.get("c") != channel:
        raise OAuthStateError("OAuth state does not match this vault or user.")
    return payload


def normalize_shop_domain(raw: str) -> str:
    shop = (raw or "").strip().lower()
    shop = re.sub(r"^https?://", "", shop).split("/", 1)[0]
    if not SHOP_DOMAIN_RE.fullmatch(shop):
        raise ValueError("Enter your Shopify domain, e.g. my-store.myshopify.com.")
    return shop


def ebay_endpoints() -> dict[str, str]:
    return EBAY_ENDPOINTS.get(getattr(settings, "EBAY_OAUTH_ENV", "production"), EBAY_ENDPOINTS["production"])


def ebay_app_credentials(workspace: Workspace) -> tuple[str, str]:
    cid = settings.EBAY_OAUTH_CLIENT_ID or resolve_workspace_secret(workspace, ProviderCredential.Provider.EBAY_CLIENT_ID)
    secret = settings.EBAY_OAUTH_CLIENT_SECRET or resolve_workspace_secret(
        workspace, ProviderCredential.Provider.EBAY_CLIENT_SECRET
    )
    if not cid or not secret or not settings.EBAY_OAUTH_RU_NAME:
        raise ChannelNotConfigured("eBay OAuth is not configured on this server (client id/secret and RuName).")
    return cid, secret


def shopify_app_credentials() -> tuple[str, str]:
    if not settings.SHOPIFY_APP_CLIENT_ID or not settings.SHOPIFY_APP_CLIENT_SECRET:
        raise ChannelNotConfigured("Shopify OAuth is not configured on this server.")
    return settings.SHOPIFY_APP_CLIENT_ID, settings.SHOPIFY_APP_CLIENT_SECRET


def shopify_redirect_uri() -> str:
    return f"{settings.APP_BASE_URL}/syndication/callback/shopify"


def start_oauth(workspace: Workspace, user: User, channel: str, shop_domain: str = "") -> dict[str, str]:
    """Return the marketplace consent URL plus the signed `state` the callback must echo back."""
    if channel == ChannelConnection.Channel.EBAY:
        cid, _ = ebay_app_credentials(workspace)
        state = make_oauth_state(workspace, user, channel)
        query = urlencode({
            "client_id": cid, "response_type": "code", "redirect_uri": settings.EBAY_OAUTH_RU_NAME,
            "scope": EBAY_SCOPES, "state": state,
        })
        return {"authorize_url": f"{ebay_endpoints()['auth']}/oauth2/authorize?{query}", "state": state}
    if channel == ChannelConnection.Channel.SHOPIFY:
        cid, _ = shopify_app_credentials()
        shop = normalize_shop_domain(shop_domain)
        state = make_oauth_state(workspace, user, channel, shop)
        query = urlencode({
            "client_id": cid, "scope": settings.SHOPIFY_OAUTH_SCOPES,
            "redirect_uri": shopify_redirect_uri(), "state": state,
        })
        return {"authorize_url": f"https://{shop}/admin/oauth/authorize?{query}", "state": state}
    raise ValueError(f"OAuth is not supported for channel '{channel}'.")


def _store_ebay_tokens(conn: ChannelConnection, body: dict[str, Any], *, previous: dict[str, Any] | None = None) -> None:
    tokens = dict(previous or {})
    tokens["access_token"] = body.get("access_token", "")
    if body.get("refresh_token"):
        tokens["refresh_token"] = body["refresh_token"]
    tokens["refresh_expires_in"] = body.get("refresh_token_expires_in")
    conn.set_tokens(tokens)
    conn.access_expires_at = timezone.now() + timedelta(seconds=int(body.get("expires_in") or 7200))


def complete_oauth(
    workspace: Workspace, user: User, channel: str, *, code: str, state: str, shop_domain: str = ""
) -> ChannelConnection:
    """Exchange the authorization `code` for tokens and persist them Fernet-encrypted."""
    payload = read_oauth_state(state, workspace, user, channel)
    with _http_client() as client:
        if channel == ChannelConnection.Channel.EBAY:
            cid, secret = ebay_app_credentials(workspace)
            resp = request_with_backoff(
                client, "POST", f"{ebay_endpoints()['api']}/identity/v1/oauth2/token",
                auth=(cid, secret),
                data={"grant_type": "authorization_code", "code": code, "redirect_uri": settings.EBAY_OAUTH_RU_NAME},
            )
            _raise_for(resp, "eBay token exchange")
            body = _json(resp)
            if not body.get("access_token") or not body.get("refresh_token"):
                raise ChannelApiError("eBay did not return usable tokens.")
            conn, _ = ChannelConnection.objects.get_or_create(workspace=workspace, channel=channel, shop_domain="")
            _store_ebay_tokens(conn, body)
        elif channel == ChannelConnection.Channel.SHOPIFY:
            shop = normalize_shop_domain(payload.get("s") or shop_domain)
            if shop_domain and normalize_shop_domain(shop_domain) != shop:
                raise OAuthStateError("Shop domain does not match the authorization request.")
            cid, secret = shopify_app_credentials()
            resp = request_with_backoff(
                client, "POST", f"https://{shop}/admin/oauth/access_token",
                json={"client_id": cid, "client_secret": secret, "code": code},
            )
            _raise_for(resp, "Shopify token exchange")
            body = _json(resp)
            if not body.get("access_token"):
                raise ChannelApiError("Shopify did not return an access token.")
            conn, _ = ChannelConnection.objects.get_or_create(workspace=workspace, channel=channel, shop_domain=shop)
            conn.set_tokens({"access_token": body["access_token"], "scope": body.get("scope", "")})
            conn.access_expires_at = None
        else:
            raise ValueError(f"OAuth is not supported for channel '{channel}'.")
    conn.status = ChannelConnection.Status.ACTIVE
    conn.last_error = ""
    conn.connected_by = user
    conn.save()
    return conn


def get_access_token(conn: ChannelConnection, *, client: httpx.Client | None = None) -> str:
    """Return a valid access token, transparently refreshing an expiring eBay token."""
    tokens = conn.get_tokens()
    access = str(tokens.get("access_token") or "")
    if conn.status == ChannelConnection.Status.REVOKED:
        raise ChannelApiError("This connection was revoked. Reconnect the account.")
    if conn.channel != ChannelConnection.Channel.EBAY:
        if not access:
            raise ChannelApiError("Connection has no access token. Reconnect the account.")
        return access
    expiring = conn.access_expires_at is None or conn.access_expires_at <= timezone.now() + TOKEN_REFRESH_SKEW
    if access and not expiring:
        return access
    return refresh_ebay_token(conn, client=client)


def refresh_ebay_token(conn: ChannelConnection, *, client: httpx.Client | None = None) -> str:
    tokens = conn.get_tokens()
    refresh = str(tokens.get("refresh_token") or "")
    if not refresh:
        _mark_reauth(conn, "Missing eBay refresh token.")
        raise ChannelApiError("eBay connection needs re-authorization.", 401)
    cid, secret = ebay_app_credentials(conn.workspace)
    owns_client = client is None
    http = client or _http_client()
    try:
        resp = request_with_backoff(
            http, "POST", f"{ebay_endpoints()['api']}/identity/v1/oauth2/token",
            auth=(cid, secret),
            data={"grant_type": "refresh_token", "refresh_token": refresh, "scope": EBAY_SCOPES},
        )
    finally:
        if owns_client:
            http.close()
    if resp.status_code in (400, 401):
        _mark_reauth(conn, "eBay refresh token was rejected.")
        raise ChannelApiError("eBay connection needs re-authorization.", resp.status_code)
    _raise_for(resp, "eBay token refresh")
    body = _json(resp)
    if not body.get("access_token"):
        raise ChannelApiError("eBay token refresh returned no access token.")
    _store_ebay_tokens(conn, body, previous=tokens)
    conn.status = ChannelConnection.Status.ACTIVE
    conn.last_error = ""
    conn.save(update_fields=["encrypted_tokens", "access_expires_at", "status", "last_error", "updated_at"])
    return str(body["access_token"])


def _mark_reauth(conn: ChannelConnection, message: str) -> None:
    conn.status = ChannelConnection.Status.NEEDS_REAUTH
    conn.last_error = message[:300]
    conn.save(update_fields=["status", "last_error", "updated_at"])


# ---------------------------------------------------------------------------
# API adapters
# ---------------------------------------------------------------------------


@dataclass
class PushResult:
    external_id: str
    external_variant_id: str = ""
    external_offer_id: str = ""
    price: Decimal | None = None
    message: str = ""


def spot_peg_price(item: CollectionItem, spot_map: dict[str, Decimal], premium: Decimal) -> Decimal:
    """`fine_troy_oz * spot + premium` per unit (raises when spot or fine weight is unavailable)."""
    spot = spot_map.get(item.metal_type)
    if spot is None or not item.fine_troy_oz or item.fine_troy_oz <= 0:
        raise ChannelApiError("Spot pricing needs bullion metal weight and a live spot quote.")
    return (item.fine_troy_oz * spot + premium).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class ApiAdapter(ABC):
    channel: str = ""

    def __init__(self, connection: ChannelConnection, *, client: httpx.Client | None = None) -> None:
        self.connection = connection
        self._client = client

    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = _http_client()
        return self._client

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    @abstractmethod
    def push(self, record: ListingRecord, link: ChannelListingLink | None, options: dict[str, Any]) -> PushResult: ...

    @abstractmethod
    def update_price(self, link: ChannelListingLink, price: Decimal) -> None: ...


class EbayApiAdapter(ApiAdapter):
    """eBay Sell Inventory API: InventoryItem (with Item Specifics aspects) + Offer (+ publish)."""

    channel = ch.EBAY_API
    MARKETPLACE_ID = "EBAY_US"
    CURRENCY = "USD"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {get_access_token(self.connection, client=self._http())}",
            "Content-Language": "en-US",
            "Accept": "application/json",
        }

    def _url(self, path: str) -> str:
        return f"{ebay_endpoints()['api']}/sell/inventory/v1/{path}"

    @staticmethod
    def build_inventory_item(record: ListingRecord) -> dict[str, Any]:
        aspects = {name: [value] for name, value in record.specifics.items() if value}
        product: dict[str, Any] = {
            "title": record.title[:80],
            "description": record.description,
            "aspects": aspects,
        }
        if record.image_urls:
            product["imageUrls"] = record.image_urls[:12]
        bullion = record.item.category in (CollectionItem.Category.BAR, CollectionItem.Category.ROUND)
        return {
            "availability": {"shipToLocationAvailability": {"quantity": record.quantity}},
            "condition": "NEW" if bullion else "USED_EXCELLENT",
            "product": product,
        }

    def _offer_body(self, record: ListingRecord, price: Decimal) -> dict[str, Any]:
        from .adapters import ebay_category_id

        cfg = self.connection.config or {}
        body: dict[str, Any] = {
            "sku": record.sku,
            "marketplaceId": self.MARKETPLACE_ID,
            "format": "FIXED_PRICE",
            "availableQuantity": record.quantity,
            "categoryId": str(cfg.get("category_id") or ebay_category_id(record.item)),
            "listingDescription": record.description,
            "pricingSummary": {"price": {"value": format(price, "f"), "currency": self.CURRENCY}},
        }
        policies = {
            "fulfillmentPolicyId": cfg.get("fulfillment_policy_id"),
            "paymentPolicyId": cfg.get("payment_policy_id"),
            "returnPolicyId": cfg.get("return_policy_id"),
        }
        if all(policies.values()):
            body["listingPolicies"] = policies
        if cfg.get("merchant_location_key"):
            body["merchantLocationKey"] = cfg["merchant_location_key"]
        return body

    def _publishable(self) -> bool:
        cfg = self.connection.config or {}
        return bool(
            cfg.get("fulfillment_policy_id") and cfg.get("payment_policy_id")
            and cfg.get("return_policy_id") and cfg.get("merchant_location_key")
        )

    def _find_offer_id(self, sku: str) -> str:
        resp = request_with_backoff(
            self._http(), "GET", self._url("offer"), params={"sku": sku, "marketplace_id": self.MARKETPLACE_ID},
            headers=self._headers(),
        )
        if resp.status_code == 404:
            return ""
        _raise_for(resp, "eBay offer lookup")
        offers = _json(resp).get("offers") or []
        return str(offers[0].get("offerId", "")) if offers else ""

    def push(self, record: ListingRecord, link: ChannelListingLink | None, options: dict[str, Any]) -> PushResult:
        sku = quote(record.sku, safe="")
        resp = request_with_backoff(
            self._http(), "PUT", self._url(f"inventory_item/{sku}"),
            headers=self._headers(), json=self.build_inventory_item(record),
        )
        _raise_for(resp, "eBay inventory item")

        offer_id = (link.external_offer_id if link else "") or self._find_offer_id(record.sku)
        body = self._offer_body(record, record.price)
        if offer_id:
            resp = request_with_backoff(
                self._http(), "PUT", self._url(f"offer/{quote(offer_id, safe='')}"), headers=self._headers(), json=body
            )
            _raise_for(resp, "eBay offer update")
        else:
            resp = request_with_backoff(
                self._http(), "POST", self._url("offer"), headers=self._headers(), json=body
            )
            _raise_for(resp, "eBay offer create")
            offer_id = str(_json(resp).get("offerId") or "")
            if not offer_id:
                raise ChannelApiError("eBay did not return an offerId.")

        listing_id = link.external_id if link and link.external_id else ""
        message = "Offer saved."
        if not listing_id:
            if options.get("publish", True) and self._publishable():
                resp = request_with_backoff(
                    self._http(), "POST", self._url(f"offer/{quote(offer_id, safe='')}/publish"),
                    headers=self._headers(),
                )
                _raise_for(resp, "eBay offer publish")
                listing_id = str(_json(resp).get("listingId") or "")
                message = "Listing published."
            else:
                message = (
                    "Draft offer created. Add eBay business policies and a merchant location in the "
                    "connection settings to publish."
                )
        return PushResult(
            external_id=listing_id or offer_id, external_offer_id=offer_id, price=record.price, message=message
        )

    def update_price(self, link: ChannelListingLink, price: Decimal) -> None:
        if not link.external_offer_id:
            raise ChannelApiError("eBay offer id is unknown for this link.")
        payload = {"pricingSummary": {"price": {"value": format(price, "f"), "currency": self.CURRENCY}}}
        # `updateOffer` is a full replace; fetch then patch the price to avoid wiping fields.
        got = request_with_backoff(
            self._http(), "GET", self._url(f"offer/{quote(link.external_offer_id, safe='')}"), headers=self._headers()
        )
        _raise_for(got, "eBay offer fetch")
        body = _json(got)
        body.pop("offerId", None)
        body.pop("status", None)
        body.pop("listing", None)
        body.update(payload)
        resp = request_with_backoff(
            self._http(), "PUT", self._url(f"offer/{quote(link.external_offer_id, safe='')}"),
            headers=self._headers(), json=body,
        )
        _raise_for(resp, "eBay price update")


class ShopifyAdapter(ApiAdapter):
    """Shopify Admin REST API: Product + variant + Metafields, plus spot-pegged variant price updates."""

    channel = ch.SHOPIFY
    METAFIELD_NAMESPACE = "stackers"

    def _base(self) -> str:
        shop = normalize_shop_domain(self.connection.shop_domain)
        return f"https://{shop}/admin/api/{settings.SHOPIFY_API_VERSION}"

    def _headers(self) -> dict[str, str]:
        return {
            "X-Shopify-Access-Token": get_access_token(self.connection),
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    @classmethod
    def build_metafields(cls, record: ListingRecord) -> list[dict[str, str]]:
        fields = []
        for name, value in record.specifics.items():
            if not value:
                continue
            key = re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_")[:30]
            fields.append({
                "namespace": cls.METAFIELD_NAMESPACE, "key": key,
                "type": "single_line_text_field", "value": str(value)[:250],
            })
        return fields

    def _location_id(self) -> str:
        cfg = self.connection.config or {}
        if cfg.get("location_id"):
            return str(cfg["location_id"])
        resp = request_with_backoff(self._http(), "GET", f"{self._base()}/locations.json", headers=self._headers())
        _raise_for(resp, "Shopify locations")
        locations = _json(resp).get("locations") or []
        if not locations:
            return ""
        loc = str(locations[0].get("id", ""))
        self.connection.config = {**cfg, "location_id": loc}
        self.connection.save(update_fields=["config", "updated_at"])
        return loc

    def _set_inventory(self, inventory_item_id: Any, quantity: int) -> str:
        location = self._location_id()
        if not location or not inventory_item_id:
            return "Inventory level not set (no location)."
        resp = request_with_backoff(
            self._http(), "POST", f"{self._base()}/inventory_levels/set.json", headers=self._headers(),
            json={"location_id": int(location), "inventory_item_id": int(inventory_item_id), "available": quantity},
        )
        if resp.status_code >= 400:
            return f"Inventory level not set (HTTP {resp.status_code})."
        return ""

    def _price_for(self, record: ListingRecord, options: dict[str, Any]) -> Decimal:
        if options.get("pricing_mode") == ChannelListingLink.PricingMode.SPOT_PLUS_PREMIUM:
            return spot_peg_price(
                record.item, options.get("spot_map") or {}, Decimal(str(options.get("premium_amount") or "0"))
            )
        return record.price

    def push(self, record: ListingRecord, link: ChannelListingLink | None, options: dict[str, Any]) -> PushResult:
        price = self._price_for(record, options)
        product: dict[str, Any] = {
            "title": record.title,
            "body_html": "<p>" + record.description.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>") + "</p>",
            "vendor": "Stackers Stash",
            "product_type": record.item.get_category_display(),
            "tags": ", ".join(sorted({str(t) for t in (record.item.tags or [])})[:20]),
            "status": "active",
            "metafields": self.build_metafields(record),
        }
        if link and link.external_id:
            product["id"] = int(link.external_id)
            resp = request_with_backoff(
                self._http(), "PUT", f"{self._base()}/products/{int(link.external_id)}.json",
                headers=self._headers(), json={"product": product},
            )
            _raise_for(resp, "Shopify product update")
            variant_id = link.external_variant_id
            if variant_id:
                self.update_price(link, price)
            return PushResult(
                external_id=link.external_id, external_variant_id=variant_id, price=price, message="Product updated."
            )
        product["variants"] = [{
            "price": format(price, "f"), "sku": record.sku, "inventory_management": "shopify",
            "requires_shipping": True,
        }]
        product["images"] = [{"src": url} for url in record.image_urls]
        resp = request_with_backoff(
            self._http(), "POST", f"{self._base()}/products.json", headers=self._headers(), json={"product": product}
        )
        _raise_for(resp, "Shopify product create")
        created = _json(resp).get("product") or {}
        if not created.get("id"):
            raise ChannelApiError("Shopify did not return a product id.")
        variants = created.get("variants") or [{}]
        note = self._set_inventory(variants[0].get("inventory_item_id"), record.quantity)
        return PushResult(
            external_id=str(created["id"]), external_variant_id=str(variants[0].get("id", "")),
            price=price, message=("Product created. " + note).strip(),
        )

    def update_price(self, link: ChannelListingLink, price: Decimal) -> None:
        if not link.external_variant_id:
            raise ChannelApiError("Shopify variant id is unknown for this link.")
        resp = request_with_backoff(
            self._http(), "PUT", f"{self._base()}/variants/{int(link.external_variant_id)}.json",
            headers=self._headers(), json={"variant": {"id": int(link.external_variant_id), "price": format(price, "f")}},
        )
        _raise_for(resp, "Shopify price update")


API_ADAPTERS: dict[str, type[ApiAdapter]] = {
    ch.EBAY_API: EbayApiAdapter,
    ch.SHOPIFY: ShopifyAdapter,
}

__all__ = [
    "API_ADAPTERS", "ChannelApiError", "ChannelNotConfigured", "EbayApiAdapter", "OAuthStateError",
    "PushResult", "ShopifyAdapter", "complete_oauth", "get_access_token", "request_with_backoff",
    "spot_peg_price", "start_oauth",
]
