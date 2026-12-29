from django.db import migrations, models


def backfill_outcome(apps, schema_editor):
    PhysicalVerificationLog = apps.get_model("verification", "PhysicalVerificationLog")
    for log in PhysicalVerificationLog.objects.all().iterator():
        details = log.evaluated_tolerance_details or {}
        raw = str(details.get("overall_status") or "").strip().upper()
        if raw in {"PASSED", "WARNING", "FAILED", "INCONCLUSIVE"}:
            outcome = raw
        else:
            outcome = "PASSED" if log.passed else "FAILED"
        if log.outcome != outcome:
            log.outcome = outcome
            log.save(update_fields=["outcome"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("verification", "0002_extended_physical_verification_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="physicalverificationlog",
            name="outcome",
            field=models.CharField(
                choices=[
                    ("PASSED", "Passed"),
                    ("WARNING", "Warning"),
                    ("FAILED", "Failed"),
                    ("INCONCLUSIVE", "Inconclusive"),
                ],
                default="PASSED",
                max_length=16,
            ),
        ),
        migrations.RunPython(backfill_outcome, noop_reverse),
    ]
