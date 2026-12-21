from collections import defaultdict
from datetime import date, datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from backend.modules.events.models import Event
from backend.modules.events.services import EventQuery
from backend.modules.registrations.models import Registration
from backend.modules.registrations.services import RegistrationQuery

from .interfaces import (
    AttendanceEntry,
    HistoryEntry,
    IAttendanceQuery,
    IAttendanceService,
    ICalendarQuery,
    IHistoryQuery,
    IReportQuery,
    ReportSummary,
)
from .models import Attendance


def get_accessible_event(actor, event_id, *, lock=False):
    if not getattr(actor, "is_authenticated", False):
        raise PermissionDenied

    events = Event.objects.select_for_update() if lock else Event.objects
    event = events.filter(pk=event_id).first()
    if event is None:
        raise Event.DoesNotExist("Event not found.")

    if not (actor.is_staff or actor.is_superuser):
        if event.organizer_id != actor.pk or not actor.has_perm("events.change_event"):
            raise PermissionDenied
    return event


class AttendanceService(IAttendanceService):
    def __init__(self, registration_query=None):
        self.registration_query = registration_query or RegistrationQuery()

    @transaction.atomic
    def record_attendance(self, event_id: int, participant_id: int, status: str, actor):
        if status not in Attendance.Status.values:
            raise ValidationError({"status": "Select a valid attendance status."})

        event = get_accessible_event(actor, event_id, lock=True)
        confirmed_participant_ids = {
            entry.user_id for entry in self.registration_query.get_participant_list(event.pk)
        }
        if participant_id not in confirmed_participant_ids:
            raise ValidationError(
                {"participant_id": "Attendance can only be recorded for confirmed participants."}
            )

        attendance, _ = Attendance.objects.update_or_create(
            event=event,
            participant_id=participant_id,
            defaults={"status": status},
        )
        return attendance


class AttendanceQuery(IAttendanceQuery):
    def __init__(self, registration_query=None):
        self.registration_query = registration_query or RegistrationQuery()

    def get_event_attendance(self, event_id: int, actor) -> list[AttendanceEntry]:
        event = get_accessible_event(actor, event_id)
        participants = self.registration_query.get_participant_list(event.pk)
        participant_ids = [entry.user_id for entry in participants]
        if not participant_ids:
            return []

        users = get_user_model().objects.in_bulk(participant_ids)
        attendance_by_participant = {
            attendance.participant_id: attendance
            for attendance in Attendance.objects.filter(
                event_id=event.pk, participant_id__in=participant_ids
            )
        }

        entries = []
        for participant in participants:
            user = users.get(participant.user_id)
            attendance = attendance_by_participant.get(participant.user_id)
            if user is None:
                continue
            entries.append(
                AttendanceEntry(
                    event_id=event.pk,
                    participant_id=user.pk,
                    participant_username=user.get_username(),
                    participant_name=user.get_full_name() or user.get_username(),
                    status=attendance.status if attendance else None,
                    updated_at=attendance.updated_at if attendance else None,
                )
            )
        return entries


class ParticipationHistoryQuery(IHistoryQuery):
    def __init__(self, registration_query=None):
        self.registration_query = registration_query or RegistrationQuery()

    def get_user_history(self, user_id: int) -> tuple[list[HistoryEntry], list[HistoryEntry]]:
        registrations = self.registration_query.get_user_registrations(user_id)
        event_ids = {entry.event_id for entry in registrations}
        if not event_ids:
            return [], []

        events = Event.objects.select_related("category").in_bulk(event_ids)
        attendance_by_event = {
            attendance.event_id: attendance
            for attendance in Attendance.objects.filter(
                participant_id=user_id, event_id__in=event_ids
            )
        }
        now = timezone.now()
        upcoming = []
        past = []
        for registration in registrations:
            event = events.get(registration.event_id)
            if event is None:
                continue
            attendance = attendance_by_event.get(event.pk)
            entry = HistoryEntry(
                event_title=event.title,
                event_starts_at=timezone.localtime(event.starts_at),
                category_name=event.category.name,
                registration_status=registration.status,
                attendance_status=attendance.status if attendance else None,
                registered_at=registration.registered_at,
            )
            (upcoming if event.starts_at >= now else past).append(entry)

        upcoming.sort(key=lambda entry: entry.event_starts_at)
        past.sort(key=lambda entry: entry.event_starts_at, reverse=True)
        return upcoming, past


