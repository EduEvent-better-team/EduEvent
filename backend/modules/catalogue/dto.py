"""Value objects of the C4 Catalogue (class diagram: data classes)."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class SortOption(Enum):
    DATE_ASC = "date_asc"
    DATE_DESC = "date_desc"
    TITLE_ASC = "title_asc"
    FREE_SEATS_DESC = "free_seats_desc"

    @property
    def label(self) -> str:
        return _SORT_LABELS[self]

    @classmethod
    def choices(cls) -> list[tuple[str, str]]:
        return [(option.value, option.label) for option in cls]


_SORT_LABELS = {
    SortOption.DATE_ASC: "Date (soonest first)",
    SortOption.DATE_DESC: "Date (latest first)",
    SortOption.TITLE_ASC: "Title (A–Z)",
    SortOption.FREE_SEATS_DESC: "Free seats (most first)",
}


@dataclass(frozen=True)
class CategoryData:
    id: int
    name: str


@dataclass(frozen=True)
class EventData:
    """Published event as delivered by the C2 port (IEventQuery)."""

    id: int
    title: str
    description: str
    starts_at: datetime
    ends_at: datetime | None
    location: str
    category_name: str
    organiser_name: str
    presenter: str
    capacity: int


@dataclass(frozen=True)
class CatalogueCriteria:
    keywords: str | None = None
    date_from: datetime | None = None  # inclusive, timezone-aware
    date_to: datetime | None = None  # exclusive, timezone-aware
    category_id: int | None = None
    organiser: str | None = None
    place: str | None = None
    only_available: bool = False
    sort_by: SortOption = SortOption.DATE_ASC
    page: int = 1
    page_size: int = 10


@dataclass(frozen=True)
class EventSummary:
    event_id: int
    title: str
    starts_at: datetime
    place: str
    category_name: str
    organiser_name: str
    free_seats: int

    def is_full(self) -> bool:
        return self.free_seats <= 0


@dataclass(frozen=True)
class EventDetails(EventSummary):
    # Uwaga: Group 3 ma własną klasę EventDetails (aliasowana w adapters.py).
    description: str
    ends_at: datetime | None
    presenter: str
    capacity: int


@dataclass(frozen=True)
class CataloguePage:
    items: list[EventSummary] = field(default_factory=list)
    page_number: int = 1
    total_pages: int = 1
    total_count: int = 0

    def has_next(self) -> bool:
        return self.page_number < self.total_pages

    def has_previous(self) -> bool:
        return self.page_number > 1
