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


class IEventQuery(Protocol):
    def get_event_details(self, event_id: int) -> EventDetails | None: ...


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
