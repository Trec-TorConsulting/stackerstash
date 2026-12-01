from django.apps import AppConfig


class VisionConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.vision"
    verbose_name = "Vision Identification"

    def ready(self) -> None:
        from apps.catalog.image_io import configure_image_decoders

        configure_image_decoders()

