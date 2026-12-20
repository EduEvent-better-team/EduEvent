# Event catalogue (Group 5)

The app lives in `backend/modules/catalogue` (component **C4 Catalogue**). It
shows participants and guests the list of published events with search,
filtering, sorting and pagination, and a public detail page for each event. C4
owns **no data**. It has no models or migrations and never writes to the database.
Events and categories come from Group 3 (C2), free seats from Group 4 (C3) and
the signed-in state from Group 2 (C1). All of this comes through the ports
described below.

## URLs

| URL | Name | View | Access |
|---|---|---|---|
| `/catalogue/` | `catalogue:event_list` | `CatalogueListView` | public, GET |
| `/catalogue/<event_id>/` | `catalogue:event_detail` | `EventDetailView` | public, GET |

The component diagram says `/events/` and `/events/<id>/`. Group 3 already
owns the `/events/` prefix for organiser screens, so C4 is mounted at
**`/catalogue/`**. Please update the component diagram to `/catalogue/`.

Only **published** events are listed. The detail page returns 404 ("Event not
available") for drafts, cancelled events and unknown IDs. Past published events
are listed too; use the date filter to narrow the results.

## Module layout

```text
backend/modules/catalogue/
  apps.py           CatalogueConfig (name backend.modules.catalogue, label catalogue)
  interfaces.py     ports: ICatalogueQuery, IEventQuery, IRegistrationQuery, IUserContext
  dto.py            SortOption, CatalogueCriteria, EventSummary, EventDetails,
                    CataloguePage, EventData, CategoryData
  services.py       CatalogueService (implements ICatalogueQuery)
  adapters.py       EventQueryAdapter (C2), RegistrationQueryAdapter (C3),
                    CapacityOnlyRegistrationQuery (temporary C3 fallback),
                    DjangoUserContext (C1)
  providers.py      get_catalogue_service(), get_user_context(), registrations_available()
  forms.py          CatalogueFilterForm
  views.py          CatalogueListView, EventDetailView
  urls.py           app_name = "catalogue"
  test_settings.py  project settings + C4 (until Group 1 integrates it)
  test_urls.py      project URLs + /catalogue/
  tests/            fakes, service, form, view and integration tests
frontend/features/catalogue/
  templates/catalogue/list.html, detail.html, _event_card.html, _pagination.html, _field.html
  static/catalogue/catalogue.css
database/demo-data/catalogue_demo.json
```

## Ports

All ports are `abc.ABC` classes with abstract methods in `interfaces.py`.

| Port | Direction | Methods |
|---|---|---|
| `ICatalogueQuery` | provided by C4 | `search_events(criteria) -> CataloguePage`, `get_event_details(event_id) -> EventDetails \| None`, `list_categories() -> list[CategoryData]` |
| `IEventQuery` | required from C2 | `find_published_events(keywords, date_from, date_to, category_id, organiser, place) -> list[EventData]`, `get_published_event(event_id) -> EventData \| None`, `list_categories() -> list[CategoryData]` |
| `IRegistrationQuery` | required from C3 | `get_free_seats(event_ids) -> dict[int, int]`: one batch call, never negative |
| `IUserContext` | required from C1 | `is_authenticated(request) -> bool` |

C4's `IEventQuery`, `IRegistrationQuery`, `IUserContext` and `EventDetails`
are **not** the same classes as the ones with the same names in
`backend.modules.events.interfaces` and `backend.modules.registrations.interfaces`.
Other groups' classes are imported only in `adapters.py`, with an alias
(`EventDetails as C2EventDetails`).

### UML → Python name mapping

| UML (class / sequence diagrams) | Python |
|---|---|
| `CatalogueService.searchEvents(criteria)` | `CatalogueService.search_events(criteria)` |
| `CatalogueService.getEventDetails(eventId)` | `CatalogueService.get_event_details(event_id)` |
| `CatalogueService.listCategories()` | `CatalogueService.list_categories()` |
| `CatalogueService.toSummary / toDetails` | `_to_summary / _to_details` |
| `CatalogueService.keepAvailable` | `_keep_available` |
| `CatalogueService.sortEvents` | `_sort_events` |
| `CatalogueService.paginate` | `_paginate` |
| `IEventQuery.findPublishedEvents(...)` | `IEventQuery.find_published_events(...)` |
| `IEventQuery.getPublishedEvent(eventId)` | `IEventQuery.get_published_event(event_id)` |
| `IEventQuery.listCategories()` | `IEventQuery.list_categories()` |
| `IRegistrationQuery.getFreeSeats(eventIds)` | `IRegistrationQuery.get_free_seats(event_ids)` |
| `IUserContext.isAuthenticated(request)` | `IUserContext.is_authenticated(request)` |
| `CatalogueCriteria.dateFrom / dateTo / categoryId / onlyAvailable / sortBy / pageSize` | `date_from / date_to / category_id / only_available / sort_by / page_size` |
| `EventSummary.eventId / startsAt / categoryName / organiserName / freeSeats`, `isFull()` | `event_id / starts_at / category_name / organiser_name / free_seats`, `is_full()` |
| `EventDetails.endsAt` | `ends_at` |
| `CataloguePage.pageNumber / totalPages / totalCount`, `hasNext() / hasPrevious()` | `page_number / total_pages / total_count`, `has_next() / has_previous()` |
| `SortOption.DATE_ASC / DATE_DESC / TITLE_ASC / FREE_SEATS_DESC` | same names; query-string values `date_asc / date_desc / title_asc / free_seats_desc` |
| `CatalogueFilterForm.toCriteria()` | `CatalogueFilterForm.to_criteria()` |
| `CatalogueListView`, `EventDetailView` | same names (class-based views) |

### Sequence diagrams in code

- **Build catalogue page** (`search_events`): `find_published_events` →
  if any events, **one** `get_free_seats(ids)` → `_to_summary` (missing ID
  means 0 free seats) → `_keep_available` when `only_available` →
  `_sort_events` → `_paginate`.
- **View event details** (`get_event_details`): `get_published_event` → `None`
  for missing/draft/cancelled → `get_free_seats([event_id])` → `_to_details`.
- **Filter events** (`CatalogueListView.get`): `list_categories` → build
  `CatalogueFilterForm(request.GET, categories=...)` → if valid,
  `search_events(form.to_criteria())`; otherwise the form errors with no results.

Sorting is stable, and the event ID is always the final tie-breaker.
`TITLE_ASC` ignores case. `FREE_SEATS_DESC` sorts by free seats, then by date ascending.
The page size is 10. A page past the end returns the last page. An empty
result is page 1 of 1 with `total_count` 0.

## Integration with other components

`providers.py` wires the adapters. Views call `providers.get_catalogue_service()`
and `providers.get_user_context()`; tests patch these functions.

### C2 Events (Group 3)

`EventQueryAdapter` wraps `backend.modules.events.services.EventQuery`:

- `list_published_events(category_id, date_from, date_to)` filters by category
  and date range in the database. C4 passes these filters straight through.
- C2 has no keywords/organiser/place filters, so the adapter applies them in
  Python to the returned list. Matching ignores case and uses substrings.
  `keywords` is split on whitespace and **every** word must appear in the title,
  description or presenter. `organiser` matches the organiser's display name,
  `place` matches the location.
- C2's `EventDetails` has only `organizer_id`. The adapter resolves the names of
  all organisers in the list with **one** query
  (`get_user_model().objects.filter(pk__in=ids)`) and uses
  `get_full_name() or username`.
- The C2 `Event` has no end time, so `ends_at` is always `None` and the "Ends"
  row is hidden.
- C2's interface has no category query. Until it has one, the adapter reads
  `Category` read-only (`order_by("name").values("id", "name")`).

### C3 Registrations (Group 4)

C3 exists in this checkout and provides `RegistrationQuery.get_seat_availability(event_ids)`,
which returns `SeatAvailability` values in one batch.
`RegistrationQueryAdapter` maps it to `{event_id: max(0, available_seats)}`.

C3 currently has **no migration** (`database/migrations/registrations/` is empty),
so its table does not exist after `migrate`. To keep the catalogue working,
`providers.registrations_available()` returns `True` only when the
registrations app is installed **and** its table exists. Otherwise the
**temporary fallback** `CapacityOnlyRegistrationQuery` is used. It reports
the participant limit as free seats (no registrations can exist yet), using
one read-only query. Remove it once C3 is always migrated.

On the detail page, a signed-in user sees a **Register** button. If the event
is full, the button reads "Join the waiting list". It is a POST form with a
CSRF token sent to `registrations:register` (C3's view accepts POST only). If
C3 is not usable or that URL does not resolve, a disabled "Registration coming
soon" button is shown instead.

This was verified with a temporary, uncommitted C3 migration: all C4 tests
pass, including the real-C3 seat test, which is skipped without the table.

### C1 Accounts (Group 2)

`DjangoUserContext.is_authenticated(request)` returns `request.user.is_authenticated`.
Guests see **Log in to register**, which links to `settings.LOGIN_URL` with
`?next=<this page>`. C1 owns `LOGIN_URL`. It is not configured yet, so the
Django default `/accounts/login/` is used and leads to a 404 until C1 adds its
login screen.

## Validation and time zones

`CatalogueFilterForm` is bound to `request.GET`. An empty query string is valid
and means all published events, date ascending, page 1.

| Field | Rule |
|---|---|
| `keywords`, `organiser`, `place` | optional, stripped, max 200 characters |
| `date_from`, `date_to` | optional `YYYY-MM-DD` (`<input type="date">`); `date_from <= date_to` |
| `category` | optional; must be an existing category ID |
| `only_available` | checkbox, default off |
| `sort_by` | optional; one of the four `SortOption` values, default `date_asc` |
| `page` | optional integer ≥ 1, default 1 |

Invalid input re-renders the page (HTTP 200) with the errors next to the fields
(`is-invalid`, `aria-invalid`) and no results.

Times are stored in UTC and shown in **Europe/Warsaw**. In `to_criteria()`,
dates become aware datetimes in Europe/Warsaw. `date_from` becomes the start of
that day (inclusive) and `date_to` becomes the start of the **next** day
(exclusive). This matches the C2 convention, so a day with a DST change is
correctly 23 or 25 hours long. Templates use `|timezone:"Europe/Warsaw"`.

All event text is escaped by Django's autoescaping, and `|safe` is never used.

## Running and testing

Until Group 1 applies the integration steps below, run C4 through its own
settings (no shared file is changed):

```sh
python manage.py check --settings=backend.modules.catalogue.test_settings
python manage.py makemigrations catalogue --check --dry-run --settings=backend.modules.catalogue.test_settings
python manage.py test backend.modules.catalogue --settings=backend.modules.catalogue.test_settings
python manage.py test --settings=backend.modules.catalogue.test_settings
python manage.py runserver --settings=backend.modules.catalogue.test_settings
```

Then open http://127.0.0.1:8000/catalogue/.

Tests (PostgreSQL, like the rest of the project):

- `test_service.py`: pure unit tests with fakes. Covers every sort option with
  ties, keep-available, pagination (exact multiples, empty, past the end), a
  single batch seat call (none for an empty result), missing seats = 0 and
  missing details.
- `test_forms.py`: defaults, every validation error, unknown category, and
  Warsaw day boundaries including both DST changes.
- `test_views.py`: views with fakes. Covers guest access, form errors, filters
  kept in pagination links, 404, guest vs signed-in actions, HTML escaping and
  templates.
- `test_integration.py`: real database and real Group 3 code. Covers
  published-only listing, every filter end to end, organiser names in one
  query, the pages with `base.html`, other modules' URLs, and the C3 adapter
  and fallback.

Tests that need the `/catalogue/` URLs skip themselves when C4 is not installed,
so plain `python manage.py test` (project settings) is unaffected.
`makemigrations --check` for **all** apps currently fails because C3's
migration is missing. That is not caused by C4 (see requests below).

### Demo data

`database/demo-data/catalogue_demo.json` contains 2 organiser users (no usable
password), 2 categories ("Demo Workshops", "Demo Lectures"), 25 published
events in March–April 2027, 1 draft and 1 cancelled event. Primary keys start
at 9001 to avoid clashes. Load it after `migrate`:

```sh
python manage.py loaddata catalogue_demo --settings=backend.modules.catalogue.test_settings
```

The draft and cancelled events must never appear in the catalogue.

## User guide

1. Open **Catalogue** in the navigation bar (or `/catalogue/`). No account is
   needed. Events are listed 10 per page, soonest first.
2. **Search:** type words into *Keywords*. An event matches when every word
   appears in its title, description or presenter. Upper/lower case does not matter.
3. **Filter:** choose a date range (*From*/*To*, both days included), a
   *Category*, part of the *Organiser* name or of the *Place*. Tick *Only
   events with free seats* to hide full events.
4. **Sort:** soonest or latest first, title A–Z, or most free seats.
5. Press **Search**. *Clear filters* resets everything. *Previous*/*Next*
   change the page and keep your filters.
6. Each card shows the date and time (Warsaw time), place, category, organiser
   and free seats ("Full" when none are left). Click the title to open the
   **details**: description, presenter and free seats out of the capacity.
7. Signed in: press **Register** (or **Join the waiting list** when full).
   Guest: press **Log in to register**; after logging in you return to the event.

## Known limitations

- Keyword, organiser and place filters run in Python on the published events
  returned by C2. This is fine for the expected data size but does not use the
  database. It moves to SQL once C2 offers these filters.
- Events have no end time (`ends_at` is always empty).
- Free seats come from the capacity-only fallback until C3's table exists.
- Organiser names are full names, falling back to the username; C1 may later
  provide a proper display name.

## Requests to other groups

- **Group 3 (C2 Events):**
  - Please expose `list_categories()` on `EventQuery` (returning ID and name,
    ordered by name). C4 currently reads `Category` read-only in its adapter.
  - Optional: support `keywords`, `organiser` and `place` filters in
    `list_published_events` so filtering runs in SQL.
  - Optional: an organiser display name in `EventDetails`, and an end time if
    the model gets one.
- **Group 4 (C3 Registrations):**
  - Please commit the initial migration in `database/migrations/registrations/`.
    Without it the `registrations_registration` table is never created, the 5
    C3 tests fail, and `makemigrations --check` fails for the project.
  - Agreed contract used by C4: `RegistrationQuery.get_seat_availability(event_ids)`
    stays a single batch call that returns an entry for every existing event ID,
    with `available_seats` never negative. C4's `get_free_seats(event_ids) ->
    dict[int, int]` is built on it. Please keep `registrations:register`
    (POST, `event_id` argument) stable; C4's Register button posts to it.
- **Group 2 (C1 Accounts):** set `LOGIN_URL` to the login screen and honour the
  `next` parameter. The guest "Log in to register" link depends on it.

## Integration steps for Group 1

Apply these lines to integrate C4 into the shared project:

1. `backend/app/settings.py`: add to `INSTALLED_APPS` (C4 has no models, so no
   `MIGRATION_MODULES` entry is needed):

   ```python
       'backend.modules.catalogue.apps.CatalogueConfig',
   ```

2. `backend/app/urls.py`: add to `urlpatterns`:

   ```python
       path("catalogue/", include("backend.modules.catalogue.urls")),
   ```

3. `frontend/app/templates/base.html`: in the "Catalogue" nav link, change
   `href="#"` to:

   ```django
   href="{% url 'catalogue:event_list' %}"
   ```

4. Optional `README.md` "Current scope" line:

   ```markdown
   The Group 5 catalogue module lists published events with search, filtering, sorting and pagination, and shows public event details. See [Event catalogue](docs/catalogue.md).
   ```

After these steps, `test_settings.py` and `test_urls.py` are no longer needed
for running C4 (plain `manage.py test` / `runserver` include it), but they can
stay. With C4 installed and mounted, the URL-dependent C4 tests stop skipping
under the project settings.
