import time

from django.conf import settings
from django.http import HttpResponseNotFound
from ninja import NinjaAPI

from apps.accounts.admin_api import admin_router
from apps.accounts.api import auth_router, feedback_router, settings_router
from apps.accounts.auth import RateLimitExceeded
from apps.accounts.billing_api import BILLING_RAIL_CONFLICT, BillingRailConflict, billing_router
from apps.accounts.models import PlanLimitExceeded
from apps.accounts.platform_vision import PlatformVisionQuotaExceeded
from apps.accounts.social_webauthn import social_webauthn_router
from apps.alerts.api import alerts_router
from apps.catalog.api import catalog_router
from apps.catalog.holds import HOLD_PERIOD_ACTIVE, HoldPeriodActive
from apps.catalog.showcase_api import public_showcase_router
from apps.dealer_desk.api import dealer_router
from apps.developer.api import developer_router, integrations_router, public_items_router
from apps.emergency.api import emergency_public_router, emergency_router
from apps.grading.api import grading_router
from apps.group_grading.api import group_grading_router
from apps.liquidity.api import liquidity_router
from apps.pos.api import pos_router
from apps.registry.api import registry_router, wantlist_router
from apps.releases.api import releases_router
from apps.reports.api import reports_router
from apps.syndication.api import syndication_router
from apps.tax.api import tax_router
from apps.valuation.api import analytics_router, valuation_router
from apps.vision.api import vision_router
from config.metrics import record_http_request
from config.public_status import public_status_router
from config.public_tools import public_tools_router


def api_security_headers_middleware(get_response):
    """Apply no-store API cache headers, defensive headers, and production OpenAPI doc gating."""

    def middleware(request):
        # Trailing-slash APIs (`/api/v1/dealer/buy-tickets/`); accept both forms.
        for prefix in (
            "/api/v1/dealer/",
            "/api/v1/pos/",
            "/api/v1/syndication/",
            "/api/v1/developer/",
            "/api/v1/integrations/",
            "/api/v1/liquidity/",
            "/api/v1/grading/",
            "/api/v1/reports/",
            "/api/v1/emergency/",
        ):
            if request.path_info.startswith(prefix) and len(request.path_info) > len(prefix):
                if request.path_info.endswith("/"):
                    request.path_info = request.path_info.rstrip("/")
        if not settings.DEBUG and request.path.rstrip("/") in {
            "/api/v1/docs",
            "/api/v1/openapi.json",
        }:
            return HttpResponseNotFound("Not Found")
        started = time.monotonic()
        response = get_response(request)
        if request.path.startswith("/api/"):
            record_http_request(response.status_code, time.monotonic() - started)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.setdefault("X-Frame-Options", "DENY")
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.path.startswith("/api/v1/public/"):
            response["X-Robots-Tag"] = "noindex, nofollow"
        if request.path.startswith("/api/"):
            if request.path != "/api/v1/public/spots" and not request.path.startswith("/api/corpus/"):
                response["Cache-Control"] = "no-store"
            if settings.DEBUG and request.path.rstrip("/") == "/api/v1/docs":
                pass
            else:
                response.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        return response

    return middleware


api = NinjaAPI(
    title="Stacker Stash API",
    version="1.0.0",
    description="Enterprise-grade multi-tenant API for coins, paper currency, and bullion collection tracking.",
    docs_url="/docs" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
)


@api.exception_handler(RateLimitExceeded)
def handle_rate_limit_exceeded(request, exc: RateLimitExceeded):
    resp = api.create_response(
        request,
        {"detail": exc.detail},
        status=429,
    )
    resp["Retry-After"] = str(exc.retry_after)
    return resp


@api.exception_handler(PlanLimitExceeded)
def handle_plan_limit_exceeded(request, exc: PlanLimitExceeded):
    body = {
        "detail": exc.detail,
        "code": "PLAN_LIMIT_REACHED",
        "limit_type": exc.limit_type,
        "current_usage": exc.current_usage,
        "limit": exc.limit,
        "current_tier": exc.current_tier,
    }
    if getattr(exc, "required_tier", None):
        body["required_tier"] = exc.required_tier
    return api.create_response(request, body, status=402)


@api.exception_handler(PlatformVisionQuotaExceeded)
def handle_platform_vision_quota(request, exc: PlatformVisionQuotaExceeded):
    return api.create_response(
        request,
        {
            "detail": exc.detail,
            "code": "PLATFORM_VISION_QUOTA",
            "current_usage": exc.current_usage,
            "limit": exc.limit,
            "current_tier": exc.current_tier,
            "reset_at": exc.reset_at.isoformat(),
        },
        status=402,
    )


@api.exception_handler(HoldPeriodActive)
def handle_hold_period_active(request, exc: HoldPeriodActive):
    return api.create_response(
        request,
        {
            "detail": exc.detail,
            "code": HOLD_PERIOD_ACTIVE,
            "hold_until": exc.hold_until.isoformat(),
            "item_ids": exc.item_ids,
        },
        status=409,
    )


@api.exception_handler(BillingRailConflict)
def handle_billing_rail_conflict(request, exc: BillingRailConflict):
    return api.create_response(
        request,
        {
            "detail": exc.detail,
            "code": BILLING_RAIL_CONFLICT,
            "locked_source": exc.locked_source,
            "allowed_actions": exc.allowed_actions,
        },
        status=409,
    )


api.add_router("/auth", auth_router)
api.add_router("/auth", social_webauthn_router)
api.add_router("/feedback", feedback_router)
api.add_router("/admin", admin_router)
api.add_router("/billing", billing_router)
api.add_router("/settings", settings_router)
api.add_router("/catalog", catalog_router)
api.add_router("/valuation", valuation_router)
api.add_router("/analytics", analytics_router)
api.add_router("/alerts", alerts_router)
api.add_router("/vision", vision_router)
api.add_router("/public", public_showcase_router)
api.add_router("/public", public_items_router)
api.add_router("/public", public_status_router)
api.add_router("/public", public_tools_router)
api.add_router("/developer", developer_router)
api.add_router("/integrations", integrations_router)
api.add_router("/tax", tax_router)
api.add_router("/dealer", dealer_router)
api.add_router("/pos", pos_router)
api.add_router("/registry", registry_router)
api.add_router("/wantlist", wantlist_router)
api.add_router("/syndication", syndication_router)
api.add_router("/liquidity", liquidity_router)
api.add_router("/grading", grading_router)
api.add_router("/group-grading", group_grading_router)
api.add_router("/reports", reports_router)
api.add_router("/emergency", emergency_router)
api.add_router("/public/emergency", emergency_public_router)
api.add_router("/releases", releases_router)

