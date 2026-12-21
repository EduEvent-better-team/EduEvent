from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.shortcuts import resolve_url
from django.test import TestCase
from django.urls import reverse

from backend.modules.catalogue.adapters import DjangoUserContext
from backend.modules.catalogue.services import CatalogueService
from .fakes import (
    FakeEventQuery, FakeRegistrationQuery, FakeUserContext, make_event,
    requires_catalogue_installed,
)


@requires_catalogue_installed
class CatalogueViewTests(TestCase):
    """Views with fake ports injected through providers.py."""

    def setUp(self):
        self.events = FakeEventQuery([make_event(i) for i in range(1, 26)])
        self.registrations = FakeRegistrationQuery({i: (0 if i == 2 else 5) for i in range(1, 26)})
        self.user_context = FakeUserContext(authenticated=False)
        self.registration_ready = True
        for name, value in (
            ("get_catalogue_service", lambda: CatalogueService(self.events, self.registrations)),
            ("get_user_context", lambda: self.user_context),
            ("registrations_available", lambda: self.registration_ready),
        ):
            patcher = patch(f"backend.modules.catalogue.providers.{name}", side_effect=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def get_list(self, query=None):
        return self.client.get(reverse("catalogue:event_list"), query or {})

    def get_detail(self, event_id=1):
        return self.client.get(reverse("catalogue:event_detail", args=[event_id]))

    def test_list_is_public_and_uses_templates(self):
        response = self.get_list()
        self.assertEqual(response.status_code, 200)
        for template in ("catalogue/list.html", "base.html", "catalogue/_event_card.html",
                         "catalogue/_pagination.html"):
            self.assertTemplateUsed(response, template)
        self.assertContains(response, "25 events found")
        self.assertContains(response, 'href="/catalogue/1/"')
        self.assertContains(response, "Full")
        self.assertContains(response, "5 free seats")
        self.assertEqual(len(response.context["page"].items), 10)

    def test_event_time_is_shown_in_warsaw(self):
        # BASE_TIME 2030-03-01 09:00 UTC + 1 dzień -> 10:00 w Warszawie (CET).
        self.assertContains(self.get_list(), "Sat, 2 Mar 2030, 10:00")

    def test_invalid_form_shows_errors_without_results(self):
        response = self.get_list({"date_from": "2030-05-02", "date_to": "2030-05-01", "page": "0"})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["page"])
        self.assertTrue(response.context["form"].errors)
        self.assertContains(response, "The end date must not be earlier than the start date.")
        self.assertContains(response, 'aria-invalid="true"')
        self.assertEqual(self.events.find_calls, [])

    def test_unknown_category_is_a_form_error(self):
        response = self.get_list({"category": "999"})
        self.assertIn("category", response.context["form"].errors)

    def test_pagination_links_keep_filters(self):
        query = {"keywords": "python", "category": "1", "only_available": "on",
                 "sort_by": "title_asc", "page": "2"}
        response = self.get_list(query)
        self.assertEqual(response.context["page"].page_number, 2)
        content = response.content.decode()
        for rel, page in (("prev", "1"), ("next", "3")):
            with self.subTest(rel=rel):
                start = content.index(f'rel="{rel}"')
                href = content[content.rindex('href="', 0, start) + 6:start].split('"')[0]
                params = parse_qs(urlsplit(href.replace("&amp;", "&")).query)
                self.assertEqual(params["page"], [page])
                for key in ("keywords", "category", "only_available", "sort_by"):
                    self.assertEqual(params[key], [query[key]])

    def test_filters_reach_the_event_query(self):
        self.get_list({"keywords": "Python", "organiser": "Ann", "place": "Hall", "category": "2"})
        call = self.events.find_calls[-1]
        self.assertEqual((call["keywords"], call["organiser"], call["place"], call["category_id"]),
                         ("Python", "Ann", "Hall", 2))

    def test_empty_state(self):
        self.events.events = []
        response = self.get_list()
        self.assertContains(response, "No events match your criteria.")
        self.assertContains(response, "0 events found")

    def test_only_get_is_allowed(self):
        self.assertEqual(self.client.post(reverse("catalogue:event_list")).status_code, 405)
        self.assertEqual(self.client.post(reverse("catalogue:event_detail", args=[1])).status_code, 405)

    def test_detail_renders_all_fields(self):
        self.events.events = [make_event(1, description="Deep dive", presenter="Dr Ada", capacity=40)]
        self.registrations.free_seats = {1: 7}
        response = self.get_detail()
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "catalogue/detail.html")
        self.assertTemplateUsed(response, "base.html")
        for text in ("Event 1", "Deep dive", "Dr Ada", "Alex Organiser", "Workshops", "Room 1",
                     "7 free", "of 40", "Back to catalogue"):
            self.assertContains(response, text)
        self.assertNotContains(response, "<dt>Ends</dt>")

    def test_unknown_event_is_404(self):
        self.assertEqual(self.get_detail(999).status_code, 404)

    def test_guest_sees_login_link_with_next(self):
        response = self.get_detail()
        self.assertContains(response, "Log in to register")
        self.assertContains(response, f'href="{resolve_url(settings.LOGIN_URL)}?next=/catalogue/1/"')
        self.assertNotContains(response, 'action="/registrations/')

    def test_signed_in_user_sees_register_action(self):
        self.user_context.authenticated = True
        response = self.get_detail()
        url = reverse("registrations:register", args=[1])
        self.assertContains(response, f'<form method="post" action="{url}">')
        self.assertContains(response, ">Register</button>")
        self.assertContains(response, "csrfmiddlewaretoken")
        self.assertNotContains(response, "Log in to register")

    def test_full_event_offers_waiting_list(self):
        self.user_context.authenticated = True
        self.assertContains(self.get_detail(2), "Join the waiting list")

    def test_registration_unavailable_shows_disabled_button(self):
        self.user_context.authenticated = True
        self.registration_ready = False
        response = self.get_detail()
        self.assertContains(response, "Registration coming soon")
        self.assertContains(response, "disabled")

    def test_real_user_context_is_used_by_default(self):
        # Prawdziwy DjangoUserContext (C1 przez request.user) zamiast fałszywego.
        with patch("backend.modules.catalogue.providers.get_user_context", side_effect=DjangoUserContext):
            self.assertContains(self.get_detail(), "Log in to register")
            self.client.force_login(get_user_model().objects.create_user(username="participant"))
            self.assertContains(self.get_detail(), ">Register</button>")

    def test_event_text_is_escaped(self):
        evil = '<script>alert("x")</script>'
        self.events.events = [make_event(1, title=evil, description=evil, location=evil,
                                         presenter=evil, organiser_name=evil, category_name=evil)]
        for response in (self.get_list(), self.get_detail()):
            self.assertNotContains(response, evil)
            self.assertContains(response, "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;")

    def test_keywords_are_escaped_in_form(self):
        response = self.get_list({"keywords": '"><b>x'})
        self.assertNotContains(response, '"><b>x')
