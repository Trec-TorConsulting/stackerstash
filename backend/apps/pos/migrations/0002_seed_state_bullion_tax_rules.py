from django.db import migrations

from apps.pos.tax_seed import seed_state_rules


def seed(apps, schema_editor):
    seed_state_rules(apps.get_model("pos", "StateBullionTaxRule"))


class Migration(migrations.Migration):
    dependencies = [("pos", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
