from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "backend.modules.accounts"
    label = "accounts"
    verbose_name = "Accounts and permissions"

    def ready(self):
        from . import signals

        signals.connect(self)