def parse_calendar_date(value: str | None) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return timezone.localdate()


def calendar_range(view_type: str, selected_date: date) -> dict:
    if view_type == "month":
        start_date = selected_date.replace(day=1)
        end_date = (start_date.replace(day=28) + timedelta(days=4)).replace(day=1)
        previous_date = (start_date - timedelta(days=1)).replace(day=1)
        next_date = end_date
        label = start_date.strftime("%B %Y")
    elif view_type == "week":
        start_date = selected_date - timedelta(days=selected_date.weekday())
        end_date = start_date + timedelta(days=7)
        previous_date = start_date - timedelta(days=7)
        next_date = end_date
        label = f"{start_date:%b %d, %Y} – {next_date - timedelta(days=1):%b %d, %Y}"
    elif view_type == "list":
        start_date = selected_date
        end_date = start_date + timedelta(days=30)
        previous_date = start_date - timedelta(days=30)
        next_date = end_date
        label = f"{start_date:%b %d, %Y} – {next_date - timedelta(days=1):%b %d, %Y}"
    else:
        raise ValueError("Unsupported calendar view.")

    local_timezone = timezone.get_current_timezone()
    return {
        "date_from": timezone.make_aware(datetime.combine(start_date, time.min), local_timezone),
        "date_to": timezone.make_aware(datetime.combine(end_date, time.min), local_timezone),
        "start_date": start_date,
        "end_date": end_date,
        "previous_date": previous_date,
        "next_date": next_date,
        "label": label,
    }


class CalendarQuery(ICalendarQuery):
    def __init__(self, event_query=None, registration_query=None):
        self.event_query = event_query or EventQuery()
        self.registration_query = registration_query or RegistrationQuery()

    def get_calendar(
        self,
        view_type: str,
        selected_date: date,
        category_id: int | None = None,
        actor=None,
        my_events: bool = False,
        registered_only: bool = False,
    ) -> dict:
        period = calendar_range(view_type, selected_date)
        events = self.event_query.list_published_events(
            category_id=category_id,
            date_from=period["date_from"],
            date_to=period["date_to"],
        )
        registration_status_by_event = {}
        is_authenticated = getattr(actor, "is_authenticated", False)
        if is_authenticated:
            active_statuses = {
                Registration.RegistrationStatus.PENDING,
                Registration.RegistrationStatus.WAITING,
                Registration.RegistrationStatus.CONFIRMED,
            }
            registration_status_by_event = {
                entry.event_id: entry.status
                for entry in self.registration_query.get_user_registrations(actor.pk)
                if entry.status in active_statuses
            }

        registered_event_ids = set(registration_status_by_event)
        if registered_only:
            events = [event for event in events if event.id in registered_event_ids]
        if my_events:
            events = [
                event
                for event in events
                if is_authenticated
                and (
                    event.organizer_id == actor.pk or event.id in registered_event_ids
                )
            ]

        display_events = [
            {
                "event": event,
                "local_starts_at": timezone.localtime(event.starts_at),
                "is_registered": event.id in registered_event_ids,
                "registration_status": registration_status_by_event.get(event.id),
            }
            for event in events
        ]
        events_by_date = {}
        for display_event in display_events:
            event_date = display_event["local_starts_at"].date()
            events_by_date.setdefault(event_date, []).append(display_event)

        days = []
        current_date = period["start_date"]
        while current_date < period["end_date"]:
            days.append({"date": current_date, "events": events_by_date.get(current_date, [])})
            current_date += timedelta(days=1)

        calendar_weeks = []
        if view_type == "month":
            leading_days = period["start_date"].weekday()
            padded_days = [None] * leading_days + days
            padded_days.extend([None] * ((-len(padded_days)) % 7))
            calendar_weeks = [padded_days[index:index + 7] for index in range(0, len(padded_days), 7)]

        return {
            **period,
            "view_type": view_type,
            "selected_date": selected_date,
            "events": display_events,
            "calendar_days": days,
            "calendar_weeks": calendar_weeks,
        }


