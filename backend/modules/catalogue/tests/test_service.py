from datetime import timedelta

from django.test import SimpleTestCase

from backend.modules.catalogue.dto import CatalogueCriteria, CataloguePage, SortOption
from backend.modules.catalogue.services import CatalogueService
from .fakes import BASE_TIME, FakeEventQuery, FakeRegistrationQuery, make_event


def ids(page):
    return [item.event_id for item in page.items]


class CatalogueServiceTests(SimpleTestCase):
    def service(self, events, free_seats=None):
        self.events = FakeEventQuery(events)
        self.registrations = FakeRegistrationQuery(free_seats)
        return CatalogueService(self.events, self.registrations)

    def search(self, service, **criteria):
        return service.search_events(CatalogueCriteria(**criteria))

    def test_criteria_are_passed_to_event_query(self):
        service = self.service([])
        self.search(service, keywords="py", category_id=2, organiser="Ann", place="Hall",
                    date_from=BASE_TIME, date_to=BASE_TIME + timedelta(days=1))
        self.assertEqual(self.events.find_calls, [{
            "keywords": "py", "date_from": BASE_TIME, "date_to": BASE_TIME + timedelta(days=1),
            "category_id": 2, "organiser": "Ann", "place": "Hall",
        }])

    def test_free_seats_fetched_once_for_all_events(self):
        service = self.service([make_event(i) for i in range(1, 16)])
        page = self.search(service)
        self.assertEqual(self.registrations.calls, [list(range(1, 16))])
        self.assertEqual(page.items[0].free_seats, 5)

    def test_free_seats_not_fetched_for_empty_result(self):
        service = self.service([])
        page = self.search(service)
        self.assertEqual(self.registrations.calls, [])
        self.assertEqual(page, CataloguePage(items=[], page_number=1, total_pages=1, total_count=0))
        self.assertFalse(page.has_next())
        self.assertFalse(page.has_previous())

    def test_missing_seat_entry_counts_as_zero(self):
        service = self.service([make_event(1), make_event(2)], free_seats={1: 3})
        page = self.search(service)
        self.assertEqual([i.free_seats for i in page.items], [3, 0])
        self.assertTrue(page.items[1].is_full())

    def test_negative_seats_are_clamped(self):
        service = self.service([make_event(1)], free_seats={1: -2})
        self.assertEqual(self.search(service).items[0].free_seats, 0)

    def test_keep_available_drops_full_events(self):
        service = self.service([make_event(1), make_event(2), make_event(3)], free_seats={1: 0, 2: 1, 3: 0})
        self.assertEqual(ids(self.search(service, only_available=True)), [2])
        self.assertEqual(ids(self.search(service)), [1, 2, 3])

    def test_date_ascending_with_id_tie_breaker(self):
        same = BASE_TIME + timedelta(days=10)
        events = [make_event(3, starts_at=same), make_event(1, starts_at=same + timedelta(hours=1)),
                  make_event(2, starts_at=same), make_event(4, starts_at=BASE_TIME)]
        self.assertEqual(ids(self.search(self.service(events))), [4, 2, 3, 1])

    def test_date_descending_with_id_tie_breaker(self):
        same = BASE_TIME + timedelta(days=10)
        events = [make_event(3, starts_at=same), make_event(1, starts_at=BASE_TIME),
                  make_event(2, starts_at=same)]
        page = self.search(self.service(events), sort_by=SortOption.DATE_DESC)
        self.assertEqual(ids(page), [2, 3, 1])

    def test_title_ascending_is_case_insensitive(self):
        events = [make_event(1, title="beta"), make_event(2, title="Alpha"),
                  make_event(3, title="alpha"), make_event(4, title="Gamma")]
        page = self.search(self.service(events), sort_by=SortOption.TITLE_ASC)
        self.assertEqual(ids(page), [2, 3, 1, 4])

    def test_free_seats_descending_then_date_then_id(self):
        same = BASE_TIME + timedelta(days=5)
        events = [make_event(1, starts_at=same), make_event(2, starts_at=BASE_TIME),
                  make_event(3, starts_at=same), make_event(4, starts_at=BASE_TIME)]
        service = self.service(events, free_seats={1: 2, 2: 2, 3: 9, 4: 0})
        page = self.search(service, sort_by=SortOption.FREE_SEATS_DESC)
        self.assertEqual(ids(page), [3, 2, 1, 4])

    def test_pagination_exact_multiple_of_page_size(self):
        service = self.service([make_event(i) for i in range(1, 21)])
        first = self.search(service, page=1)
        second = self.search(service, page=2)
        self.assertEqual((first.total_pages, first.total_count), (2, 20))
        self.assertEqual(ids(first), list(range(1, 11)))
        self.assertEqual(ids(second), list(range(11, 21)))
        self.assertTrue(first.has_next())
        self.assertFalse(first.has_previous())
        self.assertFalse(second.has_next())
        self.assertTrue(second.has_previous())

    def test_partial_last_page(self):
        page = self.search(self.service([make_event(i) for i in range(1, 22)]), page=3)
        self.assertEqual((page.page_number, page.total_pages, ids(page)), (3, 3, [21]))

    def test_page_past_the_end_returns_last_page(self):
        page = self.search(self.service([make_event(i) for i in range(1, 13)]), page=99)
        self.assertEqual((page.page_number, ids(page)), (2, [11, 12]))

    def test_page_size_is_respected(self):
        page = self.search(self.service([make_event(i) for i in range(1, 8)]), page_size=3, page=2)
        self.assertEqual((page.total_pages, ids(page)), (3, [4, 5, 6]))

    def test_event_details(self):
        service = self.service([make_event(7, description="Long text", presenter="Dr Who", capacity=30)],
                               free_seats={7: 12})
        details = service.get_event_details(7)
        self.assertEqual(self.registrations.calls, [[7]])
        self.assertEqual(
            (details.event_id, details.description, details.presenter, details.capacity,
             details.free_seats, details.ends_at, details.place),
            (7, "Long text", "Dr Who", 30, 12, None, "Room 1"),
        )

    def test_details_for_missing_event_is_none(self):
        service = self.service([make_event(1)])
        self.assertIsNone(service.get_event_details(404))
        self.assertEqual(self.registrations.calls, [])

    def test_list_categories_delegates_to_event_query(self):
        service = self.service([])
        self.assertEqual([c.name for c in service.list_categories()], ["Workshops", "Lectures"])
