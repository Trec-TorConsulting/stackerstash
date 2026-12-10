from __future__ import annotations

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    AccountSubscription,
    DedicatedServerInstance,
    ExternalIdentity,
    NewsletterSubscriber,
    ProductFeedback,
    ProviderCredential,
    User,
    WebAuthnCredential,
    Workspace,
    WorkspaceInvitation,
    WorkspaceMembership,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ("email",)
    list_display = ("email", "display_name", "is_staff", "is_active", "date_joined")
    search_fields = ("email", "display_name")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("display_name",)}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups")}),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),
    )


@admin.register(Workspace)
class WorkspaceAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "owner", "default_currency", "is_default", "created_at")
    search_fields = ("name", "slug", "owner__email")


@admin.register(WorkspaceMembership)
class WorkspaceMembershipAdmin(admin.ModelAdmin):
    list_display = ("workspace", "user", "role", "created_at")
    list_filter = ("role",)


@admin.register(WorkspaceInvitation)
class WorkspaceInvitationAdmin(admin.ModelAdmin):
    list_display = (
        "email",
        "workspace",
        "role",
        "status",
        "invited_by",
        "expires_at",
        "created_at",
    )
    list_filter = ("status", "role")
    search_fields = ("email", "workspace__name", "invited_by__email")
    readonly_fields = ("token", "created_at", "responded_at")


@admin.register(ProviderCredential)
class ProviderCredentialAdmin(admin.ModelAdmin):
    list_display = ("workspace", "provider", "masked_hint", "updated_at")
    list_filter = ("provider",)
    readonly_fields = ("masked_hint", "updated_at")
    exclude = ("encrypted_value",)


@admin.register(AccountSubscription)
class AccountSubscriptionAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "tier",
        "source",
        "status",
        "cancel_at_period_end",
        "current_period_end",
        "updated_at",
    )
    list_filter = ("tier", "source", "status")
    search_fields = ("user__email", "stripe_customer_id", "stripe_subscription_id")


@admin.register(DedicatedServerInstance)
class DedicatedServerInstanceAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "status",
        "requested_subdomain",
        "dedicated_url",
        "provisioned_at",
        "updated_at",
    )
    list_filter = ("status",)
    search_fields = ("user__email", "requested_subdomain", "dedicated_url")


@admin.register(ProductFeedback)
class ProductFeedbackAdmin(admin.ModelAdmin):
    list_display = ("user", "route", "reply_email", "created_at")
    search_fields = ("user__email", "route", "message")
    readonly_fields = ("user", "route", "reply_email", "message", "created_at")


@admin.register(NewsletterSubscriber)
class NewsletterSubscriberAdmin(admin.ModelAdmin):
    list_display = ("email", "status", "confirmed_at", "unsubscribed_at", "created_at")
    list_filter = ("status",)
    search_fields = ("email",)
    readonly_fields = ("created_at", "updated_at", "confirmed_at", "unsubscribed_at")


@admin.register(ExternalIdentity)
class ExternalIdentityAdmin(admin.ModelAdmin):
    list_display = ("user", "provider", "subject", "email", "created_at")
    list_filter = ("provider",)
    search_fields = ("user__email", "email", "subject")
    readonly_fields = ("created_at",)


@admin.register(WebAuthnCredential)
class WebAuthnCredentialAdmin(admin.ModelAdmin):
    list_display = ("user", "label", "sign_count", "created_at", "last_used_at")
    search_fields = ("user__email", "label")
    readonly_fields = ("credential_id", "created_at", "last_used_at")



