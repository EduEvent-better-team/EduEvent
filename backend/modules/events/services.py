from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from .interfaces import EventDetails, IEventQuery, INotificationService, IUserContext
from .models import Category, Event, Notification


EVENT_FIELDS = (
    "title", "description", "starts_at", "location", "presenter",
    "participant_limit", "category",
)


class EventQuery(IEventQuery):
    def _published(self):
        return Event.objects.filter(status=Event.Status.PUBLISHED).select_related("category")

    def get_event_details(self, event_id):
        event = self._published().filter(pk=event_id).first()
        return self._details(event) if event else None

    def list_published_events(self, category_id=None, date_from=None, date_to=None):
        """Return events starting in [date_from, date_to), in start order."""
        events = self._published()
        if category_id is not None:
            events = events.filter(category_id=category_id)
        if date_from is not None:
            events = events.filter(starts_at__gte=date_from)
        if date_to is not None:
            events = events.filter(starts_at__lt=date_to)
        return [self._details(event) for event in events]

    @staticmethod
    def _details(event):
        return EventDetails(
            id=event.pk,
            organizer_id=event.organizer_id,
            title=event.title,
            description=event.description,
            starts_at=event.starts_at,
            location=event.location,
            presenter=event.presenter,
            participant_limit=event.participant_limit,
            category_id=event.category_id,
            category_name=event.category.name,
        )


def _event_summary(event):
    start = timezone.localtime(event.starts_at)
    return f'"{event.title}" starts at {start:%Y-%m-%d %H:%M %Z} at {event.location}.'


class NotificationService(INotificationService):
    @transaction.atomic
    def create_notification(self, recipient_id, message, *, event_id=None, deliver_at=None):
        if deliver_at is not None and timezone.is_naive(deliver_at):
            raise ValidationError("Delivery time must include a time zone.")
        notification = Notification(
            recipient_id=recipient_id,
            event_id=event_id,
            message=message.strip(),
            deliver_at=deliver_at if deliver_at is not None else timezone.now(),
        )
        notification.full_clean()
        notification.save()
        return notification.pk

    @transaction.atomic
    def schedule_reminder(self, recipient_id, event_id, deliver_at):
        event = Event.objects.select_for_update().get(pk=event_id)
        if event.status != Event.Status.PUBLISHED:
            raise ValidationError("Only published events can have reminders.")
        if deliver_at is None or timezone.is_naive(deliver_at):
            raise ValidationError("A reminder requires a time with a time zone.")
        if not timezone.now() < deliver_at < event.starts_at:
            raise ValidationError("A reminder must be scheduled before the event and in the future.")
        return self.create_notification(
            recipient_id,
            f'Reminder: {_event_summary(event)}',
            event_id=event.pk,
            deliver_at=deliver_at,
        )


def require_permission(user: IUserContext, permission):
    if not user.is_authenticated or not user.has_perm(f"events.{permission}"):
        raise PermissionDenied


def get_owned_event(user, event_id, permission):
    require_permission(user, permission)
    event = Event.objects.select_for_update().get(pk=event_id)
    if event.organizer_id != user.pk:
        raise PermissionDenied
    return event


def validate_future_start(event):
    if event.starts_at <= timezone.now():
        raise ValidationError({"starts_at": "The event must start in the future."})


def release_pending_notifications(event, message):
    now = timezone.now()
    return Notification.objects.filter(event=event, deliver_at__gt=now).update(
        message=message, deliver_at=now
    )


@transaction.atomic
def create_event(user, data):
    require_permission(user, "add_event")
    event = Event(organizer_id=user.pk, **{field: data[field] for field in EVENT_FIELDS})
    event.full_clean()
    validate_future_start(event)
    event.save()
    return event


@transaction.atomic
def update_event(user, event_id, data):
    event = get_owned_event(user, event_id, "change_event")
    if event.status == Event.Status.CANCELLED:
        raise ValidationError("Cancelled events cannot be edited.")
    if event.status == Event.Status.PUBLISHED and data["participant_limit"] < event.participant_limit:
        raise ValidationError({"participant_limit": "The limit cannot be reduced after publication."})
    previous_start = event.starts_at
    previous_location = event.location
    previous_title = event.title
    for field in EVENT_FIELDS:
        setattr(event, field, data[field])
    event.full_clean()
    validate_future_start(event)
    event.save()
    if (previous_start, previous_location, previous_title) != (event.starts_at, event.location, event.title):
        release_pending_notifications(
            event,
            f'Event updated: {_event_summary(event)}',
        )
    return event


@transaction.atomic
def publish_event(user, event_id):
    event = get_owned_event(user, event_id, "publish_event")
    if event.status != Event.Status.DRAFT:
        raise ValidationError("Only draft events can be published.")
    event.full_clean()
    validate_future_start(event)
    event.status = Event.Status.PUBLISHED
    event.save(update_fields=["status"])
    return event


@transaction.atomic
def cancel_event(user, event_id):
    event = get_owned_event(user, event_id, "cancel_event")
    if event.status == Event.Status.CANCELLED:
        raise ValidationError("This event is already cancelled.")
    was_published = event.status == Event.Status.PUBLISHED
    event.status = Event.Status.CANCELLED
    event.save(update_fields=["status"])
    if was_published:
        release_pending_notifications(event, f'Event cancelled: "{event.title}".')
    return event


def notification_history(user: IUserContext):
    if not user.is_authenticated:
        raise PermissionDenied
    return Notification.objects.filter(recipient_id=user.pk, deliver_at__lte=timezone.now())


@transaction.atomic
def mark_notification_read(user, notification_id):
    notification = notification_history(user).select_for_update().get(pk=notification_id)
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])
    return notification


def _save_category(category, data):
    category.name = data["name"].strip()
    category.full_clean()
    try:
        with transaction.atomic():
            category.save()
    except IntegrityError:
        # Another administrator may have taken the name after full_clean().
        category.validate_unique()
        raise
    return category


@transaction.atomic
def create_category(user, data):
    require_permission(user, "add_category")
    return _save_category(Category(), data)


@transaction.atomic
def update_category(user, category_id, data):
    require_permission(user, "change_category")
    category = Category.objects.select_for_update().get(pk=category_id)
    return _save_category(category, data)


@transaction.atomic
def delete_category(user, category_id):
    require_permission(user, "delete_category")
    Category.objects.select_for_update().get(pk=category_id).delete()
