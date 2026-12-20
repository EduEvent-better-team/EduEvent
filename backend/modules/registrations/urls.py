from django.urls import path

from . import views

app_name = "registrations"

urlpatterns = [
    path("", views.registration_list, name="registration_list"),
    path("events/<int:event_id>/register/", views.register, name="register"),
    path("<int:registration_id>/cancel/", views.cancel, name="cancel"),
]