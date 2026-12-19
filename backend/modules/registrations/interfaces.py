from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class SeatAvailability:
    event_id: int
    participant_limit: int
    confirmed_count: int
    waiting_count: int
    available_seats: int


@dataclass(frozen=True)
class ParticipantEntry:
    registration_id: int
    event_id: int
    user_id: int
    status: str
    registered_at: datetime


class IRegistrationService(Protocol):
    def register_user(self, event_id: int, user_id: int): ...

    def cancel_registration(self, registration_id: int, user_id: int) -> None: ...

    def promote_from_queue(self, event_id: int) -> None: ...


class IRegistrationQuery(Protocol):
    def get_seat_availability(self, event_ids: list[int]) -> dict[int, SeatAvailability]: ...

    def get_participant_list(self, event_id: int) -> list[ParticipantEntry]: ...

    def get_user_registrations(self, user_id: int) -> list[ParticipantEntry]: ...