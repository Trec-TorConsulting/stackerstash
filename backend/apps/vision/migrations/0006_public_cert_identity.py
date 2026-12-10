import uuid

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("vision", "0005_certlookupcache_expires_at_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="PublicCertIdentity",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("grading_service", models.CharField(max_length=24)),
                ("cert_number", models.CharField(max_length=64)),
                ("grade", models.CharField(blank=True, default="", max_length=32)),
                ("designation", models.CharField(blank=True, default="", max_length=64)),
                ("year", models.CharField(blank=True, default="", max_length=16)),
                ("denomination", models.CharField(blank=True, default="", max_length=64)),
                ("title", models.CharField(blank=True, default="", max_length=200)),
                ("mint_mark", models.CharField(blank=True, default="", max_length=16)),
                ("catalog_numbers", models.JSONField(blank=True, default=dict)),
                ("expires_at", models.DateTimeField()),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.AddConstraint(
            model_name="publiccertidentity",
            constraint=models.UniqueConstraint(
                fields=("grading_service", "cert_number"),
                name="uniq_public_cert_identity_svc_cert",
            ),
        ),
    ]