"""Domain-event hooks that enqueue signed webhooks for developer endpoints."""

from __future__ import annotations

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from apps.catalog.models import CollectionItem


@receiver(pre_save, sender=CollectionItem)
def _capture_prior_status(sender, instance: CollectionItem, **kwargs):  # noqa: ARG001
    if not instance.pk:  # pragma: no cover — CollectionItem assigns UUID pk before save
        instance._prior_status = None  # type: ignore[attr-defined]  # pragma: no cover
        return  # pragma: no cover
    prior = CollectionItem.objects.filter(pk=instance.pk).values_list("status", flat=True).first()
    instance._prior_status = prior  # type: ignore[attr-defined]


@receiver(post_save, sender=CollectionItem)
def _item_webhook(sender, instance: CollectionItem, created: bool, **kwargs):  # noqa: ARG001
    try:
        from .webhooks import enqueue_event

        payload = {
            "item_id": str(instance.id),
            "title": instance.title,
            "status": instance.status,
            "workspace_id": str(instance.workspace_id),
        }
        if created:
            enqueue_event(instance.workspace_id, "item.created", payload)
            return
        prior = getattr(instance, "_prior_status", None)
        if prior != instance.status and instance.status == CollectionItem.Status.SOLD:
            enqueue_event(instance.workspace_id, "item.sold", payload)
        else:
            enqueue_event(instance.workspace_id, "item.updated", payload)
    except Exception:  # noqa: BLE001 - never block catalog writes on webhook fan-out
        return
