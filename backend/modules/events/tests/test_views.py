from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from backend.modules.events.models import Category, Event, Notification
from backend.modules.events.services import NotificationService
from .helpers import create_event_record, create_organizer, event_data


class EventViewTests(TestCase):
    def setUp(self):
        self.organizer = create_organizer()
        self.event = create_event_record(self.organizer)
        self.client.force_login(self.organizer)

    def form_data(self):
        data = event_data()
        data["category"] = data["category"].pk
        data["starts_at"] = data["starts_at"].strftime("%Y-%m-%dT%H:%M")
        return data

    def test_all_pages_render_with_shared_layout(self):
        pages = [
            ("event_list", {}), ("event_create", {}),
            ("event_detail", {"event_id": self.event.pk}),
            ("event_edit", {"event_id": self.event.pk}),
            ("category_list", {}), ("category_create", {}),
            ("category_edit", {"category_id": self.event.category_id}),
            ("notification_list", {}),
        ]
        for name, kwargs in pages:
            with self.subTest(name=name):
                response = self.client.get(reverse(f"events:{name}", kwargs=kwargs))
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, "base.html")

    def test_anonymous_user_is_redirected_to_accounts_login(self):
        self.client.logout()
        for name in ("event_list", "event_create", "category_list", "notification_list"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(f"events:{name}")).status_code, 302)

    def test_participant_cannot_manage_events_or_categories(self):
        user = get_user_model().objects.create_user(username="participant")
        self.client.force_login(user)
        for name in ("event_list", "event_create", "category_list", "category_create"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(f"events:{name}")).status_code, 403)
        for name, kwargs in (
            ("event_edit", {"event_id": self.event.pk}),
            ("event_publish", {"event_id": self.event.pk}),
            ("event_cancel", {"event_id": self.event.pk}),
            ("category_edit", {"category_id": self.event.category_id}),
            ("category_delete", {"category_id": self.event.category_id}),
        ):
            with self.subTest(name=name):
                self.assertEqual(self.client.post(reverse(f"events:{name}", kwargs=kwargs)).status_code, 403)
        self.assertEqual(self.client.get(reverse("events:notification_list")).status_code, 200)

    def test_other_organizer_cannot_view_or_change_event(self):
        self.client.force_login(create_organizer("other"))
        for name, method in (
            ("event_detail", self.client.get), ("event_edit", self.client.get),
            ("event_edit", self.client.post), ("event_publish", self.client.post),
            ("event_cancel", self.client.post),
        ):
            with self.subTest(name=name, method=method.__name__):
                response = method(reverse(f"events:{name}", args=[self.event.pk]))
                expected = 403 if name in ("event_publish", "event_cancel") else 404
                self.assertEqual(response.status_code, expected)
        response = self.client.get(reverse("events:event_list"))
        self.assertNotContains(response, self.event.title)

    def test_create_edit_publish_and_cancel(self):
        data = self.form_data()
        data.update(organizer=999999, status="published")
        response = self.client.post(reverse("events:event_create"), data)
        event = Event.objects.exclude(pk=self.event.pk).get()
        self.assertRedirects(response, reverse("events:event_detail", args=[event.pk]))
        self.assertEqual(event.organizer, self.organizer)
        self.assertEqual(event.status, Event.Status.DRAFT)
        data["title"] = "Updated workshop"
        self.client.post(reverse("events:event_edit", args=[event.pk]), data)
        event.refresh_from_db()
        self.assertEqual(event.title, "Updated workshop")
        self.client.post(reverse("events:event_publish", args=[event.pk]))
        event.refresh_from_db()
        self.assertEqual(event.status, Event.Status.PUBLISHED)
        self.client.post(reverse("events:event_cancel", args=[event.pk]))
        event.refresh_from_db()
        self.assertEqual(event.status, Event.Status.CANCELLED)

    def test_limit_reduction_shows_form_error_without_saving(self):
        self.client.post(reverse("events:event_publish", args=[self.event.pk]))
        data = self.form_data()
        data["participant_limit"] = 1
        response = self.client.post(reverse("events:event_edit", args=[self.event.pk]), data)
        self.assertContains(response, "The limit cannot be reduced")
        self.event.refresh_from_db()
        self.assertEqual(self.event.participant_limit, 20)

    def test_invalid_and_empty_posts_show_errors(self):
        for name in ("event_create", "category_create"):
            with self.subTest(name=name):
                response = self.client.post(reverse(f"events:{name}"), {})
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].errors)

    def test_mutations_require_post(self):
        for name, object_id in (
            ("event_publish", self.event.pk), ("event_cancel", self.event.pk),
            ("category_delete", self.event.category_id), ("notification_read", 1),
        ):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(f"events:{name}", args=[object_id])).status_code, 405)
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Event.Status.DRAFT)

    def test_mutations_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.organizer)
        for name, args in (
            ("event_create", []), ("event_edit", [self.event.pk]),
            ("event_publish", [self.event.pk]), ("event_cancel", [self.event.pk]),
            ("category_create", []), ("category_edit", [self.event.category_id]),
            ("category_delete", [self.event.category_id]), ("notification_read", [1]),
        ):
            with self.subTest(name=name):
                self.assertEqual(client.post(reverse(f"events:{name}", args=args)).status_code, 403)

    def test_category_management_and_protected_deletion(self):
        self.client.post(reverse("events:category_create"), {"name": "Lectures"})
        category = Category.objects.get(name="Lectures")
        self.client.post(reverse("events:category_edit", args=[category.pk]), {"name": "Talks"})
        category.refresh_from_db()
        self.assertEqual(category.name, "Talks")
        self.client.post(reverse("events:category_delete", args=[category.pk]))
        self.assertFalse(Category.objects.filter(pk=category.pk).exists())
        response = self.client.post(
            reverse("events:category_delete", args=[self.event.category_id]), follow=True
        )
        self.assertContains(response, "A category used by an event cannot be deleted.")
        self.assertTrue(Category.objects.filter(pk=self.event.category_id).exists())

    def test_user_content_is_escaped(self):
        self.event.title = "<script>alert('test')</script>"
        self.event.save()
        response = self.client.get(reverse("events:event_detail", args=[self.event.pk]))
        self.assertNotContains(response, "<script>")
        self.assertContains(response, "&lt;script&gt;")


class NotificationViewTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="participant")
        self.other = get_user_model().objects.create_user(username="other")
        self.client.force_login(self.user)
        self.service = NotificationService()

    def test_private_and_pending_notifications_are_not_visible_or_readable(self):
        private_id = self.service.create_notification(self.other.pk, "Private notice")
        future_id = self.service.create_notification(
            self.user.pk, "Future notice", deliver_at=timezone.now() + timedelta(days=1)
        )
        response = self.client.get(reverse("events:notification_list"))
        self.assertNotContains(response, "Private notice")
        self.assertNotContains(response, "Future notice")
        for notification_id in (private_id, future_id):
            with self.subTest(notification_id=notification_id):
                response = self.client.post(reverse("events:notification_read", args=[notification_id]))
                self.assertEqual(response.status_code, 404)

    def test_mark_read_preserves_history_and_original_read_time(self):
        notification_id = self.service.create_notification(self.user.pk, "Your notification")
        url = reverse("events:notification_read", args=[notification_id])
        response = self.client.post(url, follow=True)
        self.assertContains(response, "Your notification")
        notification = Notification.objects.get(pk=notification_id)
        self.assertIsNotNone(notification.read_at)
        self.client.post(url)
        self.assertEqual(Notification.objects.get(pk=notification_id).read_at, notification.read_at)
