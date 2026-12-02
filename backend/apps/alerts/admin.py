from django.contrib import admin

from .models import AlertDeliveryLog, AlertRule, PushSubscription


@admin.register(AlertRule)
class AlertRuleAdmin(admin.ModelAdmin):
    list_display = ("metric", "operator", "threshold", "currency", "user", "is_active", "last_triggered_at")
    list_filter = ("metric", "operator", "is_active")


@admin.register(PushSubscription)
class PushSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "created_at")


@admin.register(AlertDeliveryLog)
class AlertDeliveryLogAdmin(admin.ModelAdmin):
    list_display = ("rule", "channel", "status", "created_at")
    list_filter = ("channel", "status")
