"""C4 with the real Group 3 code (and Group 4 when it is usable) on the real database."""

from datetime import UTC, datetime, timedelta

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from backend.modules.catalogue import providers
from backend.modules.catalogue.adapters import (
    CapacityOnlyRegistrationQuery, EventQueryAdapter, RegistrationQueryAdapter,
)
from backend.modules.catalogue.dto import CatalogueCriteria
from backend.modules.catalogue.forms import start_of_day
from backend.modules.events.models import Category, Event
from backend.modules.events.tests.helpers import create_event_record, create_organizer
from .fakes import requires_catalogue_installed


PUBLISHED = Event.Status.PUBLISHED


class CatalogueDataMixin:
    def create_data(self):
        self.ann = create_organizer("ann")
        self.ann.first_name, self.ann.last_name = "Ann", "Nowak"
        self.ann.save()
        self.bob = create_organizer("bob_smith")  # bez imienia i nazwiska -> nazwa użytkownika
        self.lectures = Category.objects.create(name="Lectures")
        soon = timezone.now() + timedelta(days=2)
        self.python = create_event_record(
            self.ann, title="Python Basics", description="Variables and loops.",
            presenter="Grace Hopper", location="Hall A", starts_at=soon, status=PUBLISHED,
        )
        self.django = create_event_record(
            self.bob, title="Web apps", description="Building sites with DJANGO.",
            presenter="Linus", location="Room 101", category=self.lectures,
            starts_at=soon + timedelta(days=5), participant_limit=3, status=PUBLISHED,
        )
        self.draft = create_event_record(self.ann, title="Draft python idea", starts_at=soon)
        self.cancelled = create_event_record(
            self.ann, title="Cancelled python talk", starts_at=soon, status=Event.Status.CANCELLED,
        )


class EventQueryAdapterTests(CatalogueDataMixin, TestCase):
    def setUp(self):
        self.create_data()
        self.adapter = EventQueryAdapter()

    def titles(self, **filters):
        return [e.title for e in self.adapter.find_published_events(**filters)]

    def test_only_published_events_in_start_order(self):
        self.assertEqual(self.titles(), ["Python Basics", "Web apps"])

    def test_conversion_to_event_data(self):
        event = self.adapter.get_published_event(self.python.pk)
        self.assertEqual(
            (event.id, event.title, event.location, event.category_name, event.organiser_name,
             event.presenter, event.capacity, event.ends_at),
            (self.python.pk, "Python Basics", "Hall A", "Workshops", "Ann Nowak",
             "Grace Hopper", 20, None),
        )
        self.assertEqual(self.adapter.get_published_event(self.django.pk).organiser_name, "bob_smith")

    def test_drafts_cancelled_and_unknown_are_none(self):
        for pk in (self.draft.pk, self.cancelled.pk, 999999):
            self.assertIsNone(self.adapter.get_published_event(pk))

    def test_keywords_match_title_description_presenter_case_insensitively(self):
        self.assertEqual(self.titles(keywords="python"), ["Python Basics"])
        self.assertEqual(self.titles(keywords="django"), ["Web apps"])
        self.assertEqual(self.titles(keywords="GRACE"), ["Python Basics"])
        self.assertEqual(self.titles(keywords="linus sites"), ["Web apps"])
        self.assertEqual(self.titles(keywords="linus python"), [])

    def test_category_date_organiser_and_place_filters(self):
        self.assertEqual(self.titles(category_id=self.lectures.pk), ["Web apps"])
        day = timezone.localtime(self.django.starts_at).date()
        self.assertEqual(
            self.titles(date_from=start_of_day(day), date_to=start_of_day(day + timedelta(days=1))),
            ["Web apps"],
        )
        self.assertEqual(self.titles(organiser="nowak"), ["Python Basics"])
        self.assertEqual(self.titles(organiser="BOB"), ["Web apps"])
        self.assertEqual(self.titles(place="room"), ["Web apps"])

    def test_organiser_names_need_one_query(self):
        for i in range(5):
            create_event_record(create_organizer(f"extra{i}"), status=PUBLISHED)
        # 1 zapytanie o wydarzenia (C2) + 1 o wszystkich organizatorów.
        with self.assertNumQueries(2):
            self.assertEqual(len(self.adapter.find_published_events()), 7)

    def test_list_categories(self):
        self.assertEqual([c.name for c in self.adapter.list_categories()], ["Lectures", "Workshops"])


