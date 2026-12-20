"""Adapters from the real C1/C2/C3 code to the C4 ports.

Only this module (and providers.py) knows other groups' code. Views, forms and
the service work with the ports and the DTOs from dto.py.
"""

from django.contrib.auth import get_user_model

from backend.modules.events.interfaces import EventDetails as C2EventDetails
from backend.modules.events.models import Category, Event
from backend.modules.events.services import EventQuery

from .dto import CategoryData, EventData
from .interfaces import IEventQuery, IRegistrationQuery, IUserContext


def _contains(haystack: str, needle: str) -> bool:
    return needle.casefold() in (haystack or "").casefold()


class EventQueryAdapter(IEventQuery):
    """C2 Events -> IEventQuery, over backend.modules.events.services.EventQuery."""

    def __init__(self, event_query=None):
        self.event_query = event_query or EventQuery()

    def find_published_events(
        self, keywords=None, date_from=None, date_to=None, category_id=None,
        organiser=None, place=None,
    ):
        # Kategoria i zakres dat są filtrowane przez C2 (w bazie danych).
        events = self.event_query.list_published_events(
            category_id=category_id, date_from=date_from, date_to=date_to
        )
        names = self._organiser_names({e.organizer_id for e in events})
        result = [self._to_event_data(e, names) for e in events]

        # C2 nie oferuje tych filtrów, więc stosujemy je tutaj (bez rozróżniania wielkości liter).
        terms = (keywords or "").split()
        if terms:
            result = [
                e for e in result
                if all(
                    _contains(e.title, t) or _contains(e.description, t) or _contains(e.presenter, t)
                    for t in terms
                )
            ]
        if organiser:
            result = [e for e in result if _contains(e.organiser_name, organiser.strip())]
        if place:
            result = [e for e in result if _contains(e.location, place.strip())]
        return result

    def get_published_event(self, event_id):
        event = self.event_query.get_event_details(event_id)
        if event is None:
            return None
        return self._to_event_data(event, self._organiser_names({event.organizer_id}))

    def list_categories(self):
        # Tymczasowo: C2 nie udostępnia list_categories(); odczyt tylko do odczytu.
        return [
            CategoryData(id=row["id"], name=row["name"])
            for row in Category.objects.order_by("name").values("id", "name")
        ]

    @staticmethod
    def _organiser_names(organiser_ids):
        """One query for all organisers: full name, or username when empty."""
        if not organiser_ids:
            return {}
        users = get_user_model().objects.filter(pk__in=organiser_ids)
        return {user.pk: user.get_full_name() or user.get_username() for user in users}

    @staticmethod
    def _to_event_data(event: C2EventDetails, names) -> EventData:
        return EventData(
            id=event.id,
            title=event.title,
            description=event.description,
            starts_at=event.starts_at,
            ends_at=None,  # model C2 nie ma czasu zakończenia
            location=event.location,
            category_name=event.category_name,
            organiser_name=names.get(event.organizer_id, ""),
            presenter=event.presenter,
            capacity=event.participant_limit,
        )


class RegistrationQueryAdapter(IRegistrationQuery):
    """C3 Registrations -> IRegistrationQuery, over its public RegistrationQuery."""

    def __init__(self, registration_query=None):
        if registration_query is None:
            from backend.modules.registrations.services import RegistrationQuery

            registration_query = RegistrationQuery()
        self.registration_query = registration_query

    def get_free_seats(self, event_ids):
        if not event_ids:
            return {}
        availability = self.registration_query.get_seat_availability(list(event_ids))
        return {
            event_id: max(0, seats.available_seats)
            for event_id, seats in availability.items()
        }


class CapacityOnlyRegistrationQuery(IRegistrationQuery):
    """TEMPORARY fallback while C3 is not usable: free seats = participant limit.

    Used by providers.py when the registrations app is not installed or its
    table does not exist yet. Remove once C3 is always available.
    """

    def get_free_seats(self, event_ids):
        if not event_ids:
            return {}
        rows = Event.objects.filter(pk__in=event_ids).values_list("pk", "participant_limit")
        return {pk: max(0, limit) for pk, limit in rows}


class DjangoUserContext(IUserContext):
    """C1 Accounts -> IUserContext, via Django's request.user."""

    def is_authenticated(self, request):
        user = getattr(request, "user", None)
        return bool(user is not None and user.is_authenticated)
