from __future__ import annotations

from django.http import HttpResponse


def metrics_view(request):
    """Internal Prometheus text exposition endpoint (excluded from public HTTPRoute ingress)."""
    from apps.accounts.models import User, Workspace
    from apps.catalog.models import CollectionItem

    lines = [
        "# HELP stackerstash_up Service availability gauge",
        "# TYPE stackerstash_up gauge",
        "stackerstash_up 1",
        "# HELP stackerstash_users_total Total registered users",
        "# TYPE stackerstash_users_total gauge",
        f"stackerstash_users_total {User.objects.count()}",
        "# HELP stackerstash_workspaces_total Total collector workspaces",
        "# TYPE stackerstash_workspaces_total gauge",
        f"stackerstash_workspaces_total {Workspace.objects.count()}",
        "# HELP stackerstash_items_total Total catalog items",
        "# TYPE stackerstash_items_total gauge",
        f"stackerstash_items_total {CollectionItem.objects.count()}",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; version=0.0.4; charset=utf-8")
