"""Project settings with C4 plugged in, without editing the shared settings.py.

Usage: python manage.py <command> --settings=backend.modules.catalogue.test_settings
Not needed once Group 1 applies the steps in docs/catalogue.md.
"""

from backend.app.settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "backend.modules.catalogue.apps.CatalogueConfig"]  # noqa: F405
ROOT_URLCONF = "backend.modules.catalogue.test_urls"
