from __future__ import annotations

from datetime import datetime

from django.utils import timezone
from ninja import Router, Schema

from apps.accounts.auth import enforce_rate_limit
from config.health import check_db_health
from config.metrics import get_jobs_heartbeat_age, get_latest_spot_age_seconds

public_status_router = Router(tags=["Public Status"])


class StatusComponentOut(Schema):
    id: str
    name: str
    status: str
    message: str


class PublicStatusOut(Schema):
    status: str
    checked_at: datetime
    components: list[StatusComponentOut]


def _classify_spot_status(age_seconds: float | None) -> tuple[str, str]:
    if age_seconds is None:
        return "outage", "Spot prices are currently unavailable."
    if age_seconds < 15 * 60:
        return "operational", "Spot prices are up to date."
    if age_seconds < 60 * 60:
        return "degraded", "Spot price updates are slightly delayed."
    return "outage", "Spot price updates are currently delayed."


def _classify_jobs_status(age_seconds: float | None) -> tuple[str, str]:
    if age_seconds is None:
        return "outage", "Background job heartbeat is unavailable."
    if age_seconds < 2 * 60:
        return "operational", "Background jobs are running normally."
    if age_seconds < 5 * 60:
        return "degraded", "Background jobs are experiencing minor delays."
    return "outage", "Background jobs are currently unavailable."


def _combine_status(statuses: list[str]) -> str:
    if "outage" in statuses:
        return "outage"
    if "degraded" in statuses:
        return "degraded"
    return "operational"


@public_status_router.get("/status", response=PublicStatusOut)
def get_public_status(request):
    enforce_rate_limit(request, "public_status")
    db_ok, _ = check_db_health()
    api_status = "operational" if db_ok else "outage"
    api_msg = "API is reachable and responding." if db_ok else "API service is currently degraded."

    spot_status, spot_msg = _classify_spot_status(get_latest_spot_age_seconds())
    jobs_status, jobs_msg = _classify_jobs_status(get_jobs_heartbeat_age())

    components = [
        StatusComponentOut(id="api", name="API", status=api_status, message=api_msg),
        StatusComponentOut(
            id="spot_prices",
            name="Spot Prices",
            status=spot_status,
            message=spot_msg,
        ),
        StatusComponentOut(
            id="background_jobs",
            name="Background Jobs",
            status=jobs_status,
            message=jobs_msg,
        ),
    ]
    return PublicStatusOut(
        status=_combine_status([c.status for c in components]),
        checked_at=timezone.now(),
        components=components,
    )