def get_attendance_events(actor):
    if not getattr(actor, "is_authenticated", False):
        raise PermissionDenied
    events = Event.objects.select_related("category")
    if actor.is_staff or actor.is_superuser:
        return events
    if not actor.has_perm("events.change_event"):
        raise PermissionDenied
    return events.filter(organizer_id=actor.pk)


def _report_summary(event_id, event_title, category_name, registered_count, status_counts):
    present = status_counts[Attendance.Status.PRESENT]
    late = status_counts[Attendance.Status.LATE]
    absent = status_counts[Attendance.Status.ABSENT]
    excused = status_counts[Attendance.Status.EXCUSED]
    attended = present + late
    recorded_responses = attended + absent
    return ReportSummary(
        event_id=event_id,
        event_title=event_title,
        category_name=category_name,
        registered_count=registered_count,
        present_count=present,
        late_count=late,
        attended_count=attended,
        no_show_count=absent,
        excused_count=excused,
        recorded_response_count=recorded_responses,
        no_show_rate=absent / recorded_responses if recorded_responses else 0,
    )


class ParticipationReportQuery(IReportQuery):
    def __init__(self, registration_query=None):
        self.registration_query = registration_query or RegistrationQuery()

    def get_report(self, actor) -> dict:
        if not getattr(actor, "is_authenticated", False):
            raise PermissionDenied

        events = Event.objects.select_related("category")
        if not (actor.is_staff or actor.is_superuser):
            if not actor.has_perm("events.view_event"):
                raise PermissionDenied
            events = events.filter(organizer_id=actor.pk)

        events = list(events)
        participants_by_event = {}
        confirmed_pairs = set()
        for event in events:
            participant_entries = self.registration_query.get_participant_list(event.pk)
            participant_ids = {entry.user_id for entry in participant_entries}
            participants_by_event[event.pk] = participant_ids
            confirmed_pairs.update((event.pk, participant_id) for participant_id in participant_ids)

        status_counts_by_event = defaultdict(lambda: defaultdict(int))
        for event_id, participant_id, status in Attendance.objects.filter(
            event_id__in=[event.pk for event in events]
        ).values_list("event_id", "participant_id", "status"):
            if (event_id, participant_id) in confirmed_pairs:
                status_counts_by_event[event_id][status] += 1

        event_summaries = []
        category_totals = {}
        for event in events:
            summary = _report_summary(
                event_id=event.pk,
                event_title=event.title,
                category_name=event.category.name,
                registered_count=len(participants_by_event[event.pk]),
                status_counts=status_counts_by_event[event.pk],
            )
            event_summaries.append(summary)
            totals = category_totals.setdefault(
                event.category_id,
                {
                    "category_name": event.category.name,
                    "registered_count": 0,
                    "status_counts": defaultdict(int),
                },
            )
            totals["registered_count"] += summary.registered_count
            for status in Attendance.Status.values:
                totals["status_counts"][status] += status_counts_by_event[event.pk][status]

        category_summaries = [
            _report_summary(
                event_id=None,
                event_title="Category total",
                category_name=totals["category_name"],
                registered_count=totals["registered_count"],
                status_counts=totals["status_counts"],
            )
            for _, totals in sorted(
                category_totals.items(), key=lambda item: item[1]["category_name"]
            )
        ]
        return {
            "event_summaries": event_summaries,
            "category_summaries": category_summaries,
        }