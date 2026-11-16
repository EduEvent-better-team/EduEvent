# Events and communication (Group 3)

The app lives in `backend/modules/events`. It owns categories, events and in-app
notifications. It does not implement accounts, registration, the catalogue or
the calendar. The architecture presentation was not present in this checkout;
the contracts below are the integration surface available to other groups.

## Accounts integration (C1)

Relationships use `settings.AUTH_USER_MODEL` and views use `request.user`.
C1 should assign Django permissions to its organiser role/group:
`events.add_event`, `events.view_event`, `events.change_event`,
`events.publish_event`, `events.cancel_event`, `events.view_category`,
`events.add_category`, `events.change_category`, `events.delete_category`.
No groups, users or login screens are created by this app. C1 configures
`LOGIN_URL`. Even users with all permissions may modify only their own events.
Any authenticated user may view their own notification history.

## Event lifecycle and capacity

Events start as drafts. Owners can edit them, publish future events, and cancel
drafts or published events. Cancelled events remain stored and cannot be edited
or published again. Publishing and cancelling use POST requests.

The participant limit must be at least one, including at database level.
After publication it can increase but cannot decrease, avoiding a limit below
existing registrations without introducing a Group 4 dependency.
Group 4 owns registration counts, availability and waiting lists. To enforce
capacity during concurrent registrations, Group 4 must lock the corresponding
Event row with `select_for_update()` inside its registration transaction, check
that it is published and compare its participant limit with the current count.
Group 3 changes use the same row lock. A query snapshot alone does not reserve
capacity. No registration records or counters are introduced here.

## Interfaces

`backend.modules.events.interfaces` defines `IEventQuery` and
`INotificationService` as Python protocols. Implementations are in `services.py`.

```python
from backend.modules.events.services import EventQuery, NotificationService

details = EventQuery().get_event_details(event_id)
notification_id = NotificationService().create_notification(
    recipient_id, "Your registration was confirmed.", event_id=event_id
)
reminder_id = NotificationService().schedule_reminder(
    recipient_id, event_id, deliver_at
)
```

`get_event_details` returns an immutable `EventDetails` value for published
events, or `None` for drafts, cancellations and unknown IDs. The value includes
the organiser ID, title, description, start time, location, presenter,
participant limit, category ID and category name. These are internal Python
interfaces; no catalogue page or public API endpoint is added.

`create_notification` returns the new notification ID. `event_id` is optional.
The optional timezone-aware `deliver_at` defaults to now. `schedule_reminder`
requires a published event and a future delivery time before the event starts.
Group 4 supplies recipient IDs from its registrations; this module does not
discover attendees. Calls can run inside Group 4's database transaction so a
registration rollback also rolls back the notification. Calls create one new
record each; callers must avoid duplicate delivery on retries.

Notifications become visible in the inbox when their delivery time arrives;
no scheduler, email or background process is needed. Reading a notification
keeps it in history. Scheduled notifications remain hidden until due. Cancelling
an event converts its pending notifications to immediate cancellation notices.
Changing its title, time or location converts pending notifications to immediate
update notices, avoiding stale reminders. Already delivered history is retained.
Callers may schedule new reminders after an event update.

## Setup and verification

With the dependencies installed and PostgreSQL 17 configured as described in
the project README, run:

```sh
python manage.py migrate
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test backend.modules.events
```

When Django runs on the host and PostgreSQL runs in Docker, set
`DB_HOST=127.0.0.1` in the local `.env`. The `DB_HOST=db` value in `.env.example`
is for Django running inside the Compose network. Start PostgreSQL with
`docker compose up -d --wait db`. Tests use the configured PostgreSQL backend
and create a separate `test_eduevent` database with the default database name;
the database role must be allowed to create test databases.

The initial migration is in `database/migrations/events/0001_initial.py`.
Django creates the standard model permissions and the custom publish/cancel
permissions during migration. C1 can then assign them to its organiser group.

After login through C1, open `/events/` for organiser event management,
`/events/categories/` for category management, or `/events/notifications/` for
the current user's notification history. The event detail screen here is only
for its owner; Group 5 owns participant-facing event details and can use
`EventQuery`. Scheduled reminders appear on the next inbox page request after
their delivery time.

Tests cover lifecycle transitions, ownership and permissions, positive limits,
the published-event query, reminder timing, retained history, category
protection, HTML rendering, escaping and CSRF protection.

Verification passed all 35 tests on PostgreSQL 17, including applying the initial
migration, row-lock contention from a separate connection, and rolling back an
event cancellation together with its pending notification changes. Django system
checks and the migration drift check also passed. The PostgreSQL-specific tests
are in `tests/test_postgresql.py`; they are skipped on other database backends.
Concurrent participant registration still needs integration tests with Group 4.
