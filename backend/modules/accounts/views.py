from django.conf import settings
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render, resolve_url
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from .forms import (
    LoginForm, PasswordForm, ProfileForm, RegistrationForm, RolesForm, SettingsForm, UserForm,
)
from .models import SiteSettings, User, account_user
from .roles import RoleName
from .services import AccountService, UserContextService


class AccountView(View):
    """Base view of C1. Access is checked on the server for every request."""

    login_required = False
    guest_only = False
    required_role = None
    account_service = AccountService()
    user_context = UserContextService()

    def dispatch(self, request, *args, **kwargs):
        if self.guest_only and request.user.is_authenticated:
            return redirect(settings.LOGIN_REDIRECT_URL)
        if self.login_required or self.required_role:
            response = self.require_login(request)
            if response is not None:
                return response
        if self.required_role:
            self.require_role(request, self.required_role)
        return super().dispatch(request, *args, **kwargs)

    def require_login(self, request):
        if not self.user_context.is_authenticated(request):
            return redirect_to_login(request.get_full_path())
        return None

    def require_role(self, request, role):
        if not self.user_context.has_role(self.user_context.get_user_id(request), role):
            raise PermissionDenied



class RegisterView(AccountView):
    guest_only = True
    http_method_names = ["get", "post"]

    def get(self, request):
        return render(request, "accounts/register.html", {"form": RegistrationForm()})

    def post(self, request):
        form = RegistrationForm(request.POST)
        if form.is_valid():
            self.account_service.register(form)
            messages.success(request, "Your account has been created. You can log in now.")
            return redirect("accounts:login")
        return render(request, "accounts/register.html", {"form": form})


class LoginView(AccountView):
    guest_only = True
    http_method_names = ["get", "post"]

    def _next_url(self, request):
        next_url = request.POST.get("next") or request.GET.get("next")
        if next_url and url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            return next_url
        return resolve_url(settings.LOGIN_REDIRECT_URL)

    def get(self, request):
        context = {"form": LoginForm(request), "next": request.GET.get("next", "")}
        return render(request, "accounts/login.html", context)

    def post(self, request):
        form = LoginForm(request, data=request.POST)
        if form.is_valid() and self.account_service.log_in(request, form):
            return redirect(self._next_url(request))
        context = {"form": form, "next": request.POST.get("next", "")}
        return render(request, "accounts/login.html", context)


class LogoutView(AccountView):
    http_method_names = ["post"]

    def post(self, request):
        self.account_service.log_out(request)
        messages.info(request, "You have been logged out.")
        return redirect(settings.LOGOUT_REDIRECT_URL)


class ProfileView(AccountView):
    login_required = True
    http_method_names = ["get", "post"]

    def get(self, request):
        form = ProfileForm(instance=account_user(request.user))
        return render(request, "accounts/profile.html", {"form": form})

    def post(self, request):
        form = ProfileForm(request.POST, instance=account_user(request.user))
        if form.is_valid():
            self.account_service.update_profile(request.user, form)
            messages.success(request, "Your profile has been updated.")
            return redirect("accounts:profile")
        return render(request, "accounts/profile.html", {"form": form})


class PasswordChangeView(AccountView):
    login_required = True
    http_method_names = ["get", "post"]

    def get(self, request):
        return render(request, "accounts/password_change.html", {"form": PasswordForm(request.user)})

    def post(self, request):
        form = PasswordForm(request.user, request.POST)
        if form.is_valid():
            user = self.account_service.change_password(request.user, form)
            update_session_auth_hash(request, user)  # keep the user logged in
            messages.success(request, "Your password has been changed.")
            return redirect("accounts:profile")
        return render(request, "accounts/password_change.html", {"form": form})


class AccountDeleteView(AccountView):
    login_required = True
    http_method_names = ["post"]

    def post(self, request):
        try:
            self.account_service.delete_account(request.user)
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
            return redirect("accounts:profile")
        self.account_service.log_out(request)
        messages.info(request, "Your account has been deleted.")
        return redirect(settings.LOGOUT_REDIRECT_URL)



class UserListView(AccountView):
    required_role = RoleName.ADMINISTRATOR
    http_method_names = ["get"]

    def get(self, request):
        query = request.GET.get("q", "")
        per_page = SiteSettings.load().items_per_page
        users = self.account_service.list_users(query).prefetch_related("groups")
        page = Paginator(users, per_page).get_page(request.GET.get("page"))
        return render(request, "accounts/user_list.html", {"page_obj": page, "query": query})


class UserEditView(AccountView):
    required_role = RoleName.ADMINISTRATOR
    http_method_names = ["get", "post"]

    def _render(self, request, account, form):
        roles_form = RolesForm(initial={"roles": [role.value for role in account.get_roles()]})
        context = {"account": account, "form": form, "roles_form": roles_form}
        return render(request, "accounts/user_edit.html", context)

    def get(self, request, user_id):
        account = get_object_or_404(User, pk=user_id)
        return self._render(request, account, UserForm(instance=account))

    def post(self, request, user_id):
        account = get_object_or_404(User, pk=user_id)
        form = UserForm(request.POST, instance=account)
        if form.is_valid():
            try:
                self.account_service.update_user(account, form, admin=request.user)
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(request, "The account has been updated.")
                return redirect("accounts:user_edit", user_id=account.pk)
        account.refresh_from_db()
        return self._render(request, account, form)


class UserRolesView(AccountView):
    required_role = RoleName.ADMINISTRATOR
    http_method_names = ["post"]

    def post(self, request, user_id):
        account = get_object_or_404(User, pk=user_id)
        form = RolesForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Choose valid roles.")
        elif self.account_service.assign_roles(request.user, account, form.cleaned_data["roles"]):
            messages.success(request, "The roles have been saved.")
        else:
            messages.error(request, "You cannot remove your own Administrator role.")
        return redirect("accounts:user_edit", user_id=account.pk)


class SettingsView(AccountView):
    required_role = RoleName.ADMINISTRATOR
    http_method_names = ["get", "post"]

    def get(self, request):
        form = SettingsForm(instance=SiteSettings.load())
        return render(request, "accounts/settings.html", {"form": form})

    def post(self, request):
        form = SettingsForm(request.POST, instance=SiteSettings.load())
        if form.is_valid():
            self.account_service.update_settings(form)
            messages.success(request, "The settings have been saved.")
            return redirect("accounts:settings")
        return render(request, "accounts/settings.html", {"form": form})
