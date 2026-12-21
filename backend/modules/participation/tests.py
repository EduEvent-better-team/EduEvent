import csv
from datetime import date, datetime, timedelta, timezone as datetime_timezone
from io import StringIO
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from backend.modules.events.models import Category, Event
from backend.modules.registrations.models import Registration

from .models import Attendance
from .services import AttendanceService, CalendarQuery, ParticipationReportQuery, calendar_range

User = get_user_model()


class AttendanceServiceTests(TestCase):
    def setUp(self):
        self.organizer = User.objects.create_user(username="organizer", password="pw")
        self.other_organizer = User.objects.create_user(username="other", password="pw")
        self.participant = User.objects.create_user(username="participant", password="pw")
        self.staff = User.objects.create_user(username="staff", password="pw", is_staff=True)
        self.category = Category.objects.create(name="Workshops")
        self.event = self.create_event(self.organizer)
        self.registration = Registration.objects.create(
            event=self.event,
            user=self.participant,
            status=Registration.RegistrationStatus.CONFIRMED,
        )
        self.service = AttendanceService()
        permission = Permission.objects.get(content_type__app_label="events", codename="change_event")
        self.organizer.user_permissions.add(permission)

    def create_event(self, organizer, title="Workshop"):
        return Event.objects.create(
            organizer=organizer,
            title=title,
            description="Intro",
            starts_at=timezone.now() + timedelta(days=7),
            location="Room 1",
            presenter="Presenter",
            participant_limit=10,
            category=self.category,
            status=Event.Status.PUBLISHED,
        )

    def test_records_and_updates_all_supported_statuses(self):
        for status in Attendance.Status.values:
            attendance = self.service.record_attendance(
                self.event.pk, self.participant.pk, status, self.organizer
            )
            self.assertEqual(attendance.status, status)

        self.assertEqual(
            Attendance.objects.filter(event=self.event, participant=self.participant).count(), 1
        )

    def test_staff_can_manage_another_organizers_event(self):
        event = self.create_event(self.other_organizer, title="Other workshop")
        Registration.objects.create(
            event=event,
            user=self.participant,
            status=Registration.RegistrationStatus.CONFIRMED,
        )

        attendance = self.service.record_attendance(
            event.pk, self.participant.pk, Attendance.Status.PRESENT, self.staff
        )

        self.assertEqual(attendance.event_id, event.pk)

    def test_organizer_needs_permission_and_ownership(self):
        with self.assertRaises(PermissionDenied):
            self.service.record_attendance(
                self.event.pk, self.participant.pk, Attendance.Status.PRESENT, self.other_organizer
            )

        self.other_organizer.user_permissions.add(
            Permission.objects.get(content_type__app_label="events", codename="change_event")
        )
        self.other_organizer = User.objects.get(pk=self.other_organizer.pk)
        with self.assertRaises(PermissionDenied):
            self.service.record_attendance(
                self.event.pk, self.participant.pk, Attendance.Status.PRESENT, self.other_organizer
            )

    def test_anonymous_actor_is_rejected(self):
        with self.assertRaises(PermissionDenied):
            self.service.record_attendance(
                self.event.pk, self.participant.pk, Attendance.Status.PRESENT, AnonymousUser()
            )

    def test_only_confirmed_participants_can_receive_attendance(self):
        for username, status in (
            ("waiting", Registration.RegistrationStatus.WAITING),
            ("cancelled", Registration.RegistrationStatus.CANCELLED),
        ):
            participant = User.objects.create_user(username=username, password="pw")
            Registration.objects.create(event=self.event, user=participant, status=status)
            with self.subTest(status=status), self.assertRaises(ValidationError):
                self.service.record_attendance(
                    self.event.pk, participant.pk, Attendance.Status.PRESENT, self.organizer
                )

    def test_invalid_attendance_status_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.service.record_attendance(self.event.pk, self.participant.pk, "unknown", self.organizer)


