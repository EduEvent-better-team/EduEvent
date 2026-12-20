"""Checks that C1 works together with the other modules and the shared layout."""

from django.test import TestCase
from django.urls import reverse

from backend.modules.accounts.roles import RoleName
from backend.modules.events.models import Category
from .helpers import PASSWORD, create_account, create_admin


class EventsIntegrationTests(TestCase):
    def test_roles_given_by_administrator_open_events_pages(self):
        admin = create_admin()
        user = create_account()
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("events:event_create")).status_code, 403)

        self.client.force_login(admin)
        self.client.post(reverse("accounts:user_roles", args=[user.pk]), {"roles": ["Organiser"]})

        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("events:event_create")).status_code, 200)
        self.assertEqual(self.client.get(reverse("events:category_list")).status_code, 403)

    def test_administrator_manages_categories(self):
        self.client.force_login(create_admin())
        response = self.client.post(reverse("events:category_create"), {"name": "Workshops"})
        self.assertRedirects(response, reverse("events:category_list"))
        self.assertTrue(Category.objects.filter(name="Workshops").exists())

    def test_login_through_c1_gives_organiser_access_to_events(self):
        create_account(email="org@example.com", roles=[RoleName.ORGANISER])
        self.client.post(reverse("accounts:login"), {"username": "org@example.com", "password": PASSWORD})
        self.assertEqual(self.client.get(reverse("events:event_list")).status_code, 200)


class SharedLayoutTests(TestCase):
    def test_guest_navbar_links_to_login_and_register(self):
        response = self.client.get("/")
        self.assertContains(response, f'href="{reverse("accounts:login")}"')
        self.assertContains(response, f'href="{reverse("accounts:register")}"')

    def test_participant_navbar(self):
        self.client.force_login(create_account())
        response = self.client.get("/")
        self.assertContains(response, "Anna Nowak")
        self.assertContains(response, reverse("accounts:profile"))
        self.assertContains(response, f'action="{reverse("accounts:logout")}"')
        self.assertNotContains(response, "bi-kanban")
        self.assertNotContains(response, reverse("accounts:user_list"))

    def test_organiser_sees_manage_menu(self):
        self.client.force_login(create_account(roles=[RoleName.ORGANISER]))
        response = self.client.get("/")
        self.assertTrue(response.context["user_context"].is_organiser)
        self.assertContains(response, "bi-kanban")

    def test_administrator_sees_account_administration(self):
        self.client.force_login(create_admin())
        response = self.client.get("/")
        self.assertTrue(response.context["user_context"].is_administrator)
        self.assertContains(response, reverse("accounts:user_list"))
        self.assertContains(response, "Admin Panel")
