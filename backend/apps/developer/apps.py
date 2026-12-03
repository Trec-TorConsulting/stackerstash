from django.apps import AppConfig


class DeveloperConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.developer"
    verbose_name = "Developer API & Integrations"

    def ready(self) -> None:
        from . import signals  # noqa: F401
