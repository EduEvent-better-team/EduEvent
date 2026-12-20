"""Wiring of the C4 ports (dependency injection). Views call these; tests patch them."""

from django.apps import apps
from django.db import connection

from .adapters import (
    CapacityOnlyRegistrationQuery, DjangoUserContext, EventQueryAdapter,
    RegistrationQueryAdapter,
)
from .interfaces import ICatalogueQuery, IRegistrationQuery, IUserContext
from .services import CatalogueService


REGISTRATIONS_APP = "backend.modules.registrations"


def registrations_available() -> bool:
    """True when C3 is installed and its table exists (it has been migrated)."""
    if not apps.is_installed(REGISTRATIONS_APP):
        return False
    try:
        model = apps.get_model("registrations", "Registration")
    except LookupError:
        return False
    return model._meta.db_table in connection.introspection.table_names()


def get_registration_query() -> IRegistrationQuery:
    if registrations_available():
        return RegistrationQueryAdapter()
    return CapacityOnlyRegistrationQuery()


def get_catalogue_service() -> ICatalogueQuery:
    return CatalogueService(EventQueryAdapter(), get_registration_query())


def get_user_context() -> IUserContext:
    return DjangoUserContext()
