from django import forms
from django.utils import timezone

from .models import Category, Event


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = [
            "title", "description", "starts_at", "location", "presenter",
            "participant_limit", "category",
        ]
        widgets = {
            "starts_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            ),
            "description": forms.Textarea(attrs={"rows": 6}),
        }
        help_texts = {
            "starts_at": "Use the application's current time zone.",
            "participant_limit": "At least 1. The limit cannot be reduced after publication.",
        }

    def clean_starts_at(self):
        starts_at = self.cleaned_data["starts_at"]
        if starts_at <= timezone.now():
            raise forms.ValidationError("The event must start in the future.")
        return starts_at


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name"]
