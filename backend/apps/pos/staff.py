"""Staff PIN profiles, short-lived staff tokens and the append-only `StaffAuditLog` service."""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from django.contrib.auth.hashers import check_password, make_password
from django.core import signing
from django.utils import timezone

from apps.accounts.models import Workspace

from .models import StaffAuditLog, StaffPinProfile

PIN_RE = re.compile(r"^\d{4,6}$")
MAX_FAILED_ATTEMPTS = 5
LOCKOUT = timedelta(minutes=5)
STAFF_TOKEN_SALT = "pos.staff-token"  # noqa: S105  # nosec B105
# Offline devices keep working with the last token they obtained; sync accepts it for this long.
STAFF_TOKEN_MAX_AGE_SECONDS = 7 * 24 * 3600


class StaffError(Exception):
    """Invalid PIN/staff operation (HTTP 400/401/423 at the API layer)."""

    def __init__(self, message: str, *, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def validate_pin_format(pin: str) -> str:
    pin = (pin or "").strip()
    if not PIN_RE.match(pin):
        raise StaffError("PIN must be 4 to 6 digits.")
    return pin


def create_staff(workspace: Workspace, *, display_name: str, pin: str, role: str) -> StaffPinProfile:
    pin = validate_pin_format(pin)
    name = display_name.strip()
    if not name:
        raise StaffError("Display name is required.")
    if role not in StaffPinProfile.Role.values:
        raise StaffError("Invalid role.")
    for other in StaffPinProfile.objects.filter(workspace=workspace, is_active=True):
        if check_password(pin, other.pin_hash):
            raise StaffError("That PIN is already in use by another staff member.")
    return StaffPinProfile.objects.create(
        workspace=workspace, display_name=name[:80], pin_hash=make_password(pin), role=role
    )


def set_pin(staff: StaffPinProfile, pin: str) -> None:
    pin = validate_pin_format(pin)
    for other in StaffPinProfile.objects.filter(workspace=staff.workspace_id, is_active=True).exclude(pk=staff.pk):
        if check_password(pin, other.pin_hash):
            raise StaffError("That PIN is already in use by another staff member.")
    staff.pin_hash = make_password(pin)
    staff.failed_attempts = 0
    staff.locked_until = None
    staff.save(update_fields=["pin_hash", "failed_attempts", "locked_until"])


def _register_failure(staff: StaffPinProfile) -> None:
    staff.failed_attempts += 1
    if staff.failed_attempts >= MAX_FAILED_ATTEMPTS:
        staff.locked_until = timezone.now() + LOCKOUT
        staff.failed_attempts = 0
    staff.save(update_fields=["failed_attempts", "locked_until"])


def verify_pin(workspace: Workspace, pin: str, *, staff_id=None) -> StaffPinProfile:
    """Return the matching active staff profile or raise `StaffError` (401 invalid / 423 locked)."""
    pin = (pin or "").strip()
    qs = StaffPinProfile.objects.filter(workspace=workspace, is_active=True)
    if staff_id is not None:
        staff = qs.filter(pk=staff_id).first()
        if staff is None:
            raise StaffError("Invalid staff or PIN.", status=401)
        if staff.locked_until and staff.locked_until > timezone.now():
            raise StaffError("Staff profile temporarily locked after repeated failed PIN attempts.", status=423)
        if PIN_RE.match(pin) and check_password(pin, staff.pin_hash):
            if staff.failed_attempts or staff.locked_until:
                staff.failed_attempts = 0
                staff.locked_until = None
                staff.save(update_fields=["failed_attempts", "locked_until"])
            return staff
        _register_failure(staff)
        raise StaffError("Invalid staff or PIN.", status=401)
    if PIN_RE.match(pin):
        for staff in qs:
            if staff.locked_until and staff.locked_until > timezone.now():
                continue
            if check_password(pin, staff.pin_hash):
                return staff
    raise StaffError("Invalid staff or PIN.", status=401)


def issue_staff_token(staff: StaffPinProfile) -> str:
    return signing.dumps(
        {"staff": str(staff.pk), "ws": str(staff.workspace_id)}, salt=STAFF_TOKEN_SALT, compress=False
    )


def resolve_staff_token(
    workspace: Workspace, token: str | None, *, max_age: int = STAFF_TOKEN_MAX_AGE_SECONDS
) -> StaffPinProfile | None:
    """Return the active staff profile for a valid token in this workspace, else `None`."""
    if not token:
        return None
    try:
        data = signing.loads(token, salt=STAFF_TOKEN_SALT, max_age=max_age)
    except signing.BadSignature:
        return None
    if data.get("ws") != str(workspace.pk):
        return None
    return StaffPinProfile.objects.filter(pk=data.get("staff"), workspace=workspace, is_active=True).first()


def staff_from_request(request) -> StaffPinProfile | None:
    """Resolve the `X-Staff-Token` header (12h interactive window) for the active workspace."""
    token = request.headers.get("X-Staff-Token", "")
    return resolve_staff_token(request.workspace, token, max_age=12 * 3600)


def log_staff_action(
    workspace: Workspace,
    staff: StaffPinProfile | None,
    *,
    action: str,
    target_id: Any = "",
    before: Any = None,
    after: Any = None,
    extra: dict[str, Any] | None = None,
) -> StaffAuditLog:
    """Append an immutable audit row attributing `action` to `staff` (or to an unverified actor)."""
    diff: dict[str, Any] = {"before": before, "after": after}
    if extra:
        diff.update(extra)
    return StaffAuditLog.objects.create(
        workspace=workspace,
        staff=staff,
        staff_name=(staff.display_name if staff else "")[:80],
        action=action[:80],
        target_id=str(target_id)[:64],
        diff_json=diff,
    )
