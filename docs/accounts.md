# Accounts and permissions (Group 2)

The app lives in `backend/modules/accounts` (app label `accounts`). It provides
registration, login and logout, profiles and password changes, the roles
Participant, Organiser and Administrator, user administration and the basic
application settings. Templates are in `frontend/features/accounts/templates/accounts/`
and migrations in `database/migrations/accounts/`.

## User model

`settings.AUTH_USER_MODEL` stays Django's `auth.User`, so the foreign keys of
other modules (for example `Event.organizer`, `Notification.recipient`) do not
change and no database reset is needed. `accounts.models.User` is a proxy of it
that adds the C1 operations: `get_roles()`, `has_role()`, `set_roles()`,
`get_display_name()`, `activate()` and `deactivate()`.

- Users log in with their e-mail address (`accounts.backends.EmailBackend`).
  The username is set to the e-mail address; the Django admin also accepts a username.
- E-mail addresses are unique, ignoring case (form validation and a PostgreSQL
  unique index, migration `0002_unique_user_email`).
- Accounts are never deleted, because other modules refer to them. "Delete own
  account" and administrators deactivate them (`is_active = False`). Deleting
  users is also disabled in the Django admin.

## Roles and permissions

Each role is a Django group with the same name (`accounts.roles.RoleName`).
The groups and their permissions are created automatically after `migrate`
and can be refreshed with `python manage.py setup_roles`.

| Role | Given | Permissions |
|---|---|---|
| Participant | to every new account, always kept | none |
| Organiser | by an administrator | `events.view_event`, `add_event`, `change_event`, `publish_event`, `cancel_event` |
| Administrator | by an administrator; superusers get it automatically | `events.view_category`, `add_category`, `change_category`, `delete_category`, `accounts.manage_users`, `accounts.view_sitesettings`, `accounts.change_sitesettings` |

One user can have several roles. The Administrator role also sets `is_staff`
(used by `base.html` and the Django admin). An administrator cannot remove
their own Administrator role, and the last active administrator cannot be
deactivated.

Other modules that need permissions for a role add them to
`ROLE_PERMISSIONS` in `backend/modules/accounts/roles.py` and run
`python manage.py setup_roles` (it also runs on every `migrate`).

## IUserContext

Inside views, `request.user` is the identity of the current user
(`pk`, `is_authenticated`, `has_perm()`), as described by
`events.interfaces.IUserContext`. Use Django permissions for access checks,
as the events module does with `@permission_required`.

For roles and display names, C1 provides `IUserContext`, declared in
`backend.shared.user_context` and implemented by `UserContextService`:

```python
from backend.modules.accounts.roles import RoleName
from backend.modules.accounts.services import UserContextService

context = UserContextService()
user_id = context.get_user_id(request)          # None for a guest
context.is_authenticated(request)
context.get_roles(user_id)                      # [RoleName.PARTICIPANT, ...], [] if inactive
context.has_role(user_id, RoleName.ORGANISER)
context.get_display_name(user_id)               # full name, else e-mail
```

Templates get `user_context` from the context processor
`backend.modules.accounts.context_processors.user_context`:
`user_context.is_participant`, `is_organiser`, `is_administrator`, `roles`
and `display_name`.

## Routes

| URL | Name | Who |
|---|---|---|
| `/accounts/register/` | `accounts:register` | guest |
| `/accounts/login/` | `accounts:login` (`LOGIN_URL`) | guest |
| `/accounts/logout/` | `accounts:logout` (POST) | logged-in user |
| `/accounts/profile/` | `accounts:profile` | logged-in user |
| `/accounts/password/` | `accounts:password_change` | logged-in user |
| `/accounts/delete/` | `accounts:account_delete` (POST) | logged-in user |
| `/accounts/users/` | `accounts:user_list` | Administrator |
| `/accounts/users/<id>/` | `accounts:user_edit` | Administrator |
| `/accounts/users/<id>/roles/` | `accounts:user_roles` (POST) | Administrator |
| `/accounts/settings/` | `accounts:settings` | Administrator |

After login the user goes to the `next` page or the home page `/` (`LOGIN_REDIRECT_URL`). `/events/` is the organisers' event management list, so participants are not sent there.

## Settings

`accounts.models.SiteSettings` has one row (`SiteSettings.load()`):
`site_name`, `contact_email` and `items_per_page` (5 to 100, used by the user list).

## Setup and verification

```sh
python manage.py migrate
python manage.py seed_demo_accounts     # admin@, organiser@, participant@eduevent.local
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test backend.modules.accounts
```

`seed_demo_accounts` is for local development only. The password of all demo
accounts is `EduEvent-demo-2026` (change it with `--password`).
To create your own administrator, run `python manage.py createsuperuser`;
superusers get the Administrator role automatically.

Tests cover the roles and their permissions, registration, e-mail login,
inactive accounts, profile and password changes, account deactivation, the
administrator pages and rules, the context processor and the shared navigation,
and the integration with the events module (an organiser created by C1 can
manage events, an administrator can manage categories).
