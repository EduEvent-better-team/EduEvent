from django.test import TestCase
from django.urls import reverse

from backend.modules.accounts.models import SiteSettings, User
from backend.modules.accounts.roles import RoleName
from .helpers import PASSWORD, create_account, create_admin, registration_data


class GuestViewTests(TestCase):
    def test_register_and_login_pages_use_shared_layout(self):
        for name in ("register", "login"):
            with self.subTest(name=name):
                response = self.client.get(reverse(f"accounts:{name}"))
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, "base.html")

    def test_registration_creates_participant_and_redirects_to_login(self):
        response = self.client.post(reverse("accounts:register"), registration_data())
        self.assertRedirects(response, reverse("accounts:login"))
        user = User.objects.get(email="jan@example.com")
        self.assertEqual(user.get_roles(), [RoleName.PARTICIPANT])

    def test_invalid_registration_shows_errors(self):
        create_account(email="jan@example.com")
        response = self.client.post(reverse("accounts:register"), registration_data())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")

    def test_login_with_email_and_next(self):
        create_account()
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "Anna@Example.com", "password": PASSWORD, "next": reverse("accounts:profile")},
        )
        self.assertRedirects(response, reverse("accounts:profile"))

    def test_participant_lands_on_a_page_they_can_open_after_login(self):
        create_account()
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "anna@example.com", "password": PASSWORD},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)

    def test_login_ignores_external_next(self):
        create_account()
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "anna@example.com", "password": PASSWORD, "next": "https://evil.example/"},
        )
        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_wrong_password_and_inactive_account_messages(self):
        create_account()
        create_account(email="old@example.com", active=False)
        wrong = self.client.post(reverse("accounts:login"), {"username": "anna@example.com", "password": "x"})
        self.assertContains(wrong, "Incorrect e-mail or password.")
        inactive = self.client.post(reverse("accounts:login"), {"username": "old@example.com", "password": PASSWORD})
        self.assertContains(inactive, "This account is inactive.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_private_pages_redirect_guests_to_login(self):
        for name in ("profile", "password_change", "user_list", "settings"):
            with self.subTest(name=name):
                response = self.client.get(reverse(f"accounts:{name}"))
                self.assertRedirects(
                    response, f"{reverse('accounts:login')}?next={reverse(f'accounts:{name}')}"
                )

    def test_events_redirect_guests_to_accounts_login(self):
        response = self.client.get(reverse("events:event_list"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('events:event_list')}")

    def test_logged_in_user_is_sent_away_from_login_and_register(self):
        self.client.force_login(create_account())
        for name in ("register", "login"):
            self.assertRedirects(self.client.get(reverse(f"accounts:{name}")), "/", fetch_redirect_response=False)


class UserViewTests(TestCase):
    def setUp(self):
        self.user = create_account()
        self.client.force_login(self.user)

    def test_profile_update_changes_email_and_username(self):
        response = self.client.post(
            reverse("accounts:profile"),
            {"first_name": "Anna", "last_name": "Kowal", "email": "new@example.com"},
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        self.user.refresh_from_db()
        self.assertEqual((self.user.last_name, self.user.email, self.user.username),
                         ("Kowal", "new@example.com", "new@example.com"))

    def test_password_change_keeps_session(self):
        response = self.client.post(
            reverse("accounts:password_change"),
            {"old_password": PASSWORD, "new_password1": "Another-Secret-77", "new_password2": "Another-Secret-77"},
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 200)

    def test_logout_requires_post(self):
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_delete_account_deactivates_and_logs_out(self):
        response = self.client.post(reverse("accounts:account_delete"))
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_participant_cannot_open_admin_pages(self):
        other = create_account(email="other@example.com")
        for url, method in (
            (reverse("accounts:user_list"), "get"),
            (reverse("accounts:user_edit", args=[other.pk]), "get"),
            (reverse("accounts:user_roles", args=[other.pk]), "post"),
            (reverse("accounts:settings"), "get"),
        ):
            with self.subTest(url=url):
                self.assertEqual(getattr(self.client, method)(url).status_code, 403)

    def test_deactivated_user_loses_session(self):
        self.user.deactivate()
        response = self.client.get(reverse("accounts:profile"))
        self.assertEqual(response.status_code, 302)


class AdministratorViewTests(TestCase):
    def setUp(self):
        self.admin = create_admin()
        self.user = create_account()
        self.client.force_login(self.admin)

    def test_admin_pages_render(self):
        for url in (
            reverse("accounts:user_list"),
            reverse("accounts:user_list") + "?q=anna",
            reverse("accounts:user_edit", args=[self.user.pk]),
            reverse("accounts:settings"),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, "base.html")

    def test_user_list_is_paged_by_settings(self):
        settings = SiteSettings.load()
        settings.items_per_page = 5
        settings.save()
        for number in range(6):
            create_account(email=f"user{number}@example.com")
        response = self.client.get(reverse("accounts:user_list"))
        self.assertEqual(len(response.context["page_obj"]), 5)
        self.assertTrue(response.context["page_obj"].has_next())

    def test_edit_and_deactivate_user(self):
        response = self.client.post(
            reverse("accounts:user_edit", args=[self.user.pk]),
            {"first_name": "Anna", "last_name": "Nowak", "email": "anna@example.com"},
        )
        self.assertRedirects(response, reverse("accounts:user_edit", args=[self.user.pk]))
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

    def test_admin_cannot_deactivate_self(self):
        response = self.client.post(
            reverse("accounts:user_edit", args=[self.admin.pk]),
            {"first_name": "Ada", "last_name": "Admin", "email": "admin@example.com"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "cannot deactivate your own account")
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_assign_roles(self):
        response = self.client.post(
            reverse("accounts:user_roles", args=[self.user.pk]), {"roles": ["Organiser"]}
        )
        self.assertRedirects(response, reverse("accounts:user_edit", args=[self.user.pk]))
        self.assertEqual(self.user.get_roles(), [RoleName.PARTICIPANT, RoleName.ORGANISER])

    def test_admin_cannot_remove_own_administrator_role(self):
        response = self.client.post(
            reverse("accounts:user_roles", args=[self.admin.pk]), {"roles": ["Participant"]}, follow=True
        )
        self.assertContains(response, "cannot remove your own Administrator role")
        self.assertContains(response, "alert-danger")
        self.assertTrue(self.admin.has_role(RoleName.ADMINISTRATOR))

    def test_roles_view_rejects_get_and_unknown_role(self):
        url = reverse("accounts:user_roles", args=[self.user.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url, {"roles": ["Superhero"]})
        self.assertEqual(self.user.get_roles(), [RoleName.PARTICIPANT])

    def test_update_settings(self):
        response = self.client.post(
            reverse("accounts:settings"),
            {"site_name": "EduEvent PŁ", "contact_email": "contact@example.com", "items_per_page": 10},
        )
        self.assertRedirects(response, reverse("accounts:settings"))
        self.assertEqual(SiteSettings.load().items_per_page, 10)
        invalid = self.client.post(
            reverse("accounts:settings"), {"site_name": "X", "contact_email": "", "items_per_page": 1}
        )
        self.assertEqual(invalid.status_code, 200)
        self.assertEqual(SiteSettings.load().items_per_page, 10)
