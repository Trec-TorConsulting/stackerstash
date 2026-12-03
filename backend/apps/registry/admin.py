from django.contrib import admin

from .models import AlbumSlotAssignment, RegistrySlot, RegistryTemplate, UserAlbumSet, WantListItem


class RegistrySlotInline(admin.TabularInline):
    model = RegistrySlot
    extra = 0


@admin.register(RegistryTemplate)
class RegistryTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "category", "is_official")
    inlines = [RegistrySlotInline]


@admin.register(UserAlbumSet)
class UserAlbumSetAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "workspace", "template", "created_at")


@admin.register(AlbumSlotAssignment)
class AlbumSlotAssignmentAdmin(admin.ModelAdmin):
    list_display = ("album_set", "position", "item", "manual_override")


@admin.register(WantListItem)
class WantListItemAdmin(admin.ModelAdmin):
    list_display = ("title_query", "user", "max_price", "auto_alert", "is_fulfilled", "last_alert_at")
    list_filter = ("auto_alert", "is_fulfilled")
