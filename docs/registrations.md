# Registrations and waiting lists (Group 4)

The app lives in `backend/modules/registrations`. It owns participant
registrations, capacity tracking, FIFO waiting lists and automated promotion.
It does not implement accounts, events, notifications, the catalogue or
attendance reports.

## Accounts and events integration (C1, C2)

Relationships use `settings.AUTH_USER_MODEL` and `events.Event` with integer
primary keys (`BigAutoField`). Views use `@login_required` and `request.user`
for participant identity. Any authenticated user may register for published
events, view their own registrations, and cancel only their own registrations.
Attempting to cancel another user's registration raises `PermissionDenied`.

Because C2 (`events`) does not store registration counts or expose capacity
callbacks, all capacity checks and waiting list changes are owned here. Every
write operation (`register_user`, `cancel_registration`, `promote_from_queue`)
locks the `Event` row using `select_for_update()` inside a
`@transaction.atomic` block before checking that the event is published and
comparing `confirmed` registrations against `participant_limit`. Notification
creation via C2's `NotificationService` runs inside the same transaction so
that a rollback also rolls back the notification.

## Registration lifecycle and FIFO queue

Registrations use four statuses: `pending`, `waiting`, `confirmed` and
`cancelled`. A partial unique constraint prevents duplicate active
registrations (`pending`, `waiting` or `confirmed`) for the same `(event, user)`
pair while still allowing a user to re-register after cancelling.

There is no separate waiting list table. When an event is full, new
registrations are saved with `status="waiting"`. When a `confirmed`
registration is cancelled for a published event, the oldest `waiting`
registration ordered by `(registered_at, pk)` is automatically promoted to
`confirmed`, and C2 is called to create a promotion notice. Cancelling a
`waiting` or `pending` registration does not trigger promotion.

## Interfaces

`backend.modules.registrations.interfaces` defines `IRegistrationService` and
`IRegistrationQuery` as Python protocols. Implementations are in `services.py`.

```python
from backend.modules.registrations.services import RegistrationQuery, RegistrationService

service = RegistrationService()
registration = service.register_user(event_id, user_id)
service.cancel_registration(registration_id, user_id)
service.promote_from_queue(event_id)

query = RegistrationQuery()
availability = query.get_seat_availability([event_id])
participants = query.get_participant_list(event_id)
user_regs = query.get_user_registrations(user_id)
```

`get_seat_availability` returns a `dict[int, SeatAvailability]` (`event_id`,
`participant_limit`, `confirmed_count`, `waiting_count`, `available_seats`)
using C2's `EventQuery.get_event_details()`, so drafts, cancelled events and
unknown IDs are omitted. `get_participant_list` and `get_user_registrations`
return lists of immutable `ParticipantEntry` objects (`registration_id`,
`event_id`, `user_id`, `status`, `registered_at`).

## Setup and verification

With PostgreSQL 17 running (`docker compose up -d --wait db`,
`DB_HOST=127.0.0.1` in `.env` on the host):

```sh
python manage.py makemigrations registrations
python manage.py migrate
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test backend.modules.registrations
```

Migrations live in `database/migrations/registrations/`.

After login, `/registrations/` lists the current user's registrations and
waiting list entries. Registering and cancelling use POST
(`/registrations/events/<event_id>/register/`,
`/registrations/<registration_id>/cancel/`). `get_seat_availability`,
`get_participant_list`, `get_user_registrations` and `promote_from_queue` are
Python interfaces only.

Tests cover confirmation vs. waiting list placement, FIFO promotion with
notifications, duplicate prevention, draft rejection, cancellation ownership,
batch availability, participant lists and the view flow.