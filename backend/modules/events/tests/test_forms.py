from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from backend.modules.events.forms import CategoryForm, EventForm
from .helpers import event_data


class FormTests(TestCase):
    def setUp(self):
        self.data = event_data()
        self.data["category"] = self.data["category"].pk
        self.data["starts_at"] = self.data["starts_at"].strftime("%Y-%m-%dT%H:%M")

    def test_valid_browser_datetime_is_accepted(self):
        form = EventForm(data=self.data)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertTrue(timezone.is_aware(form.cleaned_data["starts_at"]))

    def test_owner_and_status_are_not_editable(self):
        self.assertNotIn("organizer", EventForm().fields)
        self.assertNotIn("status", EventForm().fields)

    def test_past_dates_are_rejected(self):
        self.data["starts_at"] = timezone.now() - timedelta(days=1)
        form = EventForm(data=self.data)
        self.assertFalse(form.is_valid())
        self.assertIn("starts_at", form.errors)

    def test_zero_capacity_is_rejected(self):
        self.data["participant_limit"] = 0
        form = EventForm(data=self.data)
        self.assertFalse(form.is_valid())
        self.assertIn("participant_limit", form.errors)

    def test_empty_or_duplicate_category_is_rejected(self):
        for name in ("   ", "Workshops"):
            with self.subTest(name=name):
                self.assertFalse(CategoryForm(data={"name": name}).is_valid())
