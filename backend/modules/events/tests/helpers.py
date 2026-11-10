from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.utils import timezone

from backend.modules.events.models import Category, Event


def create_organizer(username="organizer"):
    user = get_user_model().objects.create_user(username=username)
    user.user_permissions.set(Permission.objects.filter(content_type__app_label="events"))
    return user


def event_data():
    return {
        "title": "Python workshop",
        "description": "Learn Python together.",
        "starts_at": timezone.now() + timedelta(days=3),
        "location": "Room 1",
        "presenter": "Alex Smith",
        "participant_limit": 20,
        "category": Category.objects.get_or_create(name="Workshops")[0],
    }


def create_event_record(organizer, **overrides):
    data = event_data()
    data.update(overrides)
    return Event.objects.create(organizer=organizer, **data)
