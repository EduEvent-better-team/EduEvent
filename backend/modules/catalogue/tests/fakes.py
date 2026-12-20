from datetime import UTC, datetime, timedelta
from unittest import skipUnless

from django.apps import apps

from backend.modules.catalogue.dto import CategoryData, EventData
from backend.modules.catalogue.interfaces import IEventQuery, IRegistrationQuery, IUserContext


# Testy wymagające adresów URL C4 działają tylko z test_settings (lub po integracji przez Group 1).
requires_catalogue_installed = skipUnless(
    apps.is_installed("backend.modules.catalogue"),
    "C4 is not installed; run with --settings=backend.modules.catalogue.test_settings",
)

BASE_TIME = datetime(2030, 3, 1, 9, 0, tzinfo=UTC)


def make_event(event_id, **overrides):
    data = {
        "id": event_id,
        "title": f"Event {event_id}",
        "description": "Description",
        "starts_at": BASE_TIME + timedelta(days=event_id),
        "ends_at": None,
        "location": "Room 1",
        "category_name": "Workshops",
        "organiser_name": "Alex Organiser",
        "presenter": "Pat Presenter",
        "capacity": 20,
    }
    data.update(overrides)
    return EventData(**data)


class FakeEventQuery(IEventQuery):
    """Returns the given events as they are and records the filters it received."""

    def __init__(self, events=(), categories=()):
        self.events = list(events)
        self.categories = list(categories) or [CategoryData(1, "Workshops"), CategoryData(2, "Lectures")]
        self.find_calls = []

    def find_published_events(self, keywords=None, date_from=None, date_to=None,
                              category_id=None, organiser=None, place=None):
        self.find_calls.append({
            "keywords": keywords, "date_from": date_from, "date_to": date_to,
            "category_id": category_id, "organiser": organiser, "place": place,
        })
        return list(self.events)

    def get_published_event(self, event_id):
        return next((e for e in self.events if e.id == event_id), None)

    def list_categories(self):
        return list(self.categories)


class FakeRegistrationQuery(IRegistrationQuery):
    """Free seats from a dict (default: capacity is unknown, so 5); records every call."""

    def __init__(self, free_seats=None, default=5):
        self.free_seats = free_seats
        self.default = default
        self.calls = []

    def get_free_seats(self, event_ids):
        self.calls.append(list(event_ids))
        if self.free_seats is not None:
            return {i: self.free_seats[i] for i in event_ids if i in self.free_seats}
        return {i: self.default for i in event_ids}


class FakeUserContext(IUserContext):
    def __init__(self, authenticated=False):
        self.authenticated = authenticated

    def is_authenticated(self, request):
        return self.authenticated
