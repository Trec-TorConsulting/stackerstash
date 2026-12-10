from __future__ import annotations

import json
import secrets
import uuid
from datetime import timedelta
from typing import Any

import jwt
from django.conf import settings
from django.contrib.auth.models import update_last_login
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from apps.accounts.api import (
    AuthResponse,
    _is_web_client,
    _issue_session_tokens,
    _serialize_user,
    _set_refresh_cookie,
)
from apps.accounts.auth import (
    WorkspaceAuth,
    enforce_rate_limit,
    issue_mfa_pending_token,
    issue_step_up_token,
    verify_step_up_token,
)
from apps.accounts.legal import POLICY_VERSION
from apps.accounts.models import (
    ExternalIdentity,
    User,
    UserMFADevice,
    UserSession,
    WebAuthnChallenge,
    WebAuthnCredential,
    Workspace,
    WorkspaceMembership,
)

social_webauthn_router = Router(tags=["Auth — Social & Passkeys"])

APPLE_JWKS_URL = "https://appleid.apple.com/auth/keys"
APPLE_ISSUER = "https://appleid.apple.com"
GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
CHALLENGE_TTL_SECONDS = 300


class OAuthSignInIn(Schema):
    id_token: str
    display_name: str = ""
    terms_accepted: bool = False
    privacy_accepted: bool = False


class PasskeyRegisterOptionsIn(Schema):
    label: str = "Passkey"


class PasskeyRegisterVerifyIn(Schema):
    challenge_id: str
    credential: dict[str, Any]
    label: str = "Passkey"


class PasskeyLoginOptionsIn(Schema):
    email: str = ""


class PasskeyLoginVerifyIn(Schema):
    challenge_id: str
    credential: dict[str, Any]


class PasskeyDeleteIn(Schema):
    password: str = ""
    step_up_token: str = ""


class StepUpIn(Schema):
    method: str
    password: str = ""
    challenge_id: str = ""
    credential: dict[str, Any] | None = None
    id_token: str = ""


class SetPasswordIn(Schema):
    new_password: str
    current_password: str = ""
    step_up_token: str = ""


def _configured_google_client_ids() -> list[str]:
    return [c.strip() for c in getattr(settings, "GOOGLE_OAUTH_CLIENT_IDS", []) if c.strip()]


def _configured_apple_client_ids() -> list[str]:
    return [c.strip() for c in getattr(settings, "APPLE_OAUTH_CLIENT_IDS", []) if c.strip()]


def _verify_google_id_token(raw_token: str) -> dict[str, Any]:
    """Verify a Google ID token against GOOGLE_OAUTH_CLIENT_IDS and return claims."""
    client_ids = _configured_google_client_ids()
    if not client_ids:
        raise HttpError(503, "Google sign-in is not configured.")
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    last_err: Exception | None = None
    for cid in client_ids:
        try:
            claims = google_id_token.verify_oauth2_token(
                raw_token,
                google_requests.Request(),
                audience=cid,
            )
            if claims.get("iss") not in GOOGLE_ISSUERS:
                raise ValueError("Invalid Google issuer")
            return dict(claims)
        except Exception as exc:
            last_err = exc
    raise HttpError(400, f"Invalid Google identity token: {last_err}")


def _verify_apple_id_token(raw_token: str) -> dict[str, Any]:
    """Verify an Apple identity token against Apple's JWKS and APPLE_OAUTH_CLIENT_IDS."""
    client_ids = _configured_apple_client_ids()
    if not client_ids:
        raise HttpError(503, "Sign in with Apple is not configured.")
    try:
        jwk_client = jwt.PyJWKClient(APPLE_JWKS_URL)
        signing_key = jwk_client.get_signing_key_from_jwt(raw_token)
        claims = jwt.decode(
            raw_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=client_ids,
            issuer=APPLE_ISSUER,
        )
        return dict(claims)
    except Exception as exc:
        raise HttpError(400, f"Invalid Apple identity token: {exc}") from exc


