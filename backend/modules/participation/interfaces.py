from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol


@dataclass(frozen=True)
class AttendanceEntry:
    event_id: int
    participant_id: int
    participant_username: str
    participant_name: str
    status: str | None
    updated_at: datetime | None


@dataclass(frozen=True)
class HistoryEntry:
    event_title: str
    event_starts_at: datetime
    category_name: str
    registration_status: str
    attendance_status: str | None
    registered_at: datetime


@dataclass(frozen=True)
class ReportSummary:
    event_id: int | None
    event_title: str
    category_name: str
    registered_count: int
    present_count: int
    late_count: int
    attended_count: int
    no_show_count: int
    excused_count: int
    recorded_response_count: int
    no_show_rate: float


class IAttendanceService(Protocol):
    def record_attendance(
        self, event_id: int, participant_id: int, status: str, actor
    ): ...


class IAttendanceQuery(Protocol):
    def get_event_attendance(self, event_id: int, actor) -> list[AttendanceEntry]: ...


class IHistoryQuery(Protocol):
    def get_user_history(
        self, user_id: int
    ) -> tuple[list[HistoryEntry], list[HistoryEntry]]: ...


class ICalendarQuery(Protocol):
    def get_calendar(
        self,
        view_type: str,
        selected_date: date,
        category_id: int | None,
        actor,
        my_events: bool,
        registered_only: bool = False,
    ) -> dict: ...


class IReportQuery(Protocol):
    def get_report(self, actor) -> dict: ...