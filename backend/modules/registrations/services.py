from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q

from backend.modules.events.models import Event
from backend.modules.events.services import NotificationService

from .interfaces import (
    IRegistrationQuery,
    IRegistrationService,
    ParticipantEntry,
    SeatAvailability,
)
from .models import Registration


class RegistrationService(IRegistrationService):
    def __init__(self, notification_service=None):
        self.notifications = notification_service or NotificationService()

    @transaction.atomic
    def register_user(self, event_id: int, user_id: int) -> Registration:
        event = Event.objects.select_for_update().get(pk=event_id)
        if event.status != Event.Status.PUBLISHED:
            raise ValidationError("Only published events accept registrations.")

        already_active = Registration.objects.filter(
            event_id=event_id,
            user_id=user_id,
            status__in=[
                Registration.RegistrationStatus.PENDING,
                Registration.RegistrationStatus.WAITING,
                Registration.RegistrationStatus.CONFIRMED,
            ],
        ).exists()
        if already_active:
            raise ValidationError("You are already registered or on the waiting list for this event.")

        confirmed_count = Registration.objects.filter(
            event_id=event_id, status=Registration.RegistrationStatus.CONFIRMED
        ).count()

        if confirmed_count < event.participant_limit:
            status = Registration.RegistrationStatus.CONFIRMED
            message = f'Your registration for "{event.title}" is confirmed.'
        else:
            status = Registration.RegistrationStatus.WAITING
            message = f'"{event.title}" is full. You have been added to the waiting list.'

        registration = Registration.objects.create(
            event=event,
            user_id=user_id,
            status=status,
        )
        self.notifications.create_notification(
            recipient_id=user_id,
            message=message,
            event_id=event.pk,
        )
        return registration

    @transaction.atomic
    def cancel_registration(self, registration_id: int, user_id: int) -> None:
        registration = (
            Registration.objects.select_related("event")
            .filter(pk=registration_id)
            .first()
        )
        if registration is None:
            raise Registration.DoesNotExist("Registration not found.")
        if registration.user_id != user_id:
            raise PermissionDenied("You cannot cancel another user's registration.")

        # Lock Event before updating registration to stay consistent with C2 and register_user.
        event = Event.objects.select_for_update().get(pk=registration.event_id)
        registration = Registration.objects.select_for_update().get(pk=registration_id)

        if registration.status == Registration.RegistrationStatus.CANCELLED:
            raise ValidationError("This registration is already cancelled.")

        was_confirmed = registration.status == Registration.RegistrationStatus.CONFIRMED
        registration.status = Registration.RegistrationStatus.CANCELLED
        registration.save(update_fields=["status"])

        if was_confirmed and event.status == Event.Status.PUBLISHED:
            self._promote_locked(event)

    @transaction.atomic
    def promote_from_queue(self, event_id: int) -> None:
        event = Event.objects.select_for_update().get(pk=event_id)
        if event.status != Event.Status.PUBLISHED:
            return
        self._promote_locked(event)

    def _promote_locked(self, event: Event) -> None:
        confirmed_count = Registration.objects.filter(
            event_id=event.pk, status=Registration.RegistrationStatus.CONFIRMED
        ).count()
        if confirmed_count >= event.participant_limit:
            return

        next_waiting = (
            Registration.objects.select_for_update()
            .filter(event_id=event.pk, status=Registration.RegistrationStatus.WAITING)
            .order_by("registered_at", "pk")
            .first()
        )
        if next_waiting is None:
            return

        next_waiting.status = Registration.RegistrationStatus.CONFIRMED
        next_waiting.save(update_fields=["status"])
        self.notifications.create_notification(
            recipient_id=next_waiting.user_id,
            message=f'A place opened up: your registration for "{event.title}" is now confirmed.',
            event_id=event.pk,
        )


class RegistrationQuery(IRegistrationQuery):
    def get_seat_availability(self, event_ids: list[int]) -> dict[int, SeatAvailability]:
        if not event_ids:
            return {}

        events = Event.objects.filter(pk__in=event_ids).values("pk", "participant_limit")
        counts = {
            row["event_id"]: row
            for row in Registration.objects.filter(event_id__in=event_ids)
            .values("event_id")
            .annotate(
                confirmed_count=Count("pk", filter=Q(status=Registration.RegistrationStatus.CONFIRMED)),
                waiting_count=Count("pk", filter=Q(status=Registration.RegistrationStatus.WAITING)),
            )
        }

        result: dict[int, SeatAvailability] = {}
        for event in events:
            event_id = event["pk"]
            limit = event["participant_limit"]
            row = counts.get(event_id, {})
            confirmed = row.get("confirmed_count", 0)
            waiting = row.get("waiting_count", 0)
            result[event_id] = SeatAvailability(
                event_id=event_id,
                participant_limit=limit,
                confirmed_count=confirmed,
                waiting_count=waiting,
                available_seats=max(0, limit - confirmed),
            )
        return result

    def get_participant_list(self, event_id: int) -> list[ParticipantEntry]:
        registrations = Registration.objects.filter(
            event_id=event_id, status=Registration.RegistrationStatus.CONFIRMED
        ).order_by("registered_at", "pk")
        return [self._to_entry(r) for r in registrations]

    def get_user_registrations(self, user_id: int) -> list[ParticipantEntry]:
        registrations = Registration.objects.filter(user_id=user_id).order_by(
            "-registered_at", "-pk"
        )
        return [self._to_entry(r) for r in registrations]

    @staticmethod
    def _to_entry(registration: Registration) -> ParticipantEntry:
        return ParticipantEntry(
            registration_id=registration.pk,
            event_id=registration.event_id,
            user_id=registration.user_id,
            status=registration.status,
            registered_at=registration.registered_at,
        )