class RegistrationIntegrationTests(CatalogueDataMixin, TestCase):
    def setUp(self):
        self.create_data()

    def test_capacity_fallback_returns_limits_in_one_query(self):
        with self.assertNumQueries(1):
            seats = CapacityOnlyRegistrationQuery().get_free_seats([self.python.pk, self.django.pk])
        self.assertEqual(seats, {self.python.pk: 20, self.django.pk: 3})
        with self.assertNumQueries(0):
            self.assertEqual(CapacityOnlyRegistrationQuery().get_free_seats([]), {})

    def test_provider_picks_adapter_matching_c3_state(self):
        query = providers.get_registration_query()
        expected = RegistrationQueryAdapter if providers.registrations_available() else CapacityOnlyRegistrationQuery
        self.assertIsInstance(query, expected)

    def test_real_c3_seats_when_registrations_are_migrated(self):
        if not providers.registrations_available():
            self.skipTest("C3 registrations table does not exist (no migration yet).")
        from backend.modules.registrations.services import RegistrationService

        participant = get_user_model().objects.create_user(username="participant")
        RegistrationService().register_user(self.django.pk, participant.pk)
        seats = RegistrationQueryAdapter().get_free_seats([self.python.pk, self.django.pk])
        self.assertEqual(seats, {self.python.pk: 20, self.django.pk: 2})

    def test_service_end_to_end_with_real_adapters(self):
        service = providers.get_catalogue_service()
        page = service.search_events(CatalogueCriteria(keywords="python"))
        self.assertEqual([s.title for s in page.items], ["Python Basics"])
        self.assertEqual(page.items[0].organiser_name, "Ann Nowak")
        self.assertEqual(page.items[0].free_seats, 20)
        details = service.get_event_details(self.django.pk)
        self.assertEqual((details.capacity, details.free_seats), (3, 3))
        self.assertIsNone(service.get_event_details(self.draft.pk))


class RegistrationQueryAdapterTests(SimpleTestCase):
    """The C3 adapter's conversion, over a stand-in for C3's public RegistrationQuery."""

    class StubC3Query:
        def __init__(self):
            self.calls = []

        def get_seat_availability(self, event_ids):
            from backend.modules.registrations.interfaces import SeatAvailability

            self.calls.append(event_ids)
            return {
                1: SeatAvailability(1, 10, 4, 0, 6),
                2: SeatAvailability(2, 5, 5, 3, 0),
                3: SeatAvailability(3, 5, 7, 0, -2),
            }

    def test_one_batch_call_and_never_negative(self):
        c3 = self.StubC3Query()
        seats = RegistrationQueryAdapter(c3).get_free_seats([1, 2, 3])
        self.assertEqual(c3.calls, [[1, 2, 3]])
        self.assertEqual(seats, {1: 6, 2: 0, 3: 0})

    def test_empty_ids_make_no_call(self):
        c3 = self.StubC3Query()
        self.assertEqual(RegistrationQueryAdapter(c3).get_free_seats([]), {})
        self.assertEqual(c3.calls, [])


@requires_catalogue_installed
class CataloguePagesIntegrationTests(CatalogueDataMixin, TestCase):
    def setUp(self):
        self.create_data()

    def test_list_shows_only_published_events_with_base_layout(self):
        response = self.client.get(reverse("catalogue:event_list"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "base.html")
        self.assertContains(response, "Academic Event Management System")
        self.assertContains(response, "Python Basics")
        self.assertContains(response, "Web apps")
        self.assertNotContains(response, "Draft python idea")
        self.assertNotContains(response, "Cancelled python talk")
        self.assertContains(response, "2 events found")

    def test_filters_end_to_end(self):
        url = reverse("catalogue:event_list")
        day = timezone.localtime(self.python.starts_at).date().isoformat()
        cases = [
            ({"keywords": "PYTHON"}, "Python Basics", "Web apps"),
            ({"category": self.lectures.pk}, "Web apps", "Python Basics"),
            ({"date_from": day, "date_to": day}, "Python Basics", "Web apps"),
            ({"organiser": "ann nowak"}, "Python Basics", "Web apps"),
            ({"place": "hall"}, "Python Basics", "Web apps"),
        ]
        for query, shown, hidden in cases:
            with self.subTest(query=query):
                response = self.client.get(url, query)
                self.assertContains(response, shown)
                self.assertNotContains(response, hidden)

    def test_detail_pages(self):
        response = self.client.get(reverse("catalogue:event_detail", args=[self.python.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "base.html")
        self.assertContains(response, "Grace Hopper")
        self.assertContains(response, "Ann Nowak")
        for event in (self.draft, self.cancelled):
            with self.subTest(status=event.status):
                response = self.client.get(reverse("catalogue:event_detail", args=[event.pk]))
                self.assertEqual(response.status_code, 404)

    def test_other_modules_urls_still_resolve(self):
        self.assertEqual(reverse("core:home"), "/")
        self.assertEqual(reverse("events:event_list"), "/events/")
        self.assertEqual(reverse("registrations:registration_list"), "/registrations/")
        self.assertEqual(self.client.get("/").status_code, 200)

