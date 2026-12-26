from django.db import migrations


def refuse_to_drop_legacy_settings(apps, schema_editor):
    """Do not discard legacy settings if any exist in the target database."""
    LegacySettings = apps.get_model('settings_app', 'ShopSettings')
    alias = schema_editor.connection.alias
    if LegacySettings.objects.using(alias).exists():
        raise RuntimeError(
            'Legacy settings rows exist. Copy them to the intended ShopSettings '
            'record before applying this migration; no rows were removed.'
        )


class Migration(migrations.Migration):
    dependencies = [
        ('settings_app', '0001_initial'),
        ('tenants', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(refuse_to_drop_legacy_settings, migrations.RunPython.noop),
        migrations.DeleteModel(name='ShopSettings'),
    ]