class AttendanceViewTests(TestCase):
    def setUp(self):
        self.organizer = User.objects.create_user(username="organizer", password="pw")
        self.participant = User.objects.create_user(username="participant", password="pw")
        self.category = Category.objects.create(name="Talks")
        self.event = Event.objects.create(
            organizer=self.organizer,
            title="Keynote",
            description="Main talk",
            starts_at=timezone.now() + timedelta(days=3),
            location="Hall A",
            presenter="Presenter",
            participant_limit=2,
            category=self.category,
            status=Event.Status.PUBLISHED,
        )
        Registration.objects.create(
            event=self.event,
            user=self.participant,
            status=Registration.RegistrationStatus.CONFIRMED,
        )
        permission = Permission.objects.get(content_type__app_label="events", codename="change_event")
        self.organizer.user_permissions.add(permission)

    def test_authorized_organizer_can_view_and_update_attendance(self):
        self.client.force_login(self.organizer)
        response = self.client.get(
            reverse("participation:attendance_list", args=[self.event.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.participant.username)
        self.assertContains(
            response,
            reverse("participation:attendance_csv", args=[self.event.pk]),
        )

        response = self.client.post(
            reverse(
                "participation:attendance_update",
                args=[self.event.pk, self.participant.pk],
            ),
            {"status": Attendance.Status.LATE},
        )
        self.assertRedirects(
            response, reverse("participation:attendance_list", args=[self.event.pk])
        )
        self.assertEqual(
            Attendance.objects.get(event=self.event, participant=self.participant).status,
            Attendance.Status.LATE,
        )

    def test_unrelated_user_cannot_view_attendance(self):
        unrelated = User.objects.create_user(username="unrelated", password="pw")
        self.client.force_login(unrelated)

        response = self.client.get(
            reverse("participation:attendance_list", args=[self.event.pk])
        )

        self.assertEqual(response.status_code, 403)


class ParticipationHistoryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="history-user", password="pw")
        self.other_user = User.objects.create_user(username="history-other", password="pw")
        self.category = Category.objects.create(name="History category")
        self.future_event = self.create_event(
            "Upcoming event", timezone.now() + timedelta(days=5)
        )
        self.past_event = self.create_event(
            "Past event", timezone.now() - timedelta(days=5)
        )
        self.private_event = self.create_event(
            "Another user's event", timezone.now() + timedelta(days=2)
        )
        Registration.objects.create(
            event=self.future_event,
            user=self.user,
            status=Registration.RegistrationStatus.CONFIRMED,
        )
        Registration.objects.create(
            event=self.past_event,
            user=self.user,
            status=Registration.RegistrationStatus.CANCELLED,
        )
        Registration.objects.create(
            event=self.private_event,
            user=self.other_user,
            status=Registration.RegistrationStatus.CONFIRMED,
        )
        Attendance.objects.create(
            event=self.future_event, participant=self.user, status=Attendance.Status.LATE
        )
        Attendance.objects.create(
            event=self.past_event, participant=self.user, status=Attendance.Status.EXCUSED
        )

    def create_event(self, title, starts_at):
        return Event.objects.create(
            organizer=self.other_user,
            title=title,
            description="History test",
            starts_at=starts_at,
            location="Room 1",
            presenter="Presenter",
            participant_limit=10,
            category=self.category,
            status=Event.Status.PUBLISHED,
        )

    def test_history_groups_only_the_current_users_events_and_statuses(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("participation:history"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Upcoming event")
        self.assertContains(response, "Past event")
        self.assertNotContains(response, "Another user's event")
        upcoming = response.context["upcoming"]
        past = response.context["past"]
        self.assertEqual([entry.event_title for entry in upcoming], ["Upcoming event"])
        self.assertEqual([entry.event_title for entry in past], ["Past event"])
        self.assertEqual(upcoming[0].registration_status, Registration.RegistrationStatus.CONFIRMED)
        self.assertEqual(upcoming[0].attendance_status, Attendance.Status.LATE)
        self.assertEqual(past[0].registration_status, Registration.RegistrationStatus.CANCELLED)
        self.assertEqual(past[0].attendance_status, Attendance.Status.EXCUSED)

    def test_history_requires_authentication(self):
        response = self.client.get(reverse("participation:history"))

        self.assertEqual(response.status_code, 302)


class CalendarQueryTests(SimpleTestCase):
    def setUp(self):
        starts_at = datetime(2026, 6, 10, 12, tzinfo=ZoneInfo("Europe/Warsaw"))
        self.events = [
            SimpleNamespace(
                id=event_id,
                organizer_id=99,
                title=title,
                starts_at=starts_at,
                category_name="Calendar category",
            )
            for event_id, title in enumerate(
                (
                    "Confirmed event",
                    "Waiting event",
                    "Pending event",
                    "Cancelled event",
                    "Unrelated event",
                ),
                start=1,
            )
        ]
        registrations = [
            SimpleNamespace(event_id=1, status=Registration.RegistrationStatus.CONFIRMED),
            SimpleNamespace(event_id=2, status=Registration.RegistrationStatus.WAITING),
            SimpleNamespace(event_id=3, status=Registration.RegistrationStatus.PENDING),
            SimpleNamespace(event_id=4, status=Registration.RegistrationStatus.CANCELLED),
        ]

        class FakeEventQuery:
            def list_published_events(self, category_id=None, date_from=None, date_to=None):
                return [
                    event for event in self.events
                    if date_from <= event.starts_at < date_to
                ]

        class FakeRegistrationQuery:
            def get_user_registrations(self, user_id):
                return registrations

        event_query = FakeEventQuery()
        event_query.events = self.events
        self.query = CalendarQuery(
            event_query=event_query,
            registration_query=FakeRegistrationQuery(),
        )
        self.actor = SimpleNamespace(is_authenticated=True, pk=7)

    def get_calendar(self, **filters):
        return self.query.get_calendar(
            view_type="month",
            selected_date=date(2026, 6, 15),
            actor=self.actor,
            **filters,
        )

    def test_registered_only_filters_active_registrations_and_marks_them(self):
        calendar = self.get_calendar(registered_only=True)

        self.assertEqual(
            {item["event"].title for item in calendar["events"]},
            {"Confirmed event", "Waiting event", "Pending event"},
        )
        for item in calendar["events"]:
            self.assertTrue(item["is_registered"])
            self.assertIn(item["registration_status"], {
                Registration.RegistrationStatus.CONFIRMED,
                Registration.RegistrationStatus.WAITING,
                Registration.RegistrationStatus.PENDING,
            })

    def test_cancelled_and_unrelated_events_are_not_marked_as_registered(self):
        calendar = self.get_calendar()

        items_by_title = {item["event"].title: item for item in calendar["events"]}
        self.assertTrue(items_by_title["Confirmed event"]["is_registered"])
        self.assertTrue(items_by_title["Waiting event"]["is_registered"])
        self.assertTrue(items_by_title["Pending event"]["is_registered"])
        self.assertFalse(items_by_title["Cancelled event"]["is_registered"])
        self.assertFalse(items_by_title["Unrelated event"]["is_registered"])


class CalendarViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="calendar-user", password="pw")
        self.other_user = User.objects.create_user(username="calendar-other", password="pw")
        self.category = Category.objects.create(name="Calendar category")
        self.other_category = Category.objects.create(name="Other category")

    @staticmethod
    def local_datetime(year, month, day, hour=12):
        return datetime(year, month, day, hour, tzinfo=ZoneInfo("Europe/Warsaw"))

    def create_event(
        self,
        title,
        starts_at,
        *,
        organizer=None,
        category=None,
        status=Event.Status.PUBLISHED,
    ):
        return Event.objects.create(
            organizer=organizer or self.other_user,
            title=title,
            description="Calendar test",
            starts_at=starts_at,
            location="Room 1",
            presenter="Presenter",
            participant_limit=10,
            category=category or self.category,
            status=status,
        )

    def test_month_filters_by_category_date_range_and_published_status(self):
        matching = self.create_event("Matching June event", self.local_datetime(2026, 6, 10))
        self.create_event(
            "Other category event",
            self.local_datetime(2026, 6, 11),
            category=self.other_category,
        )
        self.create_event("Previous month event", self.local_datetime(2026, 5, 31))
        self.create_event(
            "Unpublished event",
            self.local_datetime(2026, 6, 12),
            status=Event.Status.DRAFT,
        )
        self.create_event("Next month event", self.local_datetime(2026, 7, 1))

        response = self.client.get(
            reverse("participation:calendar_view", kwargs={"view_type": "month"}),
            {"date": "2026-06-15", "category": self.category.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, matching.title)
        self.assertNotContains(response, "Other category event")
        self.assertNotContains(response, "Previous month event")
        self.assertNotContains(response, "Unpublished event")
        self.assertNotContains(response, "Next month event")

    def test_week_and_list_views_use_half_open_date_ranges(self):
        self.create_event("Sunday event", self.local_datetime(2026, 6, 21))
        self.create_event("Next week event", self.local_datetime(2026, 6, 22))
        self.create_event("End of list event", self.local_datetime(2026, 7, 14))
        self.create_event("Outside list event", self.local_datetime(2026, 7, 15))

        week_response = self.client.get(
            reverse("participation:calendar_view", kwargs={"view_type": "week"}),
            {"date": "2026-06-17"},
        )
        list_response = self.client.get(
            reverse("participation:calendar_view", kwargs={"view_type": "list"}),
            {"date": "2026-06-15"},
        )

        self.assertContains(week_response, "Sunday event")
        self.assertNotContains(week_response, "Next week event")
        self.assertContains(list_response, "End of list event")
        self.assertNotContains(list_response, "Outside list event")

    def test_registered_only_filter_is_applied_and_preserved_for_anonymous_users(self):
        event = self.create_event("Registered-only event", self.local_datetime(2026, 6, 10))

        response = self.client.get(
            reverse("participation:calendar_view", kwargs={"view_type": "month"}),
            {"date": "2026-06-15", "registered_only": "1"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, event.title)
        self.assertTrue(response.context["registered_only"])
        self.assertIn("registered_only=1", response.context["previous_url"])

    def test_my_events_includes_owned_and_actively_registered_events(self):
        owned = self.create_event(
            "Owned published event",
            self.local_datetime(2026, 6, 10),
            organizer=self.user,
        )
        confirmed = self.create_event("Confirmed event", self.local_datetime(2026, 6, 11))
        waiting = self.create_event("Waiting event", self.local_datetime(2026, 6, 12))
        cancelled = self.create_event(
            "Cancelled registration event", self.local_datetime(2026, 6, 13)
        )
        self.create_event("Unrelated event", self.local_datetime(2026, 6, 14))
        unpublished_owned = self.create_event(
            "Unpublished owned event",
            self.local_datetime(2026, 6, 15),
            organizer=self.user,
            status=Event.Status.DRAFT,
        )
        Registration.objects.create(
            event=confirmed,
            user=self.user,
            status=Registration.RegistrationStatus.CONFIRMED,
        )
        Registration.objects.create(
            event=waiting,
            user=self.user,
            status=Registration.RegistrationStatus.WAITING,
        )
        Registration.objects.create(
            event=cancelled,
            user=self.user,
            status=Registration.RegistrationStatus.CANCELLED,
        )
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("participation:calendar_view", kwargs={"view_type": "month"}),
            {"date": "2026-06-15", "my_events": "1"},
        )

        self.assertContains(response, owned.title)
        self.assertContains(response, confirmed.title)
        self.assertContains(response, waiting.title)
        self.assertNotContains(response, cancelled.title)
        self.assertNotContains(response, "Unrelated event")
        self.assertNotContains(response, unpublished_owned.title)

    def test_date_ranges_are_aware_and_respect_warsaw_dst(self):
        with timezone.override(ZoneInfo("Europe/Warsaw")):
            month = calendar_range("month", date(2026, 3, 15))
            week = calendar_range("week", date(2026, 6, 17))
            listing = calendar_range("list", date(2026, 6, 17))

        self.assertEqual(month["date_from"].date(), date(2026, 3, 1))
        self.assertEqual(month["date_to"].date(), date(2026, 4, 1))
        self.assertTrue(timezone.is_aware(month["date_from"]))
        self.assertEqual(month["date_from"].utcoffset(), timedelta(hours=1))
        self.assertEqual(month["date_to"].utcoffset(), timedelta(hours=2))
        elapsed = month["date_to"].astimezone(datetime_timezone.utc) - month[
            "date_from"
        ].astimezone(datetime_timezone.utc)
        self.assertEqual(elapsed, timedelta(days=30, hours=23))
        self.assertEqual(week["start_date"], date(2026, 6, 15))
        self.assertEqual(week["end_date"], date(2026, 6, 22))
        self.assertEqual(listing["end_date"], date(2026, 7, 17))

    def test_my_events_filter_for_anonymous_users_is_empty(self):
        self.create_event("Public event", self.local_datetime(2026, 6, 10))

        response = self.client.get(
            reverse("participation:calendar_view", kwargs={"view_type": "month"}),
            {"date": "2026-06-15", "my_events": "1"},
        )

        self.assertNotContains(response, "Public event")


class ParticipationReportTests(TestCase):
    def setUp(self):
        self.organizer = User.objects.create_user(username="report-organizer", password="pw")
        self.other_organizer = User.objects.create_user(username="report-other", password="pw")
        self.staff = User.objects.create_user(username="report-staff", password="pw", is_staff=True)
        self.category = Category.objects.create(name="Report category")
        self.other_category = Category.objects.create(name="Other report category")
        self.event = self.create_event("Organizer event", self.organizer, self.category)
        self.empty_event = self.create_event("No response event", self.organizer, self.category)
        self.other_event = self.create_event(
            "Other organizer event", self.other_organizer, self.other_category
        )
        self.add_confirmed_participants(
            self.event,
            [
                Attendance.Status.PRESENT,
                Attendance.Status.LATE,
                Attendance.Status.ABSENT,
                Attendance.Status.EXCUSED,
                None,
            ],
        )
        self.add_confirmed_participants(self.empty_event, [None])
        self.add_confirmed_participants(self.other_event, [Attendance.Status.ABSENT])
        self.organizer.user_permissions.add(
            Permission.objects.get(content_type__app_label="events", codename="view_event")
        )

    def create_event(self, title, organizer, category):
        return Event.objects.create(
            organizer=organizer,
            title=title,
            description="Report test",
            starts_at=timezone.now() + timedelta(days=5),
            location="Room 1",
            presenter="Presenter",
            participant_limit=10,
            category=category,
            status=Event.Status.PUBLISHED,
        )

    def add_confirmed_participants(self, event, attendance_statuses):
        for index, status in enumerate(attendance_statuses):
            participant = User.objects.create_user(
                username=f"{event.pk}-report-participant-{index}", password="pw"
            )
            Registration.objects.create(
                event=event,
                user=participant,
                status=Registration.RegistrationStatus.CONFIRMED,
            )
            if status is not None:
                Attendance.objects.create(event=event, participant=participant, status=status)

    def test_organizer_report_scopes_events_and_uses_defined_denominator(self):
        report = ParticipationReportQuery().get_report(self.organizer)

        self.assertEqual(
            {summary.event_title for summary in report["event_summaries"]},
            {"Organizer event", "No response event"},
        )
        event_summary = next(
            summary for summary in report["event_summaries"] if summary.event_id == self.event.pk
        )
        self.assertEqual(event_summary.registered_count, 5)
        self.assertEqual(event_summary.attended_count, 2)
        self.assertEqual(event_summary.no_show_count, 1)
        self.assertEqual(event_summary.excused_count, 1)
        self.assertEqual(event_summary.recorded_response_count, 3)
        self.assertAlmostEqual(event_summary.no_show_rate, 1 / 3)

        category_summary = report["category_summaries"][0]
        self.assertEqual(category_summary.category_name, self.category.name)
        self.assertEqual(category_summary.registered_count, 6)
        self.assertEqual(category_summary.attended_count, 2)
        self.assertEqual(category_summary.no_show_count, 1)
        self.assertEqual(category_summary.recorded_response_count, 3)
        self.assertAlmostEqual(category_summary.no_show_rate, 1 / 3)
        empty_summary = next(
            summary
            for summary in report["event_summaries"]
            if summary.event_id == self.empty_event.pk
        )
        self.assertEqual(empty_summary.no_show_rate, 0)

    def test_staff_can_report_all_events_and_other_users_need_permission(self):
        staff_report = ParticipationReportQuery().get_report(self.staff)
        self.assertEqual(len(staff_report["event_summaries"]), 3)
        self.assertIn(
            "Other organizer event",
            {summary.event_title for summary in staff_report["event_summaries"]},
        )

        unrelated = User.objects.create_user(username="report-unrelated", password="pw")
        with self.assertRaises(PermissionDenied):
            ParticipationReportQuery().get_report(unrelated)

    def test_report_csv_has_attachment_utf8_and_formula_safe_quoted_cells(self):
        event = self.create_event(
            '=SUM(1,1), "Workshop"\nŁódź', self.organizer, self.category
        )
        self.client.force_login(self.organizer)

        response = self.client.get(reverse("participation:report_csv"))

        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn(
            'attachment; filename="participation-report.csv"',
            response["Content-Disposition"],
        )
        rows = list(csv.reader(StringIO(response.content.decode("utf-8"))))
        self.assertEqual(rows[0][0], "Report type")
        event_row = next(row for row in rows if row[0] == "Event" and row[1] == str(event.pk))
        self.assertEqual(event_row[2], "'" + event.title)
        self.assertIn("Łódź", response.content.decode("utf-8"))

    def test_report_page_renders_for_authorized_organizer(self):
        self.client.force_login(self.organizer)

        response = self.client.get(reverse("participation:report_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Organizer event")
        self.assertNotContains(response, "Other organizer event")


class AttendanceCsvTests(TestCase):
    def setUp(self):
        self.organizer = User.objects.create_user(username="csv-organizer", password="pw")
        self.category = Category.objects.create(name="CSV category")
        self.event = Event.objects.create(
            organizer=self.organizer,
            title="CSV event",
            description="CSV test",
            starts_at=timezone.now() + timedelta(days=5),
            location="Room 1",
            presenter="Presenter",
            participant_limit=10,
            category=self.category,
            status=Event.Status.PUBLISHED,
        )
        self.participant = User.objects.create_user(
            username="csv-participant",
            password="pw",
            first_name='=SUM(1,1), "Participant"\nSecond line',
            last_name="User",
        )
        Registration.objects.create(
            event=self.event,
            user=self.participant,
            status=Registration.RegistrationStatus.CONFIRMED,
        )
        Attendance.objects.create(
            event=self.event,
            participant=self.participant,
            status=Attendance.Status.PRESENT,
        )
        self.organizer.user_permissions.add(
            Permission.objects.get(content_type__app_label="events", codename="change_event")
        )

    def test_attendance_csv_is_utf8_quoted_and_formula_safe(self):
        self.client.force_login(self.organizer)

        response = self.client.get(
            reverse("participation:attendance_csv", args=[self.event.pk])
        )

        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn(
            f'attachment; filename="attendance-{self.event.pk}.csv"',
            response["Content-Disposition"],
        )
        rows = list(csv.reader(StringIO(response.content.decode("utf-8"))))
        self.assertEqual(
            rows[0],
            ["Participant ID", "Participant", "Username", "Attendance status", "Updated at"],
        )
        self.assertEqual(rows[1][1], "'" + self.participant.get_full_name())
        self.assertEqual(rows[1][3], Attendance.Status.PRESENT)


class ParticipationNavigationTests(TestCase):
    def test_navigation_links_point_to_feature_routes(self):
        staff = User.objects.create_user(
            username="navigation-staff", password="pw", is_staff=True
        )
        self.client.force_login(staff)

        response = self.client.get(reverse("participation:calendar"))

        self.assertContains(response, reverse("participation:calendar"))
        self.assertContains(response, reverse("participation:history"))
        self.assertContains(response, reverse("participation:attendance_events"))
        self.assertContains(response, reverse("participation:report_list"))