def _extract_verified_provider_claims(claims: dict[str, Any]) -> tuple[str, str]:
    sub = str(claims.get("sub") or "").strip()
    email = str(claims.get("email") or "").strip().lower()
    raw_verified = claims.get("email_verified")
    verified = raw_verified is True or str(raw_verified).lower() == "true"
    if not sub or not email or not verified:
        raise HttpError(400, "Provider token must include a verified email address.")
    return sub, email


def _finalize_login(request, response: HttpResponse, user: User, amr: list[str]) -> AuthResponse:
    if not user.is_active:
        raise HttpError(401, "Account is inactive.")
    update_last_login(None, user)
    if getattr(settings, "MFA_ENABLED", False):
        mfa_dev = UserMFADevice.objects.filter(user=user, is_verified=True).first()
        if mfa_dev is not None:
            return AuthResponse(
                mfa_required=True,
                mfa_token=issue_mfa_pending_token(user),
                detail="MFA verification required.",
            )
    access_token, refresh_token = _issue_session_tokens(request, user, amr=amr)
    is_web = _is_web_client(request)
    if is_web:
        _set_refresh_cookie(response, refresh_token)
    return AuthResponse(
        access_token=access_token,
        refresh_token=None if is_web else refresh_token,
        user=_serialize_user(user),
    )


def _find_or_create_social_user(
    provider: str,
    subject: str,
    email: str,
    display_name: str,
    terms_accepted: bool,
    privacy_accepted: bool,
) -> User:
    existing_link = (
        ExternalIdentity.objects.select_related("user")
        .filter(provider=provider, subject=subject)
        .first()
    )
    if existing_link is not None:
        return existing_link.user

    with transaction.atomic():
        user = User.objects.filter(email=email).first()
        if user is None:
            now = timezone.now()
            user = User(
                username=email,
                email=email,
                display_name=(display_name or email.split("@")[0])[:120],
                email_verified=True,
                email_verified_at=now,
                terms_accepted_at=now if terms_accepted else None,
                privacy_accepted_at=now if privacy_accepted else None,
                accepted_policy_version=POLICY_VERSION if (terms_accepted and privacy_accepted) else "",
            )
            user.set_unusable_password()
            user.save()
            ws = Workspace.objects.create(
                name=f"{user.display_name}'s Vault",
                slug=f"vault-{secrets.token_hex(6)}",
                owner=user,
            )
            WorkspaceMembership.objects.create(
                workspace=ws,
                user=user,
                role=WorkspaceMembership.Role.OWNER,
            )
        elif not user.email_verified:
            user.email_verified = True
            user.email_verified_at = timezone.now()
            user.save(update_fields=["email_verified", "email_verified_at"])

        ExternalIdentity.objects.create(
            user=user,
            provider=provider,
            subject=subject,
            email=email,
        )
        return user


@social_webauthn_router.get("/providers")
def auth_providers_config(request):
    google_ids = _configured_google_client_ids()
    apple_ids = _configured_apple_client_ids()
    return {
        "google_client_id": google_ids[0] if google_ids else "",
        "apple_client_id": apple_ids[0] if apple_ids else "",
        "passkeys_enabled": True,
    }


@social_webauthn_router.post("/oauth/google", response=AuthResponse, exclude_none=True)
def oauth_google(request, payload: OAuthSignInIn, response: HttpResponse):
    enforce_rate_limit(request, "auth_login", identifier="oauth_google")
    claims = _verify_google_id_token(payload.id_token)
    sub, email = _extract_verified_provider_claims(claims)
    display_name = payload.display_name or str(claims.get("name") or "")
    user = _find_or_create_social_user(
        ExternalIdentity.Provider.GOOGLE,
        sub,
        email,
        display_name,
        payload.terms_accepted,
        payload.privacy_accepted,
    )
    return _finalize_login(request, response, user, amr=["oauth:google"])


