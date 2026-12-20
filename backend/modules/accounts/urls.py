from django.urls import path

from . import views


app_name = "accounts"

urlpatterns = [
    path("register/", views.RegisterView.as_view(), name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("password/", views.PasswordChangeView.as_view(), name="password_change"),
    path("delete/", views.AccountDeleteView.as_view(), name="account_delete"),
    path("users/", views.UserListView.as_view(), name="user_list"),
    path("users/<int:user_id>/", views.UserEditView.as_view(), name="user_edit"),
    path("users/<int:user_id>/roles/", views.UserRolesView.as_view(), name="user_roles"),
    path("settings/", views.SettingsView.as_view(), name="settings"),
]
