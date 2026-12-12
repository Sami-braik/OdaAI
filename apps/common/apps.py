from django.apps import AppConfig


class CommonConfig(AppConfig):
    name = "apps.common"
    label = "common"

    def ready(self) -> None:
        # Registers system checks with Django's check framework.
        from apps.common import checks  # noqa: F401