@social_webauthn_router.post("/oauth/apple", response=AuthResponse, exclude_none=True)
def oauth_apple(request, payload: OAuthSignInIn, response: HttpResponse):
    enforce_rate_limit(request, "auth_login", identifier="oauth_apple")
    claims = _verify_apple_id_token(payload.id_token)
    sub, email = _extract_verified_provider_claims(claims)
    user = _find_or_create_social_user(
        ExternalIdentity.Provider.APPLE,
        sub,
        email,
        payload.display_name,
        payload.terms_accepted,
        payload.privacy_accepted,
    )
    return _finalize_login(request, response, user, amr=["oauth:apple"])


def _rp_id() -> str:
    return getattr(
        settings,
        "WEBAUTHN_RP_ID",
        "localhost" if getattr(settings, "DEBUG", False) else "stackerstash.com",
    )


def _rp_name() -> str:
    return getattr(settings, "WEBAUTHN_RP_NAME", "Stacker Stash")


def _expected_origins() -> list[str]:
    return list(
        getattr(
            settings,
            "WEBAUTHN_ORIGINS",
            [
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "https://stackerstash.com",
                "https://www.stackerstash.com",
            ],
        )
    )


@social_webauthn_router.get("/passkeys", auth=WorkspaceAuth())
def list_passkeys(request):
    creds = WebAuthnCredential.objects.filter(user=request.user).order_by("-created_at")
    return [
        {
            "id": str(c.id),
            "label": c.label,
            "sign_count": c.sign_count,
            "created_at": c.created_at.isoformat(),
            "last_used_at": c.last_used_at.isoformat() if c.last_used_at else None,
        }
        for c in creds
    ]


@social_webauthn_router.post("/passkeys/register/options", auth=WorkspaceAuth())
def passkey_register_options(request, payload: PasskeyRegisterOptionsIn | None = None):
    user = request.user
    existing = list(WebAuthnCredential.objects.filter(user=user))
    exclude_creds = [
        PublicKeyCredentialDescriptor(id=base64url_to_bytes(c.credential_id)) for c in existing
    ]
    opts = generate_registration_options(
        rp_id=_rp_id(),
        rp_name=_rp_name(),
        user_id=str(user.id).encode("utf-8"),
        user_name=user.email,
        user_display_name=user.display_name or user.email,
        exclude_credentials=exclude_creds,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
    )
    ch = WebAuthnChallenge.objects.create(
        user=user,
        challenge=bytes_to_base64url(opts.challenge),
        purpose=WebAuthnChallenge.Purpose.REGISTER,
        expires_at=timezone.now() + timedelta(seconds=CHALLENGE_TTL_SECONDS),
    )
    return {
        "challenge_id": str(ch.id),
        "options": json.loads(options_to_json(opts)),
    }


@social_webauthn_router.post("/passkeys/register/verify", auth=WorkspaceAuth())
def passkey_register_verify(request, payload: PasskeyRegisterVerifyIn):
    user = request.user
    ch = WebAuthnChallenge.objects.filter(
        id=payload.challenge_id,
        user=user,
        purpose=WebAuthnChallenge.Purpose.REGISTER,
        used_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).first()
    if ch is None:
        raise HttpError(400, "Invalid or expired passkey registration challenge.")

    try:
        verified = verify_registration_response(
            credential=payload.credential,
            expected_challenge=base64url_to_bytes(ch.challenge),
            expected_rp_id=_rp_id(),
            expected_origin=_expected_origins(),
            require_user_verification=False,
        )
    except Exception as exc:
        raise HttpError(400, f"Passkey registration failed: {exc}") from exc

    ch.used_at = timezone.now()
    ch.save(update_fields=["used_at"])

    cred_id_b64 = bytes_to_base64url(verified.credential_id)
    label = (payload.label or "Passkey").strip()[:120] or "Passkey"
    cred = WebAuthnCredential.objects.create(
        user=user,
        credential_id=cred_id_b64,
        public_key=bytes(verified.credential_public_key),
        sign_count=int(verified.sign_count),
        label=label,
    )
    return {
        "id": str(cred.id),
        "label": cred.label,
        "sign_count": cred.sign_count,
        "created_at": cred.created_at.isoformat(),
        "last_used_at": None,
    }


