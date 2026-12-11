from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class EventDetails:
    id: int
    organizer_id: int
    title: str
    description: str
    starts_at: datetime
    location: str
    presenter: str
    participant_limit: int
    category_id: int
    category_name: str


class IUserContext(Protocol):
    """C1 supplies this context via Django's request.user."""

    @property
    def pk(self) -> int: ...

    @property
    def is_authenticated(self) -> bool: ...

    def has_perm(self, perm: str) -> bool: ...


class IEventQuery(Protocol):
    def get_event_details(self, event_id: int) -> EventDetails | None: ...

    def list_published_events(
        self,
        category_id: int | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[EventDetails]: ...


class INotificationService(Protocol):
    def create_notification(
        self,
        recipient_id: int,
        message: str,
        *,
        event_id: int | None = None,
        deliver_at: datetime | None = None,
    ) -> int: ...

    def schedule_reminder(
        self, recipient_id: int, event_id: int, deliver_at: datetime
    ) -> int: ...
