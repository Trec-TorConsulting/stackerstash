from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.crypto import rotate_ciphertext
from apps.accounts.models import PlatformSetting, ProviderCredential


class Command(BaseCommand):
    help = "Re-encrypt all ProviderCredential and PlatformSetting rows under the primary FIELD_ENCRYPTION_KEYS entry."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--batch-size", type=int, default=100)

    def handle(self, *args, **options) -> None:
        batch_size = max(1, int(options.get("batch_size") or 100))
        rotated = 0
        pks = list(ProviderCredential.objects.order_by("id").values_list("id", flat=True))
        for start in range(0, len(pks), batch_size):
            chunk = pks[start : start + batch_size]
            with transaction.atomic():
                for cred in ProviderCredential.objects.select_for_update().filter(id__in=chunk):
                    if cred.encrypted_value:
                        cred.encrypted_value = rotate_ciphertext(cred.encrypted_value)
                        cred.save(update_fields=["encrypted_value", "updated_at"])
                        rotated += 1
        setting_pks = list(PlatformSetting.objects.order_by("id").values_list("id", flat=True))
        for start in range(0, len(setting_pks), batch_size):
            chunk = setting_pks[start : start + batch_size]
            with transaction.atomic():
                for ps in PlatformSetting.objects.select_for_update().filter(id__in=chunk):
                    if ps.encrypted_value:
                        ps.encrypted_value = rotate_ciphertext(ps.encrypted_value)
                        ps.save(update_fields=["encrypted_value", "updated_at"])
                        rotated += 1
        self.stdout.write(self.style.SUCCESS(f"Rotated {rotated} encrypted credential/setting row(s)."))
