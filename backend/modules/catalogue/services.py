from math import ceil

from .dto import (
    CatalogueCriteria, CataloguePage, CategoryData, EventData, EventDetails,
    EventSummary, SortOption,
)
from .interfaces import ICatalogueQuery, IEventQuery, IRegistrationQuery


class CatalogueService(ICatalogueQuery):
    """Read-only catalogue logic. Owns no data; everything comes through the ports."""

    def __init__(self, event_query: IEventQuery, registration_query: IRegistrationQuery):
        self.event_query = event_query
        self.registration_query = registration_query

    # Sequence diagram "Build catalogue page"
    def search_events(self, criteria: CatalogueCriteria) -> CataloguePage:
        events = self.event_query.find_published_events(
            keywords=criteria.keywords,
            date_from=criteria.date_from,
            date_to=criteria.date_to,
            category_id=criteria.category_id,
            organiser=criteria.organiser,
            place=criteria.place,
        )
        free = self.registration_query.get_free_seats([e.id for e in events]) if events else {}
        summaries = [self._to_summary(e, free.get(e.id, 0)) for e in events]
        if criteria.only_available:
            summaries = self._keep_available(summaries)
        summaries = self._sort_events(summaries, criteria.sort_by)
        return self._paginate(summaries, criteria.page, criteria.page_size)

    # Sequence diagram "View event details"
    def get_event_details(self, event_id: int) -> EventDetails | None:
        event = self.event_query.get_published_event(event_id)
        if event is None:
            return None
        free = self.registration_query.get_free_seats([event_id])
        return self._to_details(event, free.get(event_id, 0))

    def list_categories(self) -> list[CategoryData]:
        return self.event_query.list_categories()

    @staticmethod
    def _to_summary(event: EventData, free_seats: int) -> EventSummary:
        return EventSummary(
            event_id=event.id,
            title=event.title,
            starts_at=event.starts_at,
            place=event.location,
            category_name=event.category_name,
            organiser_name=event.organiser_name,
            free_seats=max(0, free_seats),
        )

    @staticmethod
    def _to_details(event: EventData, free_seats: int) -> EventDetails:
        return EventDetails(
            event_id=event.id,
            title=event.title,
            starts_at=event.starts_at,
            place=event.location,
            category_name=event.category_name,
            organiser_name=event.organiser_name,
            free_seats=max(0, free_seats),
            description=event.description,
            ends_at=event.ends_at,
            presenter=event.presenter,
            capacity=event.capacity,
        )

    @staticmethod
    def _keep_available(summaries: list[EventSummary]) -> list[EventSummary]:
        return [s for s in summaries if not s.is_full()]

    @staticmethod
    def _sort_events(summaries: list[EventSummary], sort_by: SortOption) -> list[EventSummary]:
        # Sortowanie stabilne; identyfikator wydarzenia rozstrzyga remisy.
        by_id = sorted(summaries, key=lambda s: s.event_id)
        if sort_by == SortOption.DATE_DESC:
            return sorted(by_id, key=lambda s: s.starts_at, reverse=True)
        if sort_by == SortOption.TITLE_ASC:
            return sorted(by_id, key=lambda s: s.title.casefold())
        if sort_by == SortOption.FREE_SEATS_DESC:
            return sorted(by_id, key=lambda s: (-s.free_seats, s.starts_at))
        return sorted(by_id, key=lambda s: s.starts_at)

    @staticmethod
    def _paginate(summaries: list[EventSummary], page: int, page_size: int) -> CataloguePage:
        page_size = max(1, page_size)
        total_count = len(summaries)
        total_pages = max(1, ceil(total_count / page_size))
        # Numer strony poza zakresem -> ostatnia (lub pierwsza) strona, bez błędu.
        page_number = min(max(1, page), total_pages)
        start = (page_number - 1) * page_size
        return CataloguePage(
            items=summaries[start:start + page_size],
            page_number=page_number,
            total_pages=total_pages,
            total_count=total_count,
        )
