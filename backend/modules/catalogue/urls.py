from django.urls import path

from . import views


app_name = "catalogue"

urlpatterns = [
    path("", views.CatalogueListView.as_view(), name="event_list"),
    path("<int:event_id>/", views.EventDetailView.as_view(), name="event_detail"),
]
