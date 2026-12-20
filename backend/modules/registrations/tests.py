from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from backend.modules.events.models import Category, Event, Notification
from backend.modules.registrations.models import Registration
from backend.modules.registrations.services import RegistrationQuery, RegistrationService

User = get_user_model()


class RegistrationServiceTests(TestCase):
    def setUp(self):
        self.organizer = User.objects.create_user(username="org", password="pw")
        self.user1 = User.objects.create_user(username="u1", password="pw")
        self.user2 = User.objects.create_user(username="u2", password="pw")
        self.user3 = User.objects.create_user(username="u3", password="pw")
        self.category = Category.objects.create(name="Workshops")
        self.event = Event.objects.create(
            organizer=self.organizer,
            title="Django Basics",
            description="Intro",
            starts_at=timezone.now() + timedelta(days=7),
            location="Room 1",
            presenter="Jan",
            participant_limit=1,
            category=self.category,
            status=Event.Status.PUBLISHED,
        )
        self.service = RegistrationService()
        self.query = RegistrationQuery()

    def test_confirm_then_waitlist_and_fifo_promotion(self):
        r1 = self.service.register_user(self.event.pk, self.user1.pk)
        r2 = self.service.register_user(self.event.pk, self.user2.pk)
        r3 = self.service.register_user(self.event.pk, self.user3.pk)

        self.assertEqual(r1.status, Registration.RegistrationStatus.CONFIRMED)
        self.assertEqual(r2.status, Registration.RegistrationStatus.WAITING)
        self.assertEqual(r3.status, Registration.RegistrationStatus.WAITING)

        # Cancel confirmed seat -> user2 (FIFO first) must be promoted
        self.service.cancel_registration(r1.pk, self.user1.pk)
        r1.refresh_from_db()
        r2.refresh_from_db()
        r3.refresh_from_db()

        self.assertEqual(r1.status, Registration.RegistrationStatus.CANCELLED)
        self.assertEqual(r2.status, Registration.RegistrationStatus.CONFIRMED)
        self.assertEqual(r3.status, Registration.RegistrationStatus.WAITING)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.user2, event=self.event, message__icontains="confirmed"
            ).count()
            >= 1
        )

    def test_duplicate_active_registration_rejected(self):
        self.service.register_user(self.event.pk, self.user1.pk)
        with self.assertRaises(ValidationError):
            self.service.register_user(self.event.pk, self.user1.pk)

    def test_draft_event_rejected(self):
        self.event.status = Event.Status.DRAFT
        self.event.save(update_fields=["status"])
        with self.assertRaises(ValidationError):
            self.service.register_user(self.event.pk, self.user1.pk)

    def test_cannot_cancel_another_users_registration(self):
        r1 = self.service.register_user(self.event.pk, self.user1.pk)
        with self.assertRaises(PermissionDenied):
            self.service.cancel_registration(r1.pk, self.user2.pk)

    def test_batch_seat_availability_and_participant_list(self):
        self.service.register_user(self.event.pk, self.user1.pk)
        self.service.register_user(self.event.pk, self.user2.pk)

        availability = self.query.get_seat_availability([self.event.pk])
        self.assertEqual(availability[self.event.pk].confirmed_count, 1)
        self.assertEqual(availability[self.event.pk].waiting_count, 1)
        self.assertEqual(availability[self.event.pk].available_seats, 0)

        participants = self.query.get_participant_list(self.event.pk)
        self.assertEqual([p.user_id for p in participants], [self.user1.pk])


class RegistrationViewTests(TestCase):
    def setUp(self):
        self.organizer = User.objects.create_user(username="org", password="pw")
        self.user = User.objects.create_user(username="u1", password="pw")
        self.category = Category.objects.create(name="Talks")
        self.event = Event.objects.create(
            organizer=self.organizer,
            title="Keynote",
            description="Main talk",
            starts_at=timezone.now() + timedelta(days=3),
            location="Hall A",
            presenter="Anna",
            participant_limit=2,
            category=self.category,
            status=Event.Status.PUBLISHED,
        )

    def test_register_list_and_cancel_flow(self):
        self.client.force_login(self.user)
        resp = self.client.post(reverse("registrations:register", args=[self.event.pk]))
        self.assertRedirects(resp, reverse("registrations:registration_list"))

        list_resp = self.client.get(reverse("registrations:registration_list"))
        self.assertContains(list_resp, "Keynote")
        self.assertContains(list_resp, "Confirmed")

        reg = Registration.objects.get(event=self.event, user=self.user)
        cancel_resp = self.client.post(reverse("registrations:cancel", args=[reg.pk]))
        self.assertRedirects(cancel_resp, reverse("registrations:registration_list"))
        reg.refresh_from_db()
        self.assertEqual(reg.status, Registration.RegistrationStatus.CANCELLED)