"""Ports of the C4 Catalogue (component diagram: provided and required interfaces)."""

from abc import ABC, abstractmethod
from datetime import datetime

from .dto import CatalogueCriteria, CataloguePage, CategoryData, EventData, EventDetails


class IUserContext(ABC):
    """Required from C1 Accounts."""

    @abstractmethod
    def is_authenticated(self, request) -> bool: ...


class IEventQuery(ABC):
    """Required from C2 Events. Returns published events only."""

    @abstractmethod
    def find_published_events(
        self,
        keywords: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        category_id: int | None = None,
        organiser: str | None = None,
        place: str | None = None,
    ) -> list[EventData]: ...

    @abstractmethod
    def get_published_event(self, event_id: int) -> EventData | None: ...

    @abstractmethod
    def list_categories(self) -> list[CategoryData]: ...


class IRegistrationQuery(ABC):
    """Required from C3 Registrations: one batch call, never negative values."""

    @abstractmethod
    def get_free_seats(self, event_ids: list[int]) -> dict[int, int]: ...


class ICatalogueQuery(ABC):
    """Provided by C4 Catalogue."""

    @abstractmethod
    def search_events(self, criteria: CatalogueCriteria) -> CataloguePage: ...

    @abstractmethod
    def get_event_details(self, event_id: int) -> EventDetails | None: ...

    @abstractmethod
    def list_categories(self) -> list[CategoryData]: ...