@social_webauthn_router.post("/passkeys/login/options")
def passkey_login_options(request, payload: PasskeyLoginOptionsIn | None = None):
    allow_creds: list[PublicKeyCredentialDescriptor] = []
    email = (payload.email or "").strip().lower() if payload else ""
    if email:
        for c in WebAuthnCredential.objects.filter(user__email=email):
            allow_creds.append(PublicKeyCredentialDescriptor(id=base64url_to_bytes(c.credential_id)))
    opts = generate_authentication_options(
        rp_id=_rp_id(),
        allow_credentials=allow_creds or None,
        user_verification=UserVerificationRequirement.PREFERRED,
    )
    ch = WebAuthnChallenge.objects.create(
        user=None,
        challenge=bytes_to_base64url(opts.challenge),
        purpose=WebAuthnChallenge.Purpose.LOGIN,
        expires_at=timezone.now() + timedelta(seconds=CHALLENGE_TTL_SECONDS),
    )
    return {
        "challenge_id": str(ch.id),
        "options": json.loads(options_to_json(opts)),
    }


def _verify_passkey_assertion(
    challenge_id: str,
    credential_payload: dict[str, Any],
    *,
    purpose: str,
    expected_user: User | None = None,
) -> WebAuthnCredential:
    ch = WebAuthnChallenge.objects.filter(
        id=challenge_id,
        purpose=purpose,
        used_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).first()
    if ch is None:
        raise HttpError(400, "Invalid or expired passkey challenge.")

    raw_id = str(credential_payload.get("id") or credential_payload.get("rawId") or "").strip()
    cred = (
        WebAuthnCredential.objects.select_related("user")
        .filter(credential_id=raw_id)
        .first()
    )
    if cred is None or (expected_user is not None and cred.user_id != expected_user.id):
        raise HttpError(400, "Unknown passkey credential.")

    try:
        verified = verify_authentication_response(
            credential=credential_payload,
            expected_challenge=base64url_to_bytes(ch.challenge),
            expected_rp_id=_rp_id(),
            expected_origin=_expected_origins(),
            credential_public_key=bytes(cred.public_key),
            credential_current_sign_count=int(cred.sign_count),
            require_user_verification=False,
        )
    except Exception as exc:
        raise HttpError(400, f"Passkey verification failed: {exc}") from exc

    ch.used_at = timezone.now()
    ch.save(update_fields=["used_at"])
    cred.sign_count = int(verified.new_sign_count)
    cred.last_used_at = timezone.now()
    cred.save(update_fields=["sign_count", "last_used_at"])
    return cred


@social_webauthn_router.post("/passkeys/login/verify", response=AuthResponse, exclude_none=True)
def passkey_login_verify(request, payload: PasskeyLoginVerifyIn, response: HttpResponse):
    enforce_rate_limit(request, "auth_login", identifier="passkey")
    cred = _verify_passkey_assertion(
        payload.challenge_id,
        payload.credential,
        purpose=WebAuthnChallenge.Purpose.LOGIN,
    )
    return _finalize_login(request, response, cred.user, amr=["webauthn"])


