from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase

from backend.modules.accounts.forms import RegistrationForm, UserForm
from backend.modules.accounts.models import User
from backend.modules.accounts.roles import RoleName
from backend.modules.accounts.services import AccountService, UserContextService
from .helpers import PASSWORD, create_account, create_admin, registration_data


class RegistrationTests(TestCase):
    def test_register_creates_active_participant_with_hashed_password(self):
        form = RegistrationForm(registration_data(email="Jan@Example.com"))
        self.assertTrue(form.is_valid(), form.errors)
        user = AccountService().register(form)
        self.assertTrue(user.is_active)
        self.assertEqual(user.email, "jan@example.com")
        self.assertEqual(user.username, "jan@example.com")
        self.assertEqual(user.get_roles(), [RoleName.PARTICIPANT])
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))

    def test_email_must_be_unique_ignoring_case(self):
        create_account(email="jan@example.com")
        form = RegistrationForm(registration_data(email="JAN@example.com"))
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_passwords_must_match_and_pass_validators(self):
        form = RegistrationForm(registration_data(password_repeat="other"))
        self.assertIn("password_repeat", form.errors)
        weak = RegistrationForm(registration_data(password="12345678", password_repeat="12345678"))
        self.assertIn("password", weak.errors)

    def test_database_rejects_duplicate_email(self):
        create_account(email="dup@example.com")
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(username="other", email="DUP@example.com")


class AuthenticationBackendTests(TestCase):
    def test_login_with_email_in_any_case_or_username(self):
        user = create_account(email="anna@example.com")
        self.assertEqual(authenticate(username="ANNA@example.com", password=PASSWORD), user)
        admin = User.objects.create_user(username="siteadmin", password=PASSWORD)
        self.assertEqual(authenticate(username="siteadmin", password=PASSWORD), admin)

    def test_wrong_password_or_unknown_email_fails(self):
        create_account()
        self.assertIsNone(authenticate(username="anna@example.com", password="wrong"))
        self.assertIsNone(authenticate(username="nobody@example.com", password=PASSWORD))

    def test_inactive_account_cannot_keep_a_session(self):
        from backend.modules.accounts.backends import EmailBackend

        user = create_account(active=False)
        self.assertIsNone(EmailBackend().get_user(user.pk))


class AccountServiceTests(TestCase):
    def setUp(self):
        self.service = AccountService()
        self.admin = create_admin()

    def test_assign_roles_keeps_participant(self):
        user = create_account()
        self.assertTrue(self.service.assign_roles(self.admin, user, [RoleName.ORGANISER]))
        self.assertEqual(user.get_roles(), [RoleName.PARTICIPANT, RoleName.ORGANISER])

    def test_admin_cannot_remove_own_administrator_role(self):
        self.assertFalse(self.service.assign_roles(self.admin, self.admin, [RoleName.ORGANISER]))
        self.assertTrue(self.admin.has_role(RoleName.ADMINISTRATOR))

    def test_delete_account_only_deactivates(self):
        user = create_account()
        self.service.delete_account(user)
        user.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

    def test_last_active_administrator_cannot_delete_account(self):
        with self.assertRaises(ValidationError):
            self.service.delete_account(self.admin)
        second = create_admin(email="second@example.com")
        self.service.delete_account(second)
        second.refresh_from_db()
        self.assertFalse(second.is_active)

    def test_admin_cannot_deactivate_self_or_last_administrator(self):
        form = UserForm(
            {"first_name": "Ada", "last_name": "Admin", "email": self.admin.email, "is_active": ""},
            instance=self.admin,
        )
        self.assertTrue(form.is_valid(), form.errors)
        with self.assertRaises(ValidationError):
            self.service.update_user(self.admin, form, admin=self.admin)

    def test_list_users_searches_by_name_and_email(self):
        create_account(email="zofia@example.com", first_name="Zofia", last_name="Lis")
        self.assertEqual(
            [u.email for u in self.service.list_users("lis")], ["zofia@example.com"]
        )
        self.assertEqual(self.service.list_users("").count(), 2)


class UserContextServiceTests(TestCase):
    def test_interface_operations(self):
        service = UserContextService()
        user = create_account(roles=[RoleName.ORGANISER])
        request = RequestFactory().get("/")
        request.user = user
        self.assertEqual(service.get_user_id(request), user.pk)
        self.assertTrue(service.is_authenticated(request))
        self.assertEqual(service.get_roles(user.pk), [RoleName.PARTICIPANT, RoleName.ORGANISER])
        self.assertTrue(service.has_role(user.pk, RoleName.ORGANISER))
        self.assertFalse(service.has_role(user.pk, RoleName.ADMINISTRATOR))
        self.assertEqual(service.get_display_name(user.pk), "Anna Nowak")

    def test_guest_and_inactive_user(self):
        from django.contrib.auth.models import AnonymousUser

        service = UserContextService()
        request = RequestFactory().get("/")
        request.user = AnonymousUser()
        self.assertIsNone(service.get_user_id(request))
        self.assertFalse(service.is_authenticated(request))
        inactive = create_account(roles=[RoleName.ORGANISER], active=False)
        self.assertEqual(service.get_roles(inactive.pk), [])
        self.assertFalse(service.has_role(inactive.pk, RoleName.ORGANISER))
        self.assertEqual(service.get_roles(None), [])
