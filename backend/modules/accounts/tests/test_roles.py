from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase

from backend.modules.accounts.models import SiteSettings, User
from backend.modules.accounts.roles import ROLE_PERMISSIONS, RoleName, ensure_roles
from .helpers import create_account


class RoleSetupTests(TestCase):
    def test_migrate_creates_role_groups_with_their_permissions(self):
        for role, permissions in ROLE_PERMISSIONS.items():
            with self.subTest(role=role):
                group = Group.objects.get(name=role.value)
                names = {
                    f"{p.content_type.app_label}.{p.codename}" for p in group.permissions.all()
                }
                self.assertTrue(set(permissions) <= names)

    def test_ensure_roles_is_idempotent_and_finds_all_permissions(self):
        self.assertEqual(ensure_roles(), [])
        self.assertEqual(ensure_roles(), [])
        self.assertEqual(Group.objects.filter(name__in=RoleName.values).count(), 3)

    def test_organiser_has_the_permissions_required_by_events(self):
        organiser = create_account(roles=[RoleName.ORGANISER])
        organiser = get_user_model().objects.get(pk=organiser.pk)  # reload to clear the permission cache
        for permission in (
            "events.add_event", "events.view_event", "events.change_event",
            "events.publish_event", "events.cancel_event",
        ):
            self.assertTrue(organiser.has_perm(permission), permission)
        self.assertFalse(organiser.has_perm("events.add_category"))

    def test_administrator_manages_categories_users_and_settings(self):
        admin = create_account(roles=[RoleName.ADMINISTRATOR])
        admin = get_user_model().objects.get(pk=admin.pk)
        for permission in (
            "events.view_category", "events.add_category", "events.change_category",
            "events.delete_category", "accounts.manage_users", "accounts.change_sitesettings",
        ):
            self.assertTrue(admin.has_perm(permission), permission)
        self.assertFalse(admin.has_perm("events.add_event"))


class UserModelTests(TestCase):
    def test_every_new_account_gets_participant(self):
        plain = get_user_model().objects.create_user(username="plain")
        self.assertEqual(User.objects.get(pk=plain.pk).get_roles(), [RoleName.PARTICIPANT])

    def test_superuser_gets_administrator(self):
        superuser = get_user_model().objects.create_superuser("root", "root@example.com", "x")
        roles = User.objects.get(pk=superuser.pk).get_roles()
        self.assertIn(RoleName.ADMINISTRATOR, roles)
        self.assertIn(RoleName.PARTICIPANT, roles)

    def test_set_roles_always_keeps_participant_and_syncs_staff(self):
        user = create_account()
        user.set_roles([RoleName.ORGANISER, RoleName.ADMINISTRATOR])
        self.assertEqual(
            user.get_roles(), [RoleName.PARTICIPANT, RoleName.ORGANISER, RoleName.ADMINISTRATOR]
        )
        self.assertTrue(User.objects.get(pk=user.pk).is_staff)
        user.set_roles([])
        self.assertEqual(user.get_roles(), [RoleName.PARTICIPANT])
        self.assertFalse(User.objects.get(pk=user.pk).is_staff)

    def test_set_roles_keeps_other_groups(self):
        user = create_account()
        other = Group.objects.create(name="Some other group")
        user.groups.add(other)
        user.set_roles([RoleName.ORGANISER])
        self.assertTrue(user.groups.filter(pk=other.pk).exists())

    def test_display_name_activation_and_has_role(self):
        user = create_account()
        self.assertEqual(user.get_display_name(), "Anna Nowak")
        self.assertTrue(user.has_role(RoleName.PARTICIPANT))
        self.assertFalse(user.has_role(RoleName.ORGANISER))
        user.deactivate()
        self.assertFalse(User.objects.get(pk=user.pk).is_active)
        user.activate()
        self.assertTrue(User.objects.get(pk=user.pk).is_active)

    def test_user_model_is_the_shared_auth_user(self):
        self.assertIs(get_user_model()._meta.concrete_model, User._meta.concrete_model)


class SiteSettingsTests(TestCase):
    def test_load_returns_a_single_row(self):
        first = SiteSettings.load()
        first.site_name = "Changed"
        first.save()
        SiteSettings(site_name="Second").save()
        self.assertEqual(SiteSettings.objects.count(), 1)
        self.assertEqual(SiteSettings.load().site_name, "Second")
