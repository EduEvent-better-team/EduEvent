from datetime import UTC, datetime, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from backend.modules.events.models import Category, Event, Notification
from backend.modules.events.services import (
    EventQuery, NotificationService, cancel_event, create_event,
    create_category, delete_category, notification_history, publish_event,
    mark_notification_read, update_category, update_event,
)
from .helpers import create_event_record, create_organizer, event_data


class EventServiceTests(TestCase):
    def setUp(self):
        self.organizer = create_organizer()
        self.event = create_event_record(self.organizer)

    def test_query_exposes_only_published_details(self):
        query = EventQuery()
        self.assertIsNone(query.get_event_details(self.event.pk))
        publish_event(self.organizer, self.event.pk)
        details = query.get_event_details(self.event.pk)
        self.assertEqual(details.title, self.event.title)
        self.assertEqual(details.participant_limit, 20)
        self.assertEqual(details.category_name, "Workshops")
        cancel_event(self.organizer, self.event.pk)
        self.assertIsNone(query.get_event_details(self.event.pk))
        self.assertIsNone(query.get_event_details(999999))

    def test_catalogue_and_calendar_share_published_details(self):
        start = self.event.starts_at
        end = start + timedelta(days=1)
        other = Category.objects.create(name="Lectures")

        def published(at, category):
            return create_event_record(
                self.organizer, status=Event.Status.PUBLISHED, starts_at=at, category=category
            )

        last = published(end, self.event.category)
        first = published(start, self.event.category)
        middle = published(start + timedelta(hours=1), other)
        create_event_record(self.organizer, status=Event.Status.CANCELLED)
        query = EventQuery()
        with self.assertNumQueries(1):
            events = query.list_published_events()
        self.assertEqual([item.id for item in events], [first.pk, middle.pk, last.pk])
        self.assertEqual(query.list_published_events(date_from=start, date_to=end), events[:2])
        self.assertEqual(query.list_published_events(date_from=end), events[2:])
        self.assertEqual(query.list_published_events(date_to=start), [])
        self.assertEqual(
            query.list_published_events(self.event.category_id, start, end),
            [query.get_event_details(first.pk)],
        )

    def test_creation_ignores_forged_owner_and_status(self):
        data = event_data()
        data.update(organizer_id=999999, status=Event.Status.PUBLISHED)
        event = create_event(self.organizer, data)
        self.assertEqual(event.organizer, self.organizer)
        self.assertEqual(event.status, Event.Status.DRAFT)

    def test_all_changes_require_ownership(self):
        other = create_organizer("other")
        for action in (publish_event, cancel_event):
            with self.subTest(action=action.__name__), self.assertRaises(PermissionDenied):
                action(other, self.event.pk)
        with self.assertRaises(PermissionDenied):
            update_event(other, self.event.pk, event_data())

    def test_participant_cannot_create_event(self):
        participant = get_user_model().objects.create_user(username="participant")
        with self.assertRaises(PermissionDenied):
            create_event(participant, event_data())

    def test_capacity_cannot_be_zero_or_reduced_after_publication(self):
        data = event_data()
        data["participant_limit"] = 0
        with self.assertRaises(ValidationError):
            update_event(self.organizer, self.event.pk, data)
        publish_event(self.organizer, self.event.pk)
        data["participant_limit"] = 10
        with self.assertRaises(ValidationError):
            update_event(self.organizer, self.event.pk, data)
        data["participant_limit"] = 30
        self.assertEqual(update_event(self.organizer, self.event.pk, data).participant_limit, 30)

    def test_database_rejects_zero_capacity_and_invalid_status(self):
        for changes in ({"participant_limit": 0}, {"status": "invalid"}):
            with self.subTest(changes=changes), self.assertRaises(IntegrityError), transaction.atomic():
                Event.objects.filter(pk=self.event.pk).update(**changes)

    def test_cancelled_event_cannot_be_edited_or_published(self):
        cancel_event(self.organizer, self.event.pk)
        with self.assertRaises(ValidationError):
            publish_event(self.organizer, self.event.pk)
        with self.assertRaises(ValidationError):
            update_event(self.organizer, self.event.pk, event_data())

    def test_cancelled_event_is_terminal(self):
        cancel_event(self.organizer, self.event.pk)
        with self.assertRaises(ValidationError):
            cancel_event(self.organizer, self.event.pk)

    def test_category_operations_require_dedicated_permissions(self):
        user = get_user_model().objects.create_user(username="regular")
        data = {"name": "New"}
        with self.assertRaises(PermissionDenied):
            create_category(user, data)
        with self.assertRaises(PermissionDenied):
            update_category(user, self.event.category_id, data)
        with self.assertRaises(PermissionDenied):
            delete_category(user, self.event.category_id)

    def test_category_validation_also_applies_outside_forms(self):
        category = create_category(self.organizer, {"name": " Talks "})
        self.assertEqual(category.name, "Talks")
        for name in ("  ", " Workshops "):
            with self.assertRaises(ValidationError):
                update_category(self.organizer, category.pk, {"name": name})
        category.refresh_from_db()
        self.assertEqual(category.name, "Talks")

    def test_past_event_cannot_be_published(self):
        Event.objects.filter(pk=self.event.pk).update(starts_at=timezone.now() - timedelta(days=1))
        with self.assertRaises(ValidationError):
            publish_event(self.organizer, self.event.pk)


