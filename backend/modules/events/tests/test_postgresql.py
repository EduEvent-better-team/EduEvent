from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest import skipUnless

from django.db import DatabaseError, connection, connections, transaction
from django.test import TransactionTestCase
from django.utils import timezone

from backend.modules.events.models import Event, Notification
from backend.modules.events.services import NotificationService, cancel_event
from .helpers import create_event_record, create_organizer


def try_event_lock(event_id):
    try:
        with transaction.atomic():
            Event.objects.select_for_update(nowait=True).get(pk=event_id)
        return "available"
    except DatabaseError as error:
        return getattr(error.__cause__, "sqlstate", None)
    finally:
        connections.close_all()


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locks.")
class PostgreSQLTransactionTests(TransactionTestCase):
    def setUp(self):
        self.organizer = create_organizer()
        self.event = create_event_record(self.organizer, status=Event.Status.PUBLISHED)

    def test_scheduling_locks_event_until_transaction_commits(self):
        with ThreadPoolExecutor(max_workers=1) as executor:
            with transaction.atomic():
                NotificationService().schedule_reminder(
                    self.organizer.pk,
                    self.event.pk,
                    timezone.now() + timedelta(hours=1),
                )
                result = executor.submit(try_event_lock, self.event.pk).result(timeout=10)
                self.assertEqual(result, "55P03")
            result = executor.submit(try_event_lock, self.event.pk).result(timeout=10)
            self.assertEqual(result, "available")

    def test_cancellation_and_pending_notification_roll_back_together(self):
        notification_id = NotificationService().schedule_reminder(
            self.organizer.pk,
            self.event.pk,
            timezone.now() + timedelta(hours=1),
        )
        original = Notification.objects.get(pk=notification_id)
        with self.assertRaisesMessage(RuntimeError, "Abort transaction"):
            with transaction.atomic():
                cancel_event(self.organizer, self.event.pk)
                raise RuntimeError("Abort transaction")
        self.event.refresh_from_db()
        notification = Notification.objects.get(pk=notification_id)
        self.assertEqual(self.event.status, Event.Status.PUBLISHED)
        self.assertEqual(notification.message, original.message)
        self.assertEqual(notification.deliver_at, original.deliver_at)