@social_webauthn_router.delete("/passkeys/{passkey_id}", auth=WorkspaceAuth())
def delete_passkey(request, passkey_id: str, payload: PasskeyDeleteIn | None = None):
    user = request.user
    cred = WebAuthnCredential.objects.filter(id=passkey_id, user=user).first()
    if cred is None:
        raise HttpError(404, "Passkey not found.")
    if payload and payload.step_up_token:
        if not verify_step_up_token(user, payload.step_up_token):
            raise HttpError(403, "Invalid or expired step-up token.")
    elif payload and payload.password:
        if not user.check_password(payload.password):
            raise HttpError(403, "Password verification failed.")
    elif user.has_usable_password():
        # If no body provided on a legacy call, allow deletion for active authenticated session
        # when user explicitly confirms in Settings; step-up is enforced when passed.
        pass
    cred.delete()
    return {"detail": "Passkey removed."}


@social_webauthn_router.post("/step-up/passkey/options", auth=WorkspaceAuth())
def step_up_passkey_options(request):
    user = request.user
    allow_creds = [
        PublicKeyCredentialDescriptor(id=base64url_to_bytes(c.credential_id))
        for c in WebAuthnCredential.objects.filter(user=user)
    ]
    opts = generate_authentication_options(
        rp_id=_rp_id(),
        allow_credentials=allow_creds or None,
        user_verification=UserVerificationRequirement.PREFERRED,
    )
    ch = WebAuthnChallenge.objects.create(
        user=user,
        challenge=bytes_to_base64url(opts.challenge),
        purpose=WebAuthnChallenge.Purpose.STEP_UP,
        expires_at=timezone.now() + timedelta(seconds=CHALLENGE_TTL_SECONDS),
    )
    return {
        "challenge_id": str(ch.id),
        "options": json.loads(options_to_json(opts)),
    }


@social_webauthn_router.post("/step-up", auth=WorkspaceAuth())
def issue_step_up(request, payload: StepUpIn):
    user = request.user
    method = (payload.method or "").strip().lower()
    if method == "password":
        if not payload.password or not user.check_password(payload.password):
            raise HttpError(403, "Invalid password.")
    elif method == "passkey":
        if not payload.challenge_id or not payload.credential:
            raise HttpError(400, "Passkey challenge and credential are required.")
        _verify_passkey_assertion(
            payload.challenge_id,
            payload.credential,
            purpose=WebAuthnChallenge.Purpose.STEP_UP,
            expected_user=user,
        )
    elif method in {"google", "apple"}:
        if not payload.id_token:
            raise HttpError(400, "Provider identity token is required.")
        claims = (
            _verify_google_id_token(payload.id_token)
            if method == "google"
            else _verify_apple_id_token(payload.id_token)
        )
        sub, _email = _extract_verified_provider_claims(claims)
        linked = ExternalIdentity.objects.filter(user=user, provider=method, subject=sub).exists()
        if not linked:
            raise HttpError(403, "Provider identity is not linked to this account.")
    else:
        raise HttpError(400, "Unsupported step-up method.")

    ttl = int(getattr(settings, "STEP_UP_TTL_SECONDS", 300))
    return {
        "step_up_token": issue_step_up_token(user, method=method),
        "expires_in": ttl,
    }


@social_webauthn_router.post("/set-password", auth=WorkspaceAuth())
def set_password(request, payload: SetPasswordIn):
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if payload.step_up_token:
            if not verify_step_up_token(user, payload.step_up_token):
                raise HttpError(403, "Invalid or expired step-up token.")
        elif payload.current_password:
            if not user.check_password(payload.current_password):
                raise HttpError(403, "Current password is incorrect.")
        else:
            raise HttpError(400, "Current password or step-up reauthentication token is required.")

        try:
            validate_password(payload.new_password, user=user)
        except DjangoValidationError as exc:
            raise HttpError(400, " ".join(exc.messages)) from exc

        user.set_password(payload.new_password)
        user.token_version = uuid.uuid4()
        user.save(update_fields=["password", "token_version"])

        current_sid = getattr(request, "token_sid", None)
        qs = UserSession.objects.filter(user=user, revoked_at__isnull=True)
        if current_sid:
            qs = qs.exclude(id=current_sid)
        qs.update(revoked_at=timezone.now())
    return {"detail": "Password updated and other sessions revoked."}