class NotificationServiceTests(TestCase):
    def setUp(self):
        self.user = create_organizer()
        self.event = create_event_record(self.user, status=Event.Status.PUBLISHED)
        self.service = NotificationService()

    def test_immediate_and_read_notifications_stay_in_history(self):
        notification_id = self.service.create_notification(self.user.pk, "Welcome")
        Notification.objects.filter(pk=notification_id).update(read_at=timezone.now())
        self.assertEqual(list(notification_history(self.user).values_list("pk", flat=True)), [notification_id])

    def test_reminder_appears_only_when_due(self):
        reminder_id = self.service.schedule_reminder(
            self.user.pk, self.event.pk, timezone.now() + timedelta(days=1)
        )
        self.assertFalse(notification_history(self.user).exists())
        Notification.objects.filter(pk=reminder_id).update(deliver_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(notification_history(self.user).get().pk, reminder_id)

    def test_history_is_private(self):
        other = create_organizer("other")
        self.service.create_notification(other.pk, "Private")
        self.assertFalse(notification_history(self.user).exists())

    def test_empty_message_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.service.create_notification(self.user.pk, "  ")

    def test_reminder_requires_published_event_and_valid_time(self):
        for deliver_at in (timezone.now() - timedelta(seconds=1), self.event.starts_at):
            with self.subTest(deliver_at=deliver_at), self.assertRaises(ValidationError):
                self.service.schedule_reminder(self.user.pk, self.event.pk, deliver_at)
        cancel_event(self.user, self.event.pk)
        with self.assertRaises(ValidationError):
            self.service.schedule_reminder(self.user.pk, self.event.pk, timezone.now() + timedelta(hours=1))

    def test_cancellation_replaces_pending_reminder_but_preserves_delivered_history(self):
        delivered_id = self.service.create_notification(self.user.pk, "Already delivered", event_id=self.event.pk)
        reminder_id = self.service.schedule_reminder(
            self.user.pk, self.event.pk, timezone.now() + timedelta(days=1)
        )
        cancel_event(self.user, self.event.pk)
        self.assertEqual(notification_history(self.user).count(), 2)
        self.assertIn("cancelled", Notification.objects.get(pk=reminder_id).message)
        self.assertEqual(Notification.objects.get(pk=delivered_id).message, "Already delivered")

    def test_rescheduling_releases_pending_reminder_as_event_update(self):
        reminder_id = self.service.schedule_reminder(
            self.user.pk, self.event.pk, timezone.now() + timedelta(days=1)
        )
        data = event_data()
        data["starts_at"] = self.event.starts_at + timedelta(days=2)
        update_event(self.user, self.event.pk, data)
        self.assertIn("Event updated", notification_history(self.user).get(pk=reminder_id).message)

    def test_reminder_uses_warsaw_summer_time(self):
        self.event.starts_at = datetime(2099, 7, 1, 12, tzinfo=UTC)
        self.event.save()
        pk = self.service.schedule_reminder(
            self.user.pk, self.event.pk, self.event.starts_at - timedelta(hours=1)
        )
        self.assertIn("2099-07-01 14:00 CEST", Notification.objects.get(pk=pk).message)

    def test_naive_reminder_is_rejected_without_writing(self):
        with self.assertRaises(ValidationError):
            self.service.schedule_reminder(self.user.pk, self.event.pk, datetime(2030, 1, 1))
        self.assertFalse(Notification.objects.exists())

    def test_only_recipient_can_mark_due_notice_read(self):
        pk = self.service.create_notification(self.user.pk, "Hello")
        with self.assertRaises(Notification.DoesNotExist):
            mark_notification_read(create_organizer("another"), pk)
        first = mark_notification_read(self.user, pk)
        self.assertIsNotNone(first.read_at)
        self.assertEqual(mark_notification_read(self.user, pk).read_at, first.read_at